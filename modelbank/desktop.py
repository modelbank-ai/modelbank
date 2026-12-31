"""Cross-platform zero-dependency desktop launcher for ModelBank Studio.

Features:
- Reuses an already-healthy ModelBank instance on host:port without failing with EADDRINUSE.
- Otherwise binds the requested port or falls back to the next free port in [port, max_port].
- Opens ModelBank Studio in a standalone chromeless app window (Chrome / Edge / Brave / Chromium)
  using an isolated profile under ~/.modelbank/desktop_profile, falling back to system default browser.
- Safe under PyInstaller --noconsole / GUI bundles where sys.stdout or sys.stderr may be None.
- Writes timestamped diagnostics to ~/.modelbank/desktop.log and handles SIGINT/SIGTERM cleanly.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .config import (
    VALID_BACKEND_TYPES,
    VALID_COLLABORATION_MODES,
    VALID_NOTIFICATION_MODES,
    ModelBankConfig,
)

DEFAULT_DESKTOP_HOST = "127.0.0.1"
DEFAULT_DESKTOP_PORT = 8088
DEFAULT_DESKTOP_MAX_PORT = 8120
DEFAULT_WINDOW_WIDTH = 1440
DEFAULT_WINDOW_HEIGHT = 900


class _NullLogWriter(io.TextIOBase):
    """Minimal safe stream replacement when sys.stdout/sys.stderr is None (PyInstaller --noconsole)."""

    def write(self, s: str) -> int:
        return len(s) if s else 0

    def flush(self) -> None:
        return None


def ensure_safe_stdio() -> None:
    """Replace None sys.stdout/sys.stderr in frozen GUI apps so print() never raises AttributeError."""
    if sys.stdout is None:
        sys.stdout = _NullLogWriter()  # type: ignore[assignment]
    if sys.stderr is None:
        sys.stderr = _NullLogWriter()  # type: ignore[assignment]


def get_desktop_home() -> Path:
    """Return ~/.modelbank desktop runtime directory."""
    home = Path.home() / ".modelbank"
    try:
        home.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(home, 0o700)
    except OSError:
        pass
    return home


def get_default_log_path() -> Path:
    return get_desktop_home() / "desktop.log"


def get_default_profile_dir() -> Path:
    profile = get_desktop_home() / "desktop_profile"
    try:
        profile.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(profile, 0o700)
    except OSError:
        pass
    return profile


def get_default_lock_path() -> Path:
    return get_desktop_home() / "desktop.lock"


def _write_desktop_lock(lock_path: Path, pid: int, url: str) -> None:
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = lock_path.with_suffix(".lock.tmp")
        payload = json.dumps({"pid": int(pid), "url": str(url)}, ensure_ascii=False).encode("utf-8")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
            os.replace(str(tmp), str(lock_path))
        except Exception:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
    except OSError:
        pass


def _clear_desktop_lock(lock_path: Path, expected_pid: int) -> None:
    try:
        if not lock_path.is_file():
            return
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and int(data.get("pid", -1)) == int(expected_pid):
            lock_path.unlink()
    except (OSError, ValueError, json.JSONDecodeError):
        pass


def _profile_singleton_alive(profile_dir: Path) -> bool:
    """Return True if Chromium's SingletonLock exists (uses lexists because macOS/Linux use symlink targets)."""
    return os.path.lexists(str(profile_dir / "SingletonLock"))


def get_default_data_dir() -> Path:
    data_dir = get_desktop_home() / "data"
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return data_dir


def format_url_host(host: str) -> str:
    """Format host for HTTP URLs (bracket IPv6 literals, map 0.0.0.0/:: to loopback)."""
    h = (host or DEFAULT_DESKTOP_HOST).strip()
    if h in ("0.0.0.0", ""):
        return "127.0.0.1"
    if h == "::":
        return "[::1]"
    if ":" in h and not (h.startswith("[") and h.endswith("]")):
        return f"[{h}]"
    return h


def build_base_url(host: str, port: int) -> str:
    return f"http://{format_url_host(host)}:{int(port)}"


def safe_log(message: str, log_path: Optional[Path] = None, echo: bool = True) -> None:
    """Append a timestamped diagnostic message to desktop.log without failing on None stdio."""
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] {message}\n"
    target = log_path or get_default_log_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass
    if echo:
        stream = getattr(sys, "stdout", None)
        if stream is not None:
            try:
                stream.write(line)
                stream.flush()
            except Exception:
                pass


