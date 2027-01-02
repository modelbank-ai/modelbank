"""External API Gateway, Access Control & Multi-Protocol Translators for ModelBank.

Pure Python stdlib (zero external dependencies):
  - Access scopes: local (127.0.0.1), lan (0.0.0.0), cloudflare (cloudflared quick tunnel), tailscale
  - Cryptographic API key generation (`sk-mb-...`), constant-time verification, 0600 atomic persistence
  - Managed `cloudflared` quick-tunnel subprocess with strict URL-only output filtering (no secret leakage)
  - Standards-compliant translators for:
      * Anthropic Messages API (`/v1/messages`, sync + SSE) -> Claude Code & Anthropic SDKs
      * OpenAI Responses API (`/v1/responses`, sync + SSE) -> Codex CLI & OpenAI Agents SDK
"""

from __future__ import annotations

import collections
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

VALID_ACCESS_SCOPES = ("local", "lan", "cloudflare", "tailscale")
_TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
_THINK_TAG_RE = re.compile(r"<think\s*>([\s\S]*?)</think\s*>", re.IGNORECASE)
_THINK_OPEN_RE = re.compile(r"<think\s*>([\s\S]*)$", re.IGNORECASE)
_API_KEY_PREFIX = "sk-mb-"


def generate_api_key() -> str:
    """Generate a cryptographically random `sk-mb-...` Bearer/API key."""
    return f"{_API_KEY_PREFIX}{secrets.token_urlsafe(24)}"


def mask_api_key(key: str) -> str:
    """Return a safely masked display version of an API key."""
    k = str(key or "").strip()
    if not k:
        return ""
    if len(k) <= 10:
        return k[:4] + "••••"
    return f"{k[:9]}••••••••{k[-4:]}"


def _is_usable_lan_ipv4(ip_str: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip_str)
    except ValueError:
        return False
    if addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
        return False
    return True


def detect_lan_ips() -> List[str]:
    """Discover usable non-loopback IPv4 addresses instantly without blocking on mDNS/DNS lookups."""
    found: List[str] = []
    # 1. Default-route UDP probe (never sends packets; OS fills local route IP in <0.5 ms)
    for probe_target in (("192.0.2.1", 80), ("10.255.255.255", 1)):
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.2)
            s.connect(probe_target)
            ip = str(s.getsockname()[0])
            if _is_usable_lan_ipv4(ip) and ip not in found:
                found.append(ip)
        except OSError:
            pass
        finally:
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass

    # 2. Fast local interface enumeration fallback (strictly no DNS/mDNS hostname resolution, which stalls 30s+ on macOS)
    if not found and os.name != "nt":
        for cmd in (["ip", "-4", "-o", "addr", "show"], ["ifconfig"]):
            bin_p = shutil.which(cmd[0])
            if not bin_p:
                continue
            try:
                out = subprocess.run(
                    [bin_p] + cmd[1:],
                    capture_output=True,
                    text=True,
                    timeout=0.5,
                    check=False,
                ).stdout or ""
                for m in re.finditer(r"\binet\s+(\d+\.\d+\.\d+\.\d+)\b", out):
                    ip = m.group(1)
                    if _is_usable_lan_ipv4(ip) and ip not in found:
                        found.append(ip)
                if found:
                    break
            except Exception:
                pass

    # Prefer RFC1918 private LAN addresses first
    private_ips = [ip for ip in found if ipaddress.IPv4Address(ip).is_private]
    other_ips = [ip for ip in found if ip not in private_ips]
    return private_ips + other_ips


def detect_cloudflared() -> Dict[str, Any]:
    """Detect whether the `cloudflared` CLI binary is available on PATH."""
    found = shutil.which("cloudflared") or ""
    return {"installed": bool(found), "path": found}


