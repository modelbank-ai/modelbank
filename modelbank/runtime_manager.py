"""Managed One-Click Local Inference Runtime Launcher for ModelBank Engine.

Safely launches, monitors, and stops local inference engines (`llama-server`, `strata`, `vllm`)
with auto-tuned hardware flags from `modelbank.hardware` (4 GB / 8 GB / 12 GB MoE Expert-Offload,
AMD Ryzen AI Max+ 395/495 Unified Vulkan/ROCm, Apple Silicon Metal, NVIDIA CUDA).

Security & Reliability:
  - Strict executable allowlist (`llama-server`, `strata`, `vllm`) resolved via verified paths — NEVER `shell=True`.
  - Loopback-only binding (`127.0.0.1`) with validated port range `[1024, 65535]`.
  - Path traversal & null-byte validation on optional local `--model-path` / `--mmproj-path`.
  - Bounded log ring buffer (max 200 lines) with non-blocking reader thread.
  - Graceful `SIGTERM` -> bounded wait -> `SIGKILL` cleanup on stop or server shutdown.
"""

from __future__ import annotations

import asyncio
import collections
import http.client
import os
import platform
import re
import signal
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

from .hardware import HardwarePlan, TierOption, build_hardware_plan, detect_hardware, format_shell_command

ALLOWED_BINARIES = frozenset({"llama-server", "strata", "vllm"})
_ALLOWED_MODEL_SUFFIXES = frozenset({".gguf", ".strata"})
_ALLOWED_MMPROJ_SUFFIXES = frozenset({".gguf"})
_LOG_SECRET_RE = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._\-]{8,}|(?:sk|hf|ghp|gho|xoxb|xoxp)_[A-Za-z0-9_\-]{8,}|sk-[A-Za-z0-9_\-]{12,})",
    re.IGNORECASE,
)
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_ENGINE_TO_BINARY = {
    "llama.cpp": "llama-server",
    "strata": "strata",
    "vllm": "vllm",
}
_ENGINE_TO_BACKEND_TYPE = {
    "llama.cpp": "llama.cpp",
    "strata": "strata",
    "vllm": "vllm",
}
_ALLOWED_ENV_KEYS = frozenset({
    "GGML_VK_VISIBLE_DEVICES",
    "HSA_ENABLE_SDMA",
    "HSA_OVERRIDE_GFX_VERSION",
    "CUDA_VISIBLE_DEVICES",
    "HIP_VISIBLE_DEVICES",
    "ROCR_VISIBLE_DEVICES",
    "PJRT_DEVICE",
    "TPU_VISIBLE_CHIPS",
    "JAX_COMPILATION_CACHE_DIR",
    "VLLM_USE_V1",
})
_SAFE_ENV_VAL_RE = re.compile(r"^[A-Za-z0-9_.,:/=+\- ~]+$")


def _is_loopback_port_free(port: int) -> bool:
    if not (1024 <= port <= 65535):
        return False
    # Check active listener first (Windows/macOS SO_REUSEADDR safe)
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.settimeout(0.25)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    except OSError:
        pass
    finally:
        probe.close()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _validate_local_path(
    path_str: str,
    label: str,
    *,
    allow_dir: bool = False,
    allowed_suffixes: Optional[Set[str]] = None,
) -> str:
    s = (path_str or "").strip()
    if not s:
        return ""
    if "\x00" in s or "\n" in s or "\r" in s:
        raise ValueError(f"Invalid control character in {label}")
    p = Path(s).expanduser().resolve()
    if allow_dir:
        if not (p.is_file() or p.is_dir()):
            raise ValueError(f"{label} does not exist: {p}")
    elif not p.is_file():
        raise ValueError(f"{label} does not exist or is not a file: {p}")
    if p.is_file() and allowed_suffixes is not None:
        if p.suffix.lower() not in allowed_suffixes:
            allowed_list = ", ".join(sorted(allowed_suffixes))
            raise ValueError(f"{label} must have an allowed file extension ({allowed_list}): {p.name}")
    return str(p)