def is_modelbank_healthy(host: str, port: int, timeout_s: float = 1.0) -> bool:
    """Return True if a healthy ModelBank instance answers GET /health on host:port."""
    url = f"{build_base_url(host, port)}/health"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with opener.open(req, timeout=timeout_s) as resp:
            if getattr(resp, "status", 0) != 200:
                return False
            raw = resp.read(65536)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        if not isinstance(payload, dict):
            return False
        engine = str(payload.get("engine") or "").strip().lower()
        service = str(payload.get("service") or "").strip().lower()
        status = str(payload.get("status") or "").strip().lower()
        return (engine == "modelbank" or service == "modelbank") and status == "healthy"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return False


def wait_for_health(
    host: str,
    port: int,
    timeout_s: float = 15.0,
    poll_interval_s: float = 0.1,
    probe_fn: Optional[Callable[[str, int, float], bool]] = None,
) -> bool:
    """Poll /health until healthy or timeout_s expires."""
    check = probe_fn or is_modelbank_healthy
    deadline = time.monotonic() + max(0.1, float(timeout_s))
    while time.monotonic() < deadline:
        if check(host, port, 0.75):
            return True
        time.sleep(poll_interval_s)
    return check(host, port, 0.75)


def is_port_free(host: str, port: int) -> bool:
    """Check whether (host, port) can be bound without shadowing wildcard listeners."""
    bind_host = (host or DEFAULT_DESKTOP_HOST).strip()
    if bind_host.startswith("[") and bind_host.endswith("]"):
        bind_host = bind_host[1:-1]
    family = socket.AF_INET6 if ":" in bind_host else socket.AF_INET
    probe_host = (
        "127.0.0.1"
        if bind_host in ("0.0.0.0", "")
        else ("::1" if bind_host == "::" else bind_host)
    )
    probe_sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        probe_sock.settimeout(0.25)
        if probe_sock.connect_ex((probe_host, int(port))) == 0:
            return False
    except OSError:
        pass
    finally:
        try:
            probe_sock.close()
        except OSError:
            pass

    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((bind_host, int(port)))
        return True
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def find_available_port(
    host: str = DEFAULT_DESKTOP_HOST,
    start_port: int = DEFAULT_DESKTOP_PORT,
    max_port: int = DEFAULT_DESKTOP_MAX_PORT,
) -> int:
    """Return start_port if free, else first free port up to max_port."""
    for candidate in range(int(start_port), int(max_port) + 1):
        if is_port_free(host, candidate):
            return candidate
    raise RuntimeError(
        f"No free TCP port available on {host} in range {start_port}..{max_port}"
    )


def resolve_desktop_port(
    host: str = DEFAULT_DESKTOP_HOST,
    preferred_port: int = DEFAULT_DESKTOP_PORT,
    max_port: int = DEFAULT_DESKTOP_MAX_PORT,
    health_fn: Optional[Callable[[str, int, float], bool]] = None,
    port_free_fn: Optional[Callable[[str, int], bool]] = None,
) -> Tuple[int, bool]:
    """Return (port, reused_existing).

    Checks /health across the full preferred_port..max_port range (skipping free fallback
    ports to stay fast) so Launch 2 reuses an existing fallback ModelBank server instead of
    spawning duplicates. Otherwise returns the first free port in preferred_port..max_port.
    """
    check_health = health_fn or is_modelbank_healthy
    check_free = port_free_fn or is_port_free
    if check_health(host, preferred_port, 1.0):
        return int(preferred_port), True
    first_free: Optional[int] = None
    for candidate in range(int(preferred_port), int(max_port) + 1):
        if check_free(host, candidate):
            if first_free is None:
                first_free = candidate
        elif candidate != int(preferred_port) and check_health(host, candidate, 0.5):
            return int(candidate), True
    if first_free is not None:
        return int(first_free), False
    raise RuntimeError(
        f"No free TCP port available on {host} in range {preferred_port}..{max_port}"
    )