def detect_tailscale() -> Dict[str, Any]:
    """Detect whether Tailscale CLI is installed and has an active IPv4 Tailnet address."""
    found = shutil.which("tailscale") or ""
    if not found:
        return {"installed": False, "ip": "", "reachable": False}
    ip = ""
    try:
        proc = subprocess.run(
            [found, "ip", "-4"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode == 0:
            for line in (proc.stdout or "").splitlines():
                cand = line.strip()
                if _is_usable_lan_ipv4(cand):
                    ip = cand
                    break
    except Exception:
        pass
    return {"installed": True, "ip": ip, "reachable": bool(ip)}


def is_port_free(host: str, port: int) -> bool:
    """Check whether TCP (host, port) can currently be bound."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    s = socket.socket(family, socket.SOCK_STREAM)
    try:
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except OSError:
            pass


def choose_default_api_port(preferred: int = 8080, exclude_port: int = 0) -> int:
    """Pick an available default external API port without colliding with the Studio port."""
    candidates = [preferred, 8080, 8090, 11434, 8095, 8100]
    for p in candidates:
        if 1024 <= p <= 65535 and p != exclude_port and is_port_free("0.0.0.0", p):
            return p
    return preferred if (1024 <= preferred <= 65535 and preferred != exclude_port) else 8090


class ManagedCloudflaredTunnel:
    """Lifecycle manager for a `cloudflared` quick tunnel with URL-only filtered output."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._url: str = ""
        self._error: str = ""
        self._target_url: str = ""
        self._reader_thread: Optional[threading.Thread] = None

    @property
    def public_url(self) -> str:
        with self._lock:
            if self._proc is not None and self._proc.poll() is not None:
                return ""
            return self._url

    @property
    def running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    @property
    def last_error(self) -> str:
        with self._lock:
            return self._error

    def start(self, target_url: str, timeout_s: float = 12.0) -> str:
        """Start a quick tunnel pointing at a loopback HTTP target URL."""
        cf_bin = shutil.which("cloudflared")
        if not cf_bin:
            with self._lock:
                self._error = "cloudflared is not installed"
            raise FileNotFoundError(
                "cloudflared is not installed. Install via `brew install cloudflared` (macOS), "
                "`winget install Cloudflare.cloudflared` (Windows), or Cloudflare official packages."
            )

        with self._lock:
            old_proc = self._proc
            self._proc = None
            self._url = ""
            self._error = ""
            self._target_url = target_url
        if old_proc is not None:
            self._terminate_proc(old_proc)

        found_event = threading.Event()
        popen_kwargs: Dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(
            [cf_bin, "tunnel", "--no-autoupdate", "--url", target_url],
            **popen_kwargs,
        )

        def _drain() -> None:
            stream = proc.stdout
            if stream is None:
                return
            try:
                for line in stream:
                    m = _TUNNEL_URL_RE.search(line)
                    if m:
                        with self._lock:
                            if self._proc is proc and not self._url:
                                self._url = m.group(0)
                        found_event.set()
            except Exception:
                pass
            finally:
                found_event.set()

        reader = threading.Thread(target=_drain, daemon=True, name="mb-cloudflared-drain")
        with self._lock:
            if self._proc is not None:
                # A concurrent start() raced us; terminate ours cleanly
                self._terminate_proc(proc)
                raise RuntimeError("Concurrent cloudflared tunnel startup aborted")
            self._proc = proc
            self._reader_thread = reader
        reader.start()

        found_event.wait(timeout=timeout_s)
        with self._lock:
            url = self._url if self._proc is proc else ""
            exited = proc.poll() is not None
        if url:
            return url
        self.stop()
        err = (
            "cloudflared exited before producing a trycloudflare.com URL"
            if exited
            else f"Timed out ({timeout_s:.0f}s) waiting for trycloudflare.com URL"
        )
        with self._lock:
            self._error = err
        raise RuntimeError(err)

    @staticmethod
    def _terminate_proc(proc: subprocess.Popen) -> None:
        try:
            if proc.poll() is None:
                if os.name != "nt":
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                else:
                    proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    if os.name != "nt":
                        try:
                            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    else:
                        proc.kill()
                    proc.wait(timeout=2.0)
        except Exception:
            pass
        try:
            if proc.stdout is not None:
                proc.stdout.close()
        except Exception:
            pass

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            self._url = ""
            self._target_url = ""
        if proc is not None:
            self._terminate_proc(proc)


@dataclass
class ExternalAPIConfig:
    """Persisted External API Gateway settings."""

    enabled: bool = True
    access_scope: str = "local"  # local | lan | cloudflare | tailscale
    api_port: int = 0  # 0 = share main Studio port when local; >=1024 opens dedicated API listener
    require_api_key: bool = False
    api_key: str = ""
    cors_allow_all: bool = False

    def validate(self) -> None:
        if self.access_scope not in VALID_ACCESS_SCOPES:
            raise ValueError(
                f"Invalid access_scope={self.access_scope!r}; expected one of {VALID_ACCESS_SCOPES}"
            )
        if not isinstance(self.api_port, int) or isinstance(self.api_port, bool):
            raise ValueError("api_port must be an integer (0 or 1024..65535)")
        if self.api_port != 0 and not (1024 <= self.api_port <= 65535):
            raise ValueError("api_port must be 0 (share Studio port) or in range [1024, 65535]")


class ExternalAPIGateway:
    """Manages External API policy, API keys, LAN/Tunnel URLs, and live call telemetry."""

    def __init__(self, data_dir: str) -> None:
        self._lock = threading.RLock()
        self._data_dir = Path(data_dir).expanduser().resolve()
        self._state_file = self._data_dir / "api_gateway.json"
        self._config = ExternalAPIConfig()
        self.tunnel = ManagedCloudflaredTunnel()
        self._total_requests: int = 0
        self._by_protocol: Dict[str, int] = {
            "openai_chat": 0,
            "openai_responses": 0,
            "anthropic_messages": 0,
            "models": 0,
            "media": 0,
        }
        self._recent_calls: Deque[Dict[str, Any]] = collections.deque(maxlen=20)
        self._load()

    @property
    def config(self) -> ExternalAPIConfig:
        with self._lock:
            return ExternalAPIConfig(
                enabled=self._config.enabled,
                access_scope=self._config.access_scope,
                api_port=self._config.api_port,
                require_api_key=self._config.require_api_key,
                api_key=self._config.api_key,
                cors_allow_all=self._config.cors_allow_all,
            )

    def _load(self) -> None:
        if not self._state_file.is_file():
            return
        try:
            raw = json.loads(self._state_file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            scope = str(raw.get("access_scope") or "local").strip().lower()
            if scope not in VALID_ACCESS_SCOPES:
                scope = "local"
            port = raw.get("api_port", 0)
            if not isinstance(port, int) or isinstance(port, bool) or (port != 0 and not (1024 <= port <= 65535)):
                port = 0
            key = str(raw.get("api_key") or "").strip()
            req_key = bool(raw.get("require_api_key", False))
            if scope == "cloudflare":
                req_key = True
            if req_key and not key:
                key = generate_api_key()
            self._config = ExternalAPIConfig(
                enabled=bool(raw.get("enabled", True)),
                access_scope=scope,
                api_port=port,
                require_api_key=req_key,
                api_key=key,
                cors_allow_all=bool(raw.get("cors_allow_all", False)),
            )
        except Exception:
            pass

    def _save(self) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "enabled": self._config.enabled,
                "access_scope": self._config.access_scope,
                "api_port": self._config.api_port,
                "require_api_key": self._config.require_api_key,
                "api_key": self._config.api_key,
                "cors_allow_all": self._config.cors_allow_all,
            },
            indent=2,
            ensure_ascii=False,
        ).encode("utf-8")
        fd, tmp_path = tempfile.mkstemp(prefix=".api_gw_", dir=str(self._data_dir))
        try:
            if os.name != "nt":
                try:
                    os.fchmod(fd, 0o600)
                except OSError:
                    pass
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
            os.replace(tmp_path, str(self._state_file))
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def update(
        self,
        *,
        enabled: Optional[bool] = None,
        access_scope: Optional[str] = None,
        api_port: Optional[int] = None,
        require_api_key: Optional[bool] = None,
        cors_allow_all: Optional[bool] = None,
        rotate_key: bool = False,
    ) -> Tuple[ExternalAPIConfig, bool]:
        """Validate & atomically update settings. Returns (new_config, key_auto_created)."""
        key_auto_created = False
        with self._lock:
            nxt = ExternalAPIConfig(
                enabled=self._config.enabled if enabled is None else bool(enabled),
                access_scope=self._config.access_scope if access_scope is None else str(access_scope).strip().lower(),
                api_port=self._config.api_port if api_port is None else api_port,
                require_api_key=self._config.require_api_key if require_api_key is None else bool(require_api_key),
                api_key=self._config.api_key,
                cors_allow_all=self._config.cors_allow_all if cors_allow_all is None else bool(cors_allow_all),
            )
            nxt.validate()

            # Auto-enable API key whenever expanding access beyond localhost (matches Strata safety!)
            expanding_beyond_local = (
                access_scope is not None
                and nxt.access_scope != "local"
                and self._config.access_scope == "local"
                and require_api_key is None
            )
            if expanding_beyond_local:
                nxt.require_api_key = True
            # Public Cloudflare quick tunnel ALWAYS requires an API key
            if nxt.access_scope == "cloudflare":
                nxt.require_api_key = True

            if rotate_key or (nxt.require_api_key and not nxt.api_key):
                nxt.api_key = generate_api_key()
                key_auto_created = True

            self._config = nxt
            self._save()
            return self.config, key_auto_created

    def check_api_key(self, headers: Dict[str, str]) -> bool:
        """Verify Bearer / x-api-key header in constant time (UTF-8 bytes, fail-closed when key missing)."""
        with self._lock:
            if not self._config.require_api_key:
                return True
            expected = self._config.api_key
        if not expected:
            return False
        provided = (headers.get("x-api-key") or "").strip()
        if not provided:
            auth = (headers.get("authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                provided = auth[7:].strip()
        if not provided:
            return False
        return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))

    def record_call(
        self,
        *,
        protocol: str,
        method: str,
        path: str,
        model: str,
        status: int,
        latency_ms: float,
        source: str = "local",
    ) -> None:
        with self._lock:
            self._total_requests += 1
            if protocol in self._by_protocol:
                self._by_protocol[protocol] += 1
            else:
                self._by_protocol[protocol] = 1
            self._recent_calls.appendleft(
                {
                    "ts": round(time.time(), 3),
                    "protocol": protocol,
                    "method": method,
                    "path": path,
                    "model": str(model or "")[:120],
                    "status": int(status),
                    "latency_ms": round(float(latency_ms), 1),
                    "source": source,
                }
            )

    def build_status(
        self,
        *,
        main_host: str,
        main_port: int,
        ext_listening: bool,
        ext_bind_host: str,
        ext_bind_port: int,
        include_secret_key: bool = True,
    ) -> Dict[str, Any]:
        """Build JSON status payload for Studio UI and CLI inspection."""
        cfg = self.config
        lan_ips = detect_lan_ips()
        cf_info = detect_cloudflared()
        ts_info = detect_tailscale()
        tunnel_url = self.tunnel.public_url

        # Effective port exposed to external apps
        active_port = ext_bind_port if (ext_listening and ext_bind_port > 0) else main_port
        local_base = f"http://127.0.0.1:{active_port}"
        lan_urls = [f"http://{ip}:{active_port}" for ip in lan_ips]
        ts_url = f"http://{ts_info['ip']}:{active_port}" if ts_info.get("ip") else ""

        # Primary recommended URL for current scope
        primary_base = local_base
        if cfg.access_scope == "lan" and lan_urls:
            primary_base = lan_urls[0]
        elif cfg.access_scope == "cloudflare" and tunnel_url:
            primary_base = tunnel_url
        elif cfg.access_scope == "tailscale" and ts_url:
            primary_base = ts_url

        with self._lock:
            metrics = {
                "total_requests": self._total_requests,
                "by_protocol": dict(self._by_protocol),
            }
            recent = list(self._recent_calls)[:10]

        return {
            "enabled": cfg.enabled,
            "access_scope": cfg.access_scope,
            "api_port": cfg.api_port,
            "require_api_key": cfg.require_api_key,
            "cors_allow_all": cfg.cors_allow_all,
            "has_api_key": bool(cfg.api_key),
            "masked_api_key": mask_api_key(cfg.api_key) if cfg.api_key else "",
            "api_key": cfg.api_key if include_secret_key else "",
            "main_host": main_host,
            "main_port": main_port,
            "dedicated_listener": {
                "listening": bool(ext_listening),
                "host": ext_bind_host,
                "port": ext_bind_port,
            },
            "endpoints": {
                "primary_base": primary_base,
                "primary_v1": f"{primary_base}/v1",
                "local_base": local_base,
                "local_v1": f"{local_base}/v1",
                "lan_bases": lan_urls,
                "lan_v1": [f"{u}/v1" for u in lan_urls],
                "tailscale_base": ts_url,
                "tailscale_v1": f"{ts_url}/v1" if ts_url else "",
                "tunnel_base": tunnel_url,
                "tunnel_v1": f"{tunnel_url}/v1" if tunnel_url else "",
            },
            "capabilities": {
                "lan_ips": lan_ips,
                "cloudflared": cf_info,
                "tailscale": ts_info,
                "tunnel_running": self.tunnel.running,
                "tunnel_error": self.tunnel.last_error,
            },
            "protocols": [
                {"id": "openai_chat", "path": "/v1/chat/completions", "label": "OpenAI Chat + Tools"},
                {"id": "openai_responses", "path": "/v1/responses", "label": "OpenAI Responses + Tools"},
                {"id": "anthropic_messages", "path": "/v1/messages", "label": "Anthropic Messages + Tools"},
                {"id": "openai_models", "path": "/v1/models", "label": "Models Discovery"},
                {"id": "media", "path": "/v1/images/generations", "label": "Image & Video Generation"},
            ],
            "metrics": metrics,
            "recent_calls": recent,
        }


# ======================================================================
# Protocol Translators: Anthropic Messages API (/v1/messages)
# ======================================================================

def _extract_think_and_text(raw_content: str, existing_reasoning: str = "") -> Tuple[str, str]:
    """Split <think>...</think> spans from content, combining with existing reasoning_content."""
    thinks: List[str] = []
    if existing_reasoning and existing_reasoning.strip():
        thinks.append(existing_reasoning.strip())

    def _collect(m: re.Match) -> str:
        inner = (m.group(1) or "").strip()
        if inner:
            thinks.append(inner)
        return ""

    text = _THINK_TAG_RE.sub(_collect, str(raw_content or ""))
    open_m = _THINK_OPEN_RE.search(text)
    if open_m:
        inner = (open_m.group(1) or "").strip()
        if inner:
            thinks.append(inner)
        text = text[: open_m.start()]
    return "\n\n".join(thinks), text.strip()


def anthropic_error_type(status_code: int) -> str:
    """Map HTTP status codes to Anthropic `/v1/messages` error.type values."""
    return {
        400: "invalid_request_error",
        401: "authentication_error",
        403: "permission_error",
        404: "not_found_error",
        413: "request_too_large",
        429: "rate_limit_error",
        500: "api_error",
        502: "api_error",
        503: "api_error",
    }.get(status_code, "invalid_request_error" if status_code < 500 else "api_error")


def anthropic_error_body(status_code: int, message: str) -> Dict[str, Any]:
    return {
        "type": "error",
        "error": {
            "type": anthropic_error_type(status_code),
            "message": str(message or f"HTTP {status_code}"),
        },
    }


def anthropic_to_openai_request(body: Dict[str, Any], default_model: str) -> Dict[str, Any]:
    """Translate an Anthropic `/v1/messages` request into an OpenAI `/v1/chat/completions` request."""
    if not isinstance(body, dict):
        raise ValueError("Anthropic request body must be a JSON object")
    raw_messages = body.get("messages")
    if not isinstance(raw_messages, list) or not raw_messages:
        raise ValueError("'messages' must be a non-empty list")

    oai_messages: List[Dict[str, Any]] = []

    # 1. System prompt (string or list of text blocks)
    sys_val = body.get("system")
    if isinstance(sys_val, str) and sys_val.strip():
        oai_messages.append({"role": "system", "content": sys_val})
    elif isinstance(sys_val, list):
        sys_parts = [
            str(b.get("text") or "")
            for b in sys_val
            if isinstance(b, dict) and b.get("type") == "text" and b.get("text")
        ]
        if sys_parts:
            oai_messages.append({"role": "system", "content": "\n\n".join(sys_parts)})

    # 2. Messages (text, base64 images, tool_use, tool_result)
    for m in raw_messages:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "user").strip().lower()
        if role not in ("user", "assistant"):
            role = "user"
        content = m.get("content")
        if isinstance(content, str):
            oai_messages.append({"role": role, "content": content})
            continue
        if not isinstance(content, list):
            oai_messages.append({"role": role, "content": str(content or "")})
            continue

        if role == "assistant":
            text_parts: List[str] = []
            tool_calls: List[Dict[str, Any]] = []
            for blk in content:
                if not isinstance(blk, dict):
                    continue
                btype = str(blk.get("type") or "")
                if btype == "text":
                    text_parts.append(str(blk.get("text") or ""))
                elif btype == "tool_use":
                    tc_id = str(blk.get("id") or f"call_{uuid.uuid4().hex[:12]}")
                    tc_name = str(blk.get("name") or "")
                    tc_input = blk.get("input")
                    args_str = json.dumps(tc_input if isinstance(tc_input, dict) else {}, ensure_ascii=False)
                    tool_calls.append(
                        {
                            "id": tc_id,
                            "type": "function",
                            "function": {"name": tc_name, "arguments": args_str},
                        }
                    )
            msg_out: Dict[str, Any] = {"role": "assistant", "content": "\n".join(p for p in text_parts if p)}
            if tool_calls:
                msg_out["tool_calls"] = tool_calls
            oai_messages.append(msg_out)
        else:
            # User message may contain tool_result blocks (which map to separate role="tool" messages)
            user_parts: List[Dict[str, Any]] = []
            tool_msgs: List[Dict[str, Any]] = []
            for blk in content:
                if not isinstance(blk, dict):
                    continue
                btype = str(blk.get("type") or "")
                if btype == "text":
                    user_parts.append({"type": "text", "text": str(blk.get("text") or "")})
                elif btype == "image":
                    src = blk.get("source") if isinstance(blk.get("source"), dict) else {}
                    if src.get("type") == "base64" and src.get("data"):
                        mime = str(src.get("media_type") or "image/png")
                        user_parts.append(
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime};base64,{src['data']}"},
                            }
                        )
                    elif src.get("type") == "url" and src.get("url"):
                        user_parts.append({"type": "image_url", "image_url": {"url": str(src["url"])}})
                elif btype == "tool_result":
                    t_content = blk.get("content")
                    if isinstance(t_content, list):
                        t_str = "\n".join(
                            str(tb.get("text") or "") for tb in t_content if isinstance(tb, dict)
                        )
                    else:
                        t_str = str(t_content or "")
                    tool_msgs.append(
                        {
                            "role": "tool",
                            "tool_call_id": str(blk.get("tool_use_id") or ""),
                            "content": t_str,
                        }
                    )
            oai_messages.extend(tool_msgs)
            if user_parts:
                if all(p.get("type") == "text" for p in user_parts):
                    oai_messages.append({"role": "user", "content": "\n".join(p["text"] for p in user_parts)})
                else:
                    oai_messages.append({"role": "user", "content": user_parts})
            elif not tool_msgs:
                oai_messages.append({"role": "user", "content": ""})

    oai_req: Dict[str, Any] = {
        "model": str(body.get("model") or default_model).strip() or default_model,
        "messages": oai_messages,
        "stream": False,
    }
    if body.get("max_tokens") is not None:
        oai_req["max_tokens"] = body["max_tokens"]
    if body.get("temperature") is not None:
        oai_req["temperature"] = body["temperature"]
    if body.get("top_p") is not None:
        oai_req["top_p"] = body["top_p"]
    if isinstance(body.get("stop_sequences"), list) and body["stop_sequences"]:
        oai_req["stop"] = body["stop_sequences"]

    # Translate Anthropic tools -> OpenAI tools
    raw_tools = body.get("tools")
    if isinstance(raw_tools, list) and raw_tools:
        oai_tools = []
        for tl in raw_tools:
            if not isinstance(tl, dict) or not tl.get("name"):
                continue
            oai_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": str(tl["name"]),
                        "description": str(tl.get("description") or ""),
                        "parameters": tl.get("input_schema") if isinstance(tl.get("input_schema"), dict) else {"type": "object", "properties": {}},
                    },
                }
            )
        if oai_tools:
            oai_req["tools"] = oai_tools

    # Translate tool_choice
    tc = body.get("tool_choice")
    if isinstance(tc, dict):
        tct = str(tc.get("type") or "").lower()
        if tct == "auto":
            oai_req["tool_choice"] = "auto"
        elif tct == "none":
            oai_req["tool_choice"] = "none"
        elif tct == "any":
            oai_req["tool_choice"] = "required"
        elif tct == "tool" and tc.get("name"):
            oai_req["tool_choice"] = {"type": "function", "function": {"name": str(tc["name"])}}

    # Map Anthropic thinking config to 4-tier reasoning_effort
    thinking = body.get("thinking")
    if isinstance(thinking, dict):
        t_type = str(thinking.get("type") or "").lower()
        if t_type == "disabled":
            oai_req["chat_template_kwargs"] = {"reasoning_effort": "off", "enable_thinking": False}
        elif t_type == "enabled":
            budget = thinking.get("budget_tokens")
            eff = "xhigh" if isinstance(budget, int) and budget >= 16384 else "high"
            oai_req["chat_template_kwargs"] = {"reasoning_effort": eff, "enable_thinking": True}

    return oai_req