class ManagedRuntimeManager:
    """Thread-safe controller for a single managed local inference subprocess."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._probe_lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._tier: Optional[TierOption] = None
        self._port: int = 8000
        self._started_at: float = 0.0
        self._command_argv: List[str] = []
        self._env_vars: Dict[str, str] = {}
        self._detached_strata: bool = False
        self._strata_bin: str = ""
        self._logs: Deque[str] = collections.deque(maxlen=200)
        self._log_thread: Optional[threading.Thread] = None
        self._last_error: str = ""
        self._plan_cache: Dict[int, Tuple[float, HardwarePlan]] = {}

    def get_hardware_plan(self, *, force_refresh: bool = False, backend_port: int = 8000) -> HardwarePlan:
        port_key = int(backend_port)
        now = time.monotonic()
        with self._lock:
            cached_entry = self._plan_cache.get(port_key)
            if cached_entry is not None:
                ts, cached = cached_entry
                # Enforce 2.0s cooldown even on force_refresh to prevent subprocess storms
                if (not force_refresh and now - ts < 30.0) or (force_refresh and now - ts < 2.0):
                    return cached
        with self._probe_lock:
            now = time.monotonic()
            with self._lock:
                cached_entry = self._plan_cache.get(port_key)
                if cached_entry is not None:
                    ts, cached = cached_entry
                    if (not force_refresh and now - ts < 30.0) or (force_refresh and now - ts < 2.0):
                        return cached
            plan = build_hardware_plan(detect_hardware(), backend_port=port_key)
            with self._lock:
                self._plan_cache[port_key] = (time.monotonic(), plan)
            return plan

    def _drain_logs(self, proc: subprocess.Popen[bytes]) -> None:
        stream = proc.stdout
        if stream is None:
            return
        try:
            for raw in iter(stream.readline, b""):
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line:
                    safe_line = _LOG_SECRET_RE.sub("[REDACTED]", line[:500])
                    with self._lock:
                        self._logs.append(safe_line)
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _select_port(self, preferred_port: int) -> int:
        base = max(1024, min(65000, int(preferred_port)))
        for cand in range(base, min(base + 32, 65535)):
            if _is_loopback_port_free(cand):
                return cand
        raise RuntimeError(f"No free loopback port available in {base}..{min(base + 31, 65535)}")

    def start(
        self,
        *,
        tier_id: str = "auto",
        preferred_port: int = 8000,
        model_path: str = "",
        mmproj_path: str = "",
        context_length: Optional[int] = None,
        extra_env: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Start the optimal (or requested) local inference runtime safely (serialized by lifecycle lock)."""
        clean_mmproj_path = _validate_local_path(
            mmproj_path,
            "mmproj_path",
            allow_dir=False,
            allowed_suffixes=set(_ALLOWED_MMPROJ_SUFFIXES),
        )

        with self._lifecycle_lock:
            with self._lock:
                cur = self._status_unlocked()
                if cur["running"]:
                    return cur
                self._detached_strata = False

            profile = detect_hardware()
            # Validate path existence & safe suffix (.gguf / .strata for files; dirs allowed for strata/vllm)
            clean_model_path = _validate_local_path(
                model_path,
                "model_path",
                allow_dir=True,
                allowed_suffixes=set(_ALLOWED_MODEL_SUFFIXES),
            )
            port = self._select_port(preferred_port)
            plan = build_hardware_plan(
                profile,
                backend_port=port,
                model_path=clean_model_path,
                mmproj_path=clean_mmproj_path,
            )

            preferred_engine = ""
            if clean_model_path:
                low_mp = clean_model_path.lower()
                if low_mp.endswith(".gguf"):
                    preferred_engine = "llama.cpp"
                elif low_mp.endswith(".strata"):
                    preferred_engine = "strata"

            tier: Optional[TierOption] = None
            if not tier_id or tier_id == "auto":
                tier = plan.recommended_tier
                fit_rank = {"optimal": 0, "good": 1, "tight": 2, "incompatible": 9}
                # Honor local file extension if user explicitly passed a .gguf or .strata model_path
                if preferred_engine and tier.engine != preferred_engine:
                    matched_ext = [
                        t for t in plan.all_tiers
                        if t.engine == preferred_engine and t.fit != "incompatible"
                    ]
                    if matched_ext:
                        matched_ext.sort(key=lambda t: (fit_rank.get(t.fit, 5), -t.min_vram_gb))
                        tier = matched_ext[0]
                rec_bin = _ENGINE_TO_BINARY.get(tier.engine, "")
                if rec_bin not in profile.installed_runtimes:
                    runnable = [
                        t
                        for t in plan.all_tiers
                        if t.fit != "incompatible"
                        and (not preferred_engine or t.engine == preferred_engine)
                        and _ENGINE_TO_BINARY.get(t.engine, "") in profile.installed_runtimes
                    ]
                    if runnable:
                        runnable.sort(key=lambda t: (fit_rank.get(t.fit, 5), -t.min_vram_gb))
                        tier = runnable[0]
            else:
                for cand in plan.all_tiers:
                    if cand.tier_id == tier_id:
                        tier = cand
                        break
            if tier is None:
                raise ValueError(f"Unknown tier_id: {tier_id!r}")

            bin_name = _ENGINE_TO_BINARY.get(tier.engine, "")
            if bin_name not in ALLOWED_BINARIES:
                raise ValueError(f"Unsupported runtime engine: {tier.engine!r}")

            if clean_model_path and bin_name == "llama-server" and not (
                Path(clean_model_path).is_file() and clean_model_path.lower().endswith(".gguf")
            ):
                raise ValueError(f"model_path must be a .gguf file for llama.cpp tiers: {clean_model_path}")
            if clean_model_path and bin_name == "vllm" and clean_model_path.lower().endswith((".gguf", ".strata")):
                raise ValueError(f"vllm tiers require a model directory or repo ID, not a .gguf/.strata file: {clean_model_path}")
            if clean_mmproj_path and bin_name != "llama-server":
                raise ValueError(
                    f"mmproj_path is only supported on llama.cpp tiers (selected engine: {tier.engine})"
                )

            resolved_bin = profile.installed_runtimes.get(bin_name)
            if not resolved_bin:
                install_hint = (
                    "Install llama.cpp (`brew install llama.cpp` on macOS, `winget install ggml.llamacpp` on Windows, "
                    "or download a prebuilt Vulkan/CUDA release from https://github.com/ggml-org/llama.cpp/releases)"
                    if bin_name == "llama-server"
                    else f"Install `{bin_name}` and ensure it is on your PATH."
                )
                raise FileNotFoundError(
                    f"Local runtime binary `{bin_name}` not found on this machine. {install_hint}"
                )

            argv = [resolved_bin] + list(tier.command_argv[1:])
            if context_length is not None:
                ctx_val = max(2048, min(1048576, int(context_length)))
                if bin_name == "llama-server":
                    if "-c" in argv:
                        idx = argv.index("-c")
                        if idx + 1 < len(argv):
                            argv[idx + 1] = str(ctx_val)
                    else:
                        argv.extend(["-c", str(ctx_val)])
                elif bin_name == "strata":
                    if "--context" in argv:
                        idx = argv.index("--context")
                        if idx + 1 < len(argv):
                            argv[idx + 1] = str(ctx_val)
                    else:
                        argv.extend(["--context", str(ctx_val)])
                elif bin_name == "vllm":
                    if "--max-model-len" in argv:
                        idx = argv.index("--max-model-len")
                        if idx + 1 < len(argv):
                            argv[idx + 1] = str(ctx_val)
                    else:
                        argv.extend(["--max-model-len", str(ctx_val)])

            env = dict(os.environ)
            merged_env: Dict[str, str] = {}

            def _apply_safe_env(source: Dict[str, str]) -> None:
                for k, v in source.items():
                    if k not in _ALLOWED_ENV_KEYS or not isinstance(v, str):
                        continue
                    if "\n" in v or "\r" in v or "\x00" in v or not _SAFE_ENV_VAL_RE.fullmatch(v):
                        continue
                    if k == "JAX_COMPILATION_CACHE_DIR":
                        if ".." in Path(v).parts or not os.path.isabs(v):
                            continue
                    env[k] = v
                    merged_env[k] = v

            _apply_safe_env(tier.env_vars)
            _apply_safe_env(extra_env or {})

            popen_kwargs: Dict[str, Any] = {
                "stdout": subprocess.PIPE,
                "stderr": subprocess.STDOUT,
                "env": env,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            else:
                popen_kwargs["start_new_session"] = True

            with self._lock:
                self._logs.clear()
                self._last_error = ""
                try:
                    proc = subprocess.Popen(argv, **popen_kwargs)
                except OSError as exc:
                    self._last_error = str(exc)
                    raise RuntimeError(f"Failed to launch {bin_name}: {exc}") from exc

                self._proc = proc
                self._tier = tier
                self._port = port
                self._started_at = time.time()
                self._command_argv = argv
                self._env_vars = merged_env
                self._detached_strata = (tier.engine == "strata")
                self._strata_bin = resolved_bin if tier.engine == "strata" else ""
                t = threading.Thread(target=self._drain_logs, args=(proc,), daemon=True, name="mb-runtime-log")
                t.start()
                self._log_thread = t
                return self._status_unlocked()

    def stop(self, timeout_s: float = 5.0) -> Dict[str, Any]:
        """Gracefully terminate the managed inference subprocess group (or detached Strata daemon) and clear stale state."""
        with self._lifecycle_lock:
            with self._lock:
                proc = self._proc
                is_strata = self._detached_strata
                strata_bin = self._strata_bin
            if is_strata and strata_bin:
                try:
                    subprocess.run(
                        [strata_bin, "launch", "--stop"],
                        capture_output=True,
                        timeout=max(2.0, float(timeout_s)),
                        check=False,
                    )
                except Exception:
                    pass
            if proc is not None and proc.poll() is None:
                wait_s = max(0.5, float(timeout_s))
                if os.name != "nt":
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                    except (ProcessLookupError, PermissionError, OSError):
                        try:
                            proc.terminate()
                        except OSError:
                            pass
                    try:
                        proc.wait(timeout=wait_s)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                        except (ProcessLookupError, PermissionError, OSError):
                            try:
                                proc.kill()
                            except OSError:
                                pass
                        try:
                            proc.wait(timeout=2.0)
                        except Exception:
                            pass
                else:
                    try:
                        proc.terminate()
                        proc.wait(timeout=wait_s)
                    except subprocess.TimeoutExpired:
                        try:
                            subprocess.run(
                                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                                capture_output=True,
                                timeout=3.0,
                                check=False,
                            )
                        except Exception:
                            pass
                        try:
                            proc.kill()
                            proc.wait(timeout=2.0)
                        except Exception:
                            pass
                    except OSError:
                        pass
            with self._lock:
                if self._proc is proc:
                    self._proc = None
                self._tier = None
                self._port = 8000
                self._started_at = 0.0
                self._command_argv = []
                self._env_vars = {}
                self._detached_strata = False
                self._strata_bin = ""
                return self._status_unlocked()

    def probe_ready(
        self,
        timeout_s: float = 1.5,
        *,
        expected_pid: Optional[int] = None,
        expected_port: Optional[int] = None,
    ) -> bool:
        with self._lock:
            proc = self._proc
            port = self._port
            detached_strata = self._detached_strata
        if proc is None:
            return False
        rc = proc.poll()
        if rc is not None and not (detached_strata and rc == 0):
            return False
        if expected_pid is not None and proc.pid != expected_pid:
            return False
        if expected_port is not None and port != expected_port:
            return False
        for path in ("/v1/models", "/health"):
            try:
                with _NO_PROXY_OPENER.open(f"http://127.0.0.1:{port}{path}", timeout=timeout_s) as resp:
                    if resp.status == 200:
                        with self._lock:
                            if self._proc is not proc:
                                return False
                            cur_rc = proc.poll()
                            if cur_rc is not None and not (self._detached_strata and cur_rc == 0):
                                return False
                        return True
            except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError):
                continue
        return False

    async def wait_until_ready(
        self,
        timeout_s: float = 180.0,
        *,
        expected_pid: Optional[int] = None,
        expected_port: Optional[int] = None,
    ) -> bool:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            with self._lock:
                proc = self._proc
                port = self._port
                detached_strata = self._detached_strata
            if proc is None:
                return False
            rc = proc.poll()
            if rc is not None and not (detached_strata and rc == 0):
                return False
            if expected_pid is not None and proc.pid != expected_pid:
                return False
            if expected_port is not None and port != expected_port:
                return False
            ready = await asyncio.to_thread(
                self.probe_ready,
                1.5,
                expected_pid=proc.pid,
                expected_port=port,
            )
            if ready:
                return True
            await asyncio.sleep(1.0)
        return False

    def _status_unlocked(self) -> Dict[str, Any]:
        proc = self._proc
        rc = proc.poll() if proc is not None else None
        # Detached `strata launch --no-tui --yes` exits 0 after daemonizing its background server;
        # treat as running only if the daemonized server port is actually bound (or within 2s grace after launch).
        detached_alive = False
        if self._detached_strata and proc is not None and rc == 0:
            if (time.time() - self._started_at) < 2.0 or not _is_loopback_port_free(self._port):
                detached_alive = True
        running = (proc is not None and rc is None) or detached_alive
        exit_code = None if (proc is None or running) else rc
        return {
            "running": running,
            "pid": proc.pid if (proc is not None and rc is None) else None,
            "exit_code": exit_code,
            "backend_url": f"http://127.0.0.1:{self._port}" if (running or self._tier) else "",
            "backend_type": _ENGINE_TO_BACKEND_TYPE.get(self._tier.engine, "llama.cpp") if self._tier else "",
            "port": self._port if (running or self._tier) else None,
            "tier_id": self._tier.tier_id if self._tier else "",
            "tier_label": self._tier.label if self._tier else "",
            "moe_offload_mode": self._tier.moe_offload_mode if self._tier else "",
            "uptime_s": round(max(0.0, time.time() - self._started_at), 1) if running else 0.0,
            "command": format_shell_command(self._command_argv, self._env_vars, os_name=platform.system()) if self._command_argv else "",
            "last_error": self._last_error,
            "logs_tail": list(self._logs)[-40:],
        }

    def status(self) -> Dict[str, Any]:
        with self._lock:
            st = self._status_unlocked()
        if st["running"]:
            st["ready"] = self.probe_ready(timeout_s=0.8)
        else:
            st["ready"] = False
        return st