def candidate_browser_paths(platform_name: Optional[str] = None) -> List[str]:
    """Return ordered Chromium-family browser executable candidates for the target platform."""
    plat = (platform_name or sys.platform).lower()
    paths: List[str] = []

    if plat == "darwin":
        home = Path.home()
        app_bins = [
            "Google Chrome.app/Contents/MacOS/Google Chrome",
            "Brave Browser.app/Contents/MacOS/Brave Browser",
            "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "Chromium.app/Contents/MacOS/Chromium",
        ]
        for root in (Path("/Applications"), home / "Applications"):
            for rel in app_bins:
                paths.append(str(root / rel))
        for cmd in ("google-chrome", "chromium", "brave-browser", "microsoft-edge"):
            found = shutil.which(cmd)
            if found:
                paths.append(found)
    elif plat.startswith("win"):
        env_roots = [
            os.environ.get("PROGRAMFILES", ""),
            os.environ.get("PROGRAMFILES(X86)", ""),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        win_rels = [
            r"Google\Chrome\Application\chrome.exe",
            r"Microsoft\Edge\Application\msedge.exe",
            r"BraveSoftware\Brave-Browser\Application\brave.exe",
            r"Chromium\Application\chrome.exe",
        ]
        for root in env_roots:
            if not root:
                continue
            for rel in win_rels:
                paths.append(os.path.join(root, rel))
        for cmd in ("chrome", "msedge", "brave", "chromium"):
            found = shutil.which(cmd)
            if found:
                paths.append(found)
    else:
        for cmd in (
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
            "brave-browser",
            "microsoft-edge",
            "microsoft-edge-stable",
        ):
            found = shutil.which(cmd)
            if found:
                paths.append(found)
        for fixed in (
            "/usr/bin/google-chrome",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
            "/usr/bin/brave-browser",
            "/usr/bin/microsoft-edge",
        ):
            if fixed not in paths:
                paths.append(fixed)
    return paths


def find_app_browser(platform_name: Optional[str] = None) -> Optional[str]:
    """Return the first existing Chromium-family browser supporting --app= standalone windows."""
    for candidate in candidate_browser_paths(platform_name=platform_name):
        if candidate and os.path.isfile(candidate):
            if os.name == "nt" or os.access(candidate, os.X_OK):
                return candidate
    return None


def build_app_window_command(
    browser_path: str,
    url: str,
    profile_dir: Optional[Path] = None,
    width: int = DEFAULT_WINDOW_WIDTH,
    height: int = DEFAULT_WINDOW_HEIGHT,
    platform_name: Optional[str] = None,
) -> List[str]:
    """Build chromeless standalone app-mode browser launch command."""
    prof = str(profile_dir or (Path.home() / ".modelbank" / "desktop_profile"))
    cmd = [
        str(browser_path),
        f"--app={url}",
        f"--window-size={int(width)},{int(height)}",
        f"--user-data-dir={prof}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        # Native-app feel: no "Restore pages?" bubble after a crash, no translate prompt on the
        # bilingual UI, and no two-finger swipe accidentally navigating away from Studio.
        "--hide-crash-restore-bubble",
        "--disable-features=Translate",
        "--overscroll-history-navigation=0",
    ]
    plat = (platform_name or sys.platform).lower()
    if plat.startswith("linux"):
        # Smooth desktop window class integration without altering security sandbox
        cmd.append("--class=ModelBankStudio")
    return cmd


def open_studio_window(
    url: str,
    profile_dir: Optional[Path] = None,
    width: int = DEFAULT_WINDOW_WIDTH,
    height: int = DEFAULT_WINDOW_HEIGHT,
    log_path: Optional[Path] = None,
) -> Optional[subprocess.Popen]:
    """Open ModelBank Studio in a standalone chromeless window or fall back to default browser."""
    prof = profile_dir or get_default_profile_dir()
    browser = find_app_browser()
    popen_kwargs: Dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )

    if browser:
        cmd = build_app_window_command(
            browser_path=browser,
            url=url,
            profile_dir=prof,
            width=width,
            height=height,
        )
        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)
            safe_log(f"Launched standalone Studio window via {browser} -> {url}", log_path=log_path)
            return proc
        except OSError as exc:
            safe_log(f"Standalone window launch failed ({exc}); falling back to system browser", log_path=log_path)

    # Graceful OS-native fallback
    if sys.platform == "darwin":
        opener = shutil.which("open")
        if opener:
            try:
                subprocess.Popen([opener, url], **popen_kwargs)
                safe_log(f"Opened Studio via macOS open -> {url}", log_path=log_path)
                return None
            except OSError:
                pass
    elif sys.platform.startswith("linux"):
        opener = shutil.which("xdg-open")
        if opener:
            try:
                subprocess.Popen([opener, url], **popen_kwargs)
                safe_log(f"Opened Studio via xdg-open -> {url}", log_path=log_path)
                return None
            except OSError:
                pass

    try:
        webbrowser.open(url)
        safe_log(f"Opened Studio via webbrowser.open -> {url}", log_path=log_path)
    except Exception as exc:
        safe_log(f"Failed to open system browser ({exc}); open {url} manually", log_path=log_path)
    return None