def openai_to_anthropic_response(oai_resp: Dict[str, Any], requested_model: str) -> Dict[str, Any]:
    """Translate an OpenAI Chat Completion response into an Anthropic Messages response."""
    raw_choice = (oai_resp.get("choices") or [{}])[0] if isinstance(oai_resp.get("choices"), list) else {}
    choice = raw_choice if isinstance(raw_choice, dict) else {}
    msg = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    finish = str(choice.get("finish_reason") or "stop")
    usage = oai_resp.get("usage") if isinstance(oai_resp.get("usage"), dict) else {}

    reasoning, clean_text = _extract_think_and_text(
        str(msg.get("content") or ""),
        str(msg.get("reasoning_content") or msg.get("reasoning") or ""),
    )

    blocks: List[Dict[str, Any]] = []
    if reasoning:
        blocks.append({"type": "thinking", "thinking": reasoning})
    if clean_text:
        blocks.append({"type": "text", "text": clean_text})

    tool_calls = msg.get("tool_calls")
    has_tool_use = False
    if isinstance(tool_calls, list):
        for tc in tool_calls:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed_in = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                if not isinstance(parsed_in, dict):
                    parsed_in = {"value": parsed_in}
            except Exception:
                parsed_in = {}
            blocks.append(
                {
                    "type": "tool_use",
                    "id": str(tc.get("id") or f"toolu_{uuid.uuid4().hex[:16]}"),
                    "name": str(fn.get("name") or ""),
                    "input": parsed_in,
                }
            )
            has_tool_use = True

    if not blocks:
        blocks.append({"type": "text", "text": ""})

    stop_reason = "tool_use" if (has_tool_use or finish == "tool_calls") else (
        "max_tokens" if finish == "length" else "end_turn"
    )
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"
    out: Dict[str, Any] = {
        "id": msg_id,
        "type": "message",
        "role": "assistant",
        "model": str(oai_resp.get("model") or requested_model),
        "content": blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": int(usage.get("prompt_tokens") or 0),
            "output_tokens": int(usage.get("completion_tokens") or 0),
        },
    }
    if oai_resp.get("modelbank_meta") is not None:
        out["modelbank_meta"] = oai_resp["modelbank_meta"]
    return out