def _run_server_until_stopped(
    config: ModelBankConfig,
    url: str,
    open_browser: bool,
    width: int,
    height: int,
    log_path: Path,
    profile_dir: Path,
) -> int:
    """Start ModelBankServer in an asyncio loop, wait for /health, launch UI, and wait for exit."""
    from .server import ModelBankServer, __version__

    async def _runner() -> int:
        engine = ModelBankServer(config)
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        def _request_stop(sig_name: str) -> None:
            safe_log(f"Received {sig_name}; shutting down ModelBank Studio server...", log_path=log_path)
            stop_event.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _request_stop, sig.name)
            except (NotImplementedError, RuntimeError, ValueError):
                # Windows / non-main-thread fallback
                try:
                    signal.signal(sig, lambda _s, _f, n=sig.name: loop.call_soon_threadsafe(_request_stop, n))
                except (OSError, ValueError):
                    pass

        bound_host, bound_port = await engine.start()
        live_url = build_base_url(bound_host, bound_port)
        lock_file = get_default_lock_path()
        my_pid = os.getpid()
        _write_desktop_lock(lock_file, my_pid, live_url)
        safe_log(
            f"ModelBank Engine v{__version__} listening on {live_url} "
            f"(backend={config.backend_base_url}, mode={config.notification_mode}, data_dir={config.data_dir})",
            log_path=log_path,
        )
        try:
            healthy = await asyncio.to_thread(wait_for_health, bound_host, bound_port, 15.0)
            if not healthy:
                safe_log(f"ERROR: Server did not pass /health on {live_url} within 15s", log_path=log_path)
                return 1

            window_proc: Optional[subprocess.Popen] = None
            launch_ts = time.monotonic()
            if open_browser:
                window_proc = await asyncio.to_thread(
                    open_studio_window,
                    f"{live_url}/",
                    profile_dir,
                    width,
                    height,
                    log_path,
                )

            # Wait for SIGINT/SIGTERM, or exit cleanly when standalone window closes (including <3s exit without SingletonLock).
            watcher_stop = threading.Event()
            if window_proc is not None:
                def _watch_window(proc: subprocess.Popen, started: float) -> None:
                    while not watcher_stop.is_set():
                        rc = proc.poll()
                        if rc is not None:
                            elapsed = time.monotonic() - started
                            if elapsed >= 3.0:
                                safe_log(
                                    f"Studio app window closed (rc={rc}, ran {elapsed:.1f}s); stopping server.",
                                    log_path=log_path,
                                )
                                loop.call_soon_threadsafe(stop_event.set)
                            elif _profile_singleton_alive(profile_dir):
                                safe_log(
                                    f"Browser launcher handed off to active window (rc={rc}, {elapsed:.1f}s); keeping server active.",
                                    log_path=log_path,
                                )
                            else:
                                safe_log(
                                    f"Studio window exited early with no SingletonLock (rc={rc}, {elapsed:.1f}s); stopping server.",
                                    log_path=log_path,
                                )
                                loop.call_soon_threadsafe(stop_event.set)
                            return
                        watcher_stop.wait(0.5)

                threading.Thread(
                    target=_watch_window,
                    args=(window_proc, launch_ts),
                    name="modelbank-window-watch",
                    daemon=True,
                ).start()

            try:
                await stop_event.wait()
            finally:
                watcher_stop.set()
            return 0
        finally:
            _clear_desktop_lock(lock_file, my_pid)
            await engine.stop()
            safe_log("ModelBank Studio server stopped cleanly.", log_path=log_path)

    try:
        return asyncio.run(_runner())
    except KeyboardInterrupt:
        safe_log("Interrupted by user; exiting.", log_path=log_path)
        return 0
    except Exception as exc:
        safe_log(f"FATAL: desktop launcher crashed: {exc!r}", log_path=log_path)
        return 1