def anthropic_sse_events_from_response(anth_resp: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Emit standards-compliant Anthropic `/v1/messages` SSE event frames."""
    usage = anth_resp.get("usage") or {"input_tokens": 0, "output_tokens": 0}
    events: List[Tuple[str, Dict[str, Any]]] = [
        (
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": anth_resp.get("id"),
                    "type": "message",
                    "role": "assistant",
                    "model": anth_resp.get("model"),
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": {"input_tokens": usage.get("input_tokens", 0), "output_tokens": 0},
                },
            },
        )
    ]
    for idx, blk in enumerate(anth_resp.get("content") or []):
        btype = blk.get("type")
        if btype == "thinking":
            events.append(("content_block_start", {"type": "content_block_start", "index": idx, "content_block": {"type": "thinking", "thinking": ""}}))
            events.append(("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "thinking_delta", "thinking": blk.get("thinking", "")}}))
            events.append(("content_block_stop", {"type": "content_block_stop", "index": idx}))
        elif btype == "tool_use":
            events.append(("content_block_start", {"type": "content_block_start", "index": idx, "content_block": {"type": "tool_use", "id": blk.get("id"), "name": blk.get("name"), "input": {}}}))
            events.append(("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "input_json_delta", "partial_json": json.dumps(blk.get("input") or {}, ensure_ascii=False)}}))
            events.append(("content_block_stop", {"type": "content_block_stop", "index": idx}))
        else:
            events.append(("content_block_start", {"type": "content_block_start", "index": idx, "content_block": {"type": "text", "text": ""}}))
            txt = str(blk.get("text") or "")
            if txt:
                events.append(("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "text_delta", "text": txt}}))
            events.append(("content_block_stop", {"type": "content_block_stop", "index": idx}))

    events.append(
        (
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": anth_resp.get("stop_reason", "end_turn"), "stop_sequence": None},
                "usage": {"output_tokens": usage.get("output_tokens", 0)},
            },
        )
    )
    events.append(("message_stop", {"type": "message_stop"}))
    return events


# ======================================================================
# Protocol Translators: OpenAI Responses API (/v1/responses)
# ======================================================================

def responses_to_openai_request(body: Dict[str, Any], default_model: str) -> Dict[str, Any]:
    """Translate an OpenAI `/v1/responses` request (used by Codex CLI & Agents SDK) into Chat Completions."""
    if not isinstance(body, dict):
        raise ValueError("Responses request body must be a JSON object")
    oai_messages: List[Dict[str, Any]] = []

    instr = body.get("instructions")
    if isinstance(instr, str) and instr.strip():
        oai_messages.append({"role": "system", "content": instr})

    raw_input = body.get("input")
    if isinstance(raw_input, str):
        oai_messages.append({"role": "user", "content": raw_input})
    elif isinstance(raw_input, list):
        for item in raw_input:
            if isinstance(item, str):
                oai_messages.append({"role": "user", "content": item})
                continue
            if not isinstance(item, dict):
                continue
            itype = str(item.get("type") or "")
            if itype == "function_call_output":
                raw_out = item.get("output")
                if isinstance(raw_out, (dict, list)):
                    out_str = json.dumps(raw_out, ensure_ascii=False)
                elif raw_out is None:
                    out_str = ""
                else:
                    out_str = str(raw_out)
                oai_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(item.get("call_id") or ""),
                        "content": out_str,
                    }
                )
                continue
            if itype == "function_call":
                raw_args = item.get("arguments")
                args_str = (
                    json.dumps(raw_args, ensure_ascii=False)
                    if isinstance(raw_args, (dict, list))
                    else str(raw_args if raw_args is not None else "{}")
                )
                tc_entry = {
                    "id": str(item.get("call_id") or f"call_{uuid.uuid4().hex[:12]}"),
                    "type": "function",
                    "function": {
                        "name": str(item.get("name") or ""),
                        "arguments": args_str,
                    },
                }
                if (
                    oai_messages
                    and oai_messages[-1].get("role") == "assistant"
                    and isinstance(oai_messages[-1].get("tool_calls"), list)
                ):
                    oai_messages[-1]["tool_calls"].append(tc_entry)
                else:
                    oai_messages.append(
                        {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [tc_entry],
                        }
                    )
                continue
            role = str(item.get("role") or "user").strip().lower()
            if role == "developer":
                role = "system"
            if role not in ("system", "user", "assistant", "tool"):
                role = "user"
            content = item.get("content")
            if isinstance(content, str):
                oai_messages.append({"role": role, "content": content})
            elif isinstance(content, list):
                parts: List[Dict[str, Any]] = []
                for p in content:
                    if not isinstance(p, dict):
                        continue
                    pt = str(p.get("type") or "")
                    if pt in ("input_text", "output_text", "text"):
                        parts.append({"type": "text", "text": str(p.get("text") or "")})
                    elif pt == "input_image" and p.get("image_url"):
                        url_val = p["image_url"]
                        parts.append(
                            {
                                "type": "image_url",
                                "image_url": {"url": url_val if isinstance(url_val, str) else str(url_val.get("url") or "")},
                            }
                        )
                if parts and all(x.get("type") == "text" for x in parts):
                    oai_messages.append({"role": role, "content": "\n".join(x["text"] for x in parts)})
                elif parts:
                    oai_messages.append({"role": role, "content": parts})
                else:
                    oai_messages.append({"role": role, "content": ""})
    else:
        raise ValueError("'input' must be a string or list of items")

    if not oai_messages:
        raise ValueError("Responses request produced no valid messages")

    oai_req: Dict[str, Any] = {
        "model": str(body.get("model") or default_model).strip() or default_model,
        "messages": oai_messages,
        "stream": False,
    }
    if body.get("max_output_tokens") is not None:
        oai_req["max_tokens"] = body["max_output_tokens"]
    if body.get("temperature") is not None:
        oai_req["temperature"] = body["temperature"]
    if body.get("top_p") is not None:
        oai_req["top_p"] = body["top_p"]

    raw_tools = body.get("tools")
    if isinstance(raw_tools, list) and raw_tools:
        oai_tools = []
        for tl in raw_tools:
            if not isinstance(tl, dict):
                continue
            if tl.get("type") == "function" and isinstance(tl.get("function"), dict):
                oai_tools.append(tl)
            elif tl.get("type") == "function" and tl.get("name"):
                oai_tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": str(tl["name"]),
                            "description": str(tl.get("description") or ""),
                            "parameters": tl.get("parameters") if isinstance(tl.get("parameters"), dict) else {"type": "object", "properties": {}},
                        },
                    }
                )
        if oai_tools:
            oai_req["tools"] = oai_tools

    if body.get("tool_choice") is not None:
        tc_r = body["tool_choice"]
        if isinstance(tc_r, str) and tc_r in ("auto", "none", "required"):
            oai_req["tool_choice"] = tc_r
        elif isinstance(tc_r, dict) and tc_r.get("type") == "function" and tc_r.get("name"):
            oai_req["tool_choice"] = {"type": "function", "function": {"name": str(tc_r["name"])}}

    reasoning_obj = body.get("reasoning")
    if isinstance(reasoning_obj, dict) and reasoning_obj.get("effort"):
        oai_req["reasoning_effort"] = str(reasoning_obj["effort"]).strip().lower()

    return oai_req


def openai_to_responses_response(oai_resp: Dict[str, Any], requested_model: str) -> Dict[str, Any]:
    """Translate an OpenAI Chat Completion response into an OpenAI `/v1/responses` object."""
    raw_choice = (oai_resp.get("choices") or [{}])[0] if isinstance(oai_resp.get("choices"), list) else {}
    choice = raw_choice if isinstance(raw_choice, dict) else {}
    msg = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    usage = oai_resp.get("usage") if isinstance(oai_resp.get("usage"), dict) else {}

    reasoning, clean_text = _extract_think_and_text(
        str(msg.get("content") or ""),
        str(msg.get("reasoning_content") or msg.get("reasoning") or ""),
    )

    output_items: List[Dict[str, Any]] = []
    if reasoning:
        output_items.append(
            {
                "id": f"rs_{uuid.uuid4().hex[:16]}",
                "type": "reasoning",
                "summary": [{"type": "summary_text", "text": reasoning}],
            }
        )
    if clean_text or not msg.get("tool_calls"):
        output_items.append(
            {
                "id": f"msg_{uuid.uuid4().hex[:16]}",
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": clean_text, "annotations": []}],
            }
        )

    tool_calls = msg.get("tool_calls")
    if isinstance(tool_calls, list):
        for tc in tool_calls:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
            output_items.append(
                {
                    "id": f"fc_{uuid.uuid4().hex[:16]}",
                    "type": "function_call",
                    "status": "completed",
                    "call_id": str(tc.get("id") or f"call_{uuid.uuid4().hex[:12]}"),
                    "name": str(fn.get("name") or ""),
                    "arguments": str(fn.get("arguments") or "{}"),
                }
            )

    in_tok = int(usage.get("prompt_tokens") or 0)
    out_tok = int(usage.get("completion_tokens") or 0)
    out: Dict[str, Any] = {
        "id": f"resp_{uuid.uuid4().hex[:24]}",
        "object": "response",
        "created_at": int(time.time()),
        "status": "completed",
        "model": str(oai_resp.get("model") or requested_model),
        "output": output_items,
        "output_text": clean_text,
        "usage": {
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
        },
    }
    if oai_resp.get("modelbank_meta") is not None:
        out["modelbank_meta"] = oai_resp["modelbank_meta"]
    return out


def responses_sse_events_from_response(resp_obj: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Emit standards-compliant OpenAI `/v1/responses` SSE event frames."""
    base_stub = {
        "id": resp_obj.get("id"),
        "object": "response",
        "created_at": resp_obj.get("created_at"),
        "status": "in_progress",
        "model": resp_obj.get("model"),
        "output": [],
    }
    events: List[Tuple[str, Dict[str, Any]]] = [
        ("response.created", {"type": "response.created", "response": base_stub}),
        ("response.in_progress", {"type": "response.in_progress", "response": base_stub}),
    ]
    for idx, item in enumerate(resp_obj.get("output") or []):
        events.append(("response.output_item.added", {"type": "response.output_item.added", "output_index": idx, "item": item}))
        if item.get("type") == "message":
            parts = item.get("content") or []
            txt = parts[0].get("text", "") if parts else ""
            events.append(("response.content_part.added", {"type": "response.content_part.added", "item_id": item.get("id"), "output_index": idx, "content_index": 0, "part": {"type": "output_text", "text": ""}}))
            if txt:
                events.append(("response.output_text.delta", {"type": "response.output_text.delta", "item_id": item.get("id"), "output_index": idx, "content_index": 0, "delta": txt}))
            events.append(("response.output_text.done", {"type": "response.output_text.done", "item_id": item.get("id"), "output_index": idx, "content_index": 0, "text": txt}))
        events.append(("response.output_item.done", {"type": "response.output_item.done", "output_index": idx, "item": item}))

    events.append(("response.completed", {"type": "response.completed", "response": resp_obj}))
    return events