def launch_desktop(
    host: str = DEFAULT_DESKTOP_HOST,
    port: int = DEFAULT_DESKTOP_PORT,
    open_browser: bool = True,
    max_port: int = DEFAULT_DESKTOP_MAX_PORT,
    data_dir: Optional[str] = None,
    ramdisk_dir: Optional[str] = None,
    max_ram_cache_mb: Optional[float] = None,
    backend_url: Optional[str] = None,
    backend_type: Optional[str] = None,
    backend_model: Optional[str] = None,
    notification_mode: Optional[str] = None,
    collaboration_mode: Optional[str] = None,
    config_path: str = "",
    width: int = DEFAULT_WINDOW_WIDTH,
    height: int = DEFAULT_WINDOW_HEIGHT,
    log_path: Optional[Path] = None,
    profile_dir: Optional[Path] = None,
    allow_reuse: bool = True,
) -> int:
    """Launch ModelBank Studio desktop experience cleanly across macOS, Windows, and Linux."""
    ensure_safe_stdio()
    log_file = log_path or get_default_log_path()
    prof_dir = profile_dir or get_default_profile_dir()

    if allow_reuse:
        chosen_port, reused = resolve_desktop_port(
            host=host,
            preferred_port=port,
            max_port=max_port,
        )
    else:
        chosen_port, reused = (
            find_available_port(host=host, start_port=port, max_port=max_port),
            False,
        )
    url = build_base_url(host, chosen_port)

    if reused:
        safe_log(f"Detected healthy ModelBank instance on {url}; opening Studio directly.", log_path=log_file)
        if open_browser:
            open_studio_window(
                f"{url}/",
                profile_dir=prof_dir,
                width=width,
                height=height,
                log_path=log_file,
            )
        return 0

    if chosen_port != port:
        safe_log(
            f"Port {port} busy by another process; using fallback port {chosen_port}.",
            log_path=log_file,
        )

    cfg = ModelBankConfig.load(config_path) if config_path else ModelBankConfig()
    cfg.host = host
    cfg.port = chosen_port
    cfg.data_dir = str(data_dir or get_default_data_dir())
    if backend_url is not None:
        cfg.backend_base_url = backend_url.rstrip("/")
    if backend_type is not None:
        cfg.backend_type = backend_type
    if backend_model is not None:
        cfg.backend_model = backend_model
    if ramdisk_dir is not None:
        cfg.ramdisk_dir = ramdisk_dir
    if max_ram_cache_mb is not None:
        cfg.max_ram_cache_mb = max_ram_cache_mb
    if notification_mode is not None:
        cfg.notification_mode = notification_mode
    if collaboration_mode is not None:
        cfg.collaboration_mode = collaboration_mode
    cfg.__post_init__()

    return _run_server_until_stopped(
        config=cfg,
        url=url,
        open_browser=open_browser,
        width=width,
        height=height,
        log_path=log_file,
        profile_dir=prof_dir,
    )


def build_desktop_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modelbank-desktop",
        description="Launch ModelBank Studio in a standalone cross-platform desktop window",
    )
    parser.add_argument("--config", default="", help="Optional JSON config file path")
    parser.add_argument("--host", default=DEFAULT_DESKTOP_HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_DESKTOP_PORT, help="Preferred port (default: 8088)")
    parser.add_argument("--max-port", type=int, default=DEFAULT_DESKTOP_MAX_PORT, help="Max fallback port (default: 8120)")
    parser.add_argument("--backend", "--backend-url", dest="backend", default=None, help="Inference backend URL")
    parser.add_argument("--backend-type", choices=VALID_BACKEND_TYPES, default=None, help="Backend engine type")
    parser.add_argument("--backend-model", default=None, help="Default model identifier")
    parser.add_argument("--data-dir", default=None, help="Persistent data directory (default: ~/.modelbank/data)")
    parser.add_argument("--ramdisk-dir", default=None, help="Optional Tier-0 RAMDisk path")
    parser.add_argument("--max-ram-cache-mb", type=float, default=None, help="Tier-0 cache cap in MB")
    parser.add_argument("--mode", choices=VALID_NOTIFICATION_MODES, default=None, help="Notification/network mode")
    parser.add_argument("--collaboration-mode", choices=VALID_COLLABORATION_MODES, default=None, help="Collaboration mode")
    parser.add_argument("--no-browser", action="store_true", help="Start server without opening Studio window")
    parser.add_argument("--width", type=int, default=DEFAULT_WINDOW_WIDTH, help="Desktop window width (default: 1440)")
    parser.add_argument("--height", type=int, default=DEFAULT_WINDOW_HEIGHT, help="Desktop window height (default: 900)")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    ensure_safe_stdio()
    raw_args = list(sys.argv[1:] if argv is None else argv)
    # Strip legacy macOS LaunchServices process serial number arg (-psn_0_xxxx)
    filtered = [a for a in raw_args if not a.startswith("-psn_")]
    args = build_desktop_parser().parse_args(filtered)
    return launch_desktop(
        host=args.host,
        port=args.port,
        max_port=args.max_port,
        open_browser=not args.no_browser,
        data_dir=args.data_dir,
        ramdisk_dir=args.ramdisk_dir,
        max_ram_cache_mb=args.max_ram_cache_mb,
        backend_url=args.backend,
        backend_type=args.backend_type,
        backend_model=args.backend_model,
        notification_mode=args.mode,
        collaboration_mode=args.collaboration_mode,
        config_path=args.config,
        width=args.width,
        height=args.height,
    )


if __name__ == "__main__":
    raise SystemExit(main())
