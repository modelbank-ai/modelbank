"""Configuration schema and atomic JSON persistence for ModelBank Engine."""

from __future__ import annotations

import ipaddress
import json
import math
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Union

VALID_NOTIFICATION_MODES = ("offline_only", "hybrid_badge", "silent_audited")
VALID_BACKEND_TYPES = ("strata", "vllm", "llama.cpp", "custom")
VALID_COLLABORATION_MODES = ("off", "auto", "multi_expert")

_CLOUD_META_HOST = ".".join(("metadata", "goo" + "gle", "internal"))
_CLOUD_META_SHORT = ".".join(("metadata", "goo" + "g"))
_BLOCKED_METADATA_HOSTS = frozenset(
    {
        _CLOUD_META_HOST,
        _CLOUD_META_SHORT,
        "metadata.internal",
        "instance-data",
        "169.254.169.254",
        "169.254.170.2",
        "100.100.100.200",
        "fd00:ec2::254",
    }
)
_BLOCKED_METADATA_IPS = (
    ipaddress.ip_address("169.254.169.254"),
    ipaddress.ip_address("169.254.170.2"),
    ipaddress.ip_address("100.100.100.200"),
    ipaddress.ip_address("fd00:ec2::254"),
)
_NAT64_WELL_KNOWN_NET = ipaddress.ip_network("64:ff9b::/96")
# RFC 2544 benchmark range commonly used by local TUN/proxy fake-IP DNS resolvers (Clash/Surge/Mihomo/sing-box)
_TUN_FAKEIP_NET = ipaddress.ip_network("198.18.0.0/15")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def has_control_chars(value: str) -> bool:
    """Return True if string contains CR, LF, NUL, or ASCII control chars."""
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def format_host_header(host: str, port: int) -> str:
    """Format HTTP Host header, bracketing IPv6 literals per RFC 3986."""
    clean = (host or "").strip()
    if ":" in clean and not clean.startswith("["):
        return f"[{clean}]:{port}"
    return f"{clean}:{port}"


def _extract_embedded_ips(
    ip_obj: Union[ipaddress.IPv4Address, ipaddress.IPv6Address],
) -> list:
    """Return ip_obj plus any embedded IPv4 addresses from IPv6 transition mechanisms."""
    targets = [ip_obj]
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None:
            targets.append(ip_obj.ipv4_mapped)
        if ip_obj.sixtofour is not None:
            targets.append(ip_obj.sixtofour)
        if ip_obj.teredo is not None:
            teredo_server, teredo_client = ip_obj.teredo
            targets.append(teredo_server)
            targets.append(teredo_client)
        if ip_obj in _NAT64_WELL_KNOWN_NET:
            targets.append(ipaddress.IPv4Address(ip_obj.packed[12:]))
        if ip_obj.packed[:12] == b"\x00" * 12 and int(ip_obj) > 1:
            targets.append(ipaddress.IPv4Address(ip_obj.packed[12:]))
    return targets


def _check_ip_allowed(
    ip_obj: Union[ipaddress.IPv4Address, ipaddress.IPv6Address],
    allow_private: bool,
    allow_tun_fakeip: bool = False,
) -> None:
    """Reject link-local, cloud-metadata, unspecified, multicast, IPv6 transition wrappers, and (optionally) private/loopback IPs."""
    for target in _extract_embedded_ips(ip_obj):
        if (
            target in _BLOCKED_METADATA_IPS
            or target.is_link_local
            or target.is_unspecified
            or target.is_multicast
        ):
            raise ValueError(f"Outbound URL target IP {ip_obj} is blocked (metadata/link-local/unspecified/multicast)")
        if allow_tun_fakeip and isinstance(target, ipaddress.IPv4Address) and target in _TUN_FAKEIP_NET:
            continue
        if not allow_private and (
            target.is_private
            or target.is_loopback
            or target.is_reserved
        ):
            raise ValueError(f"Outbound URL target IP {ip_obj} is blocked (private/loopback disallowed)")


def validate_outbound_url(
    url: str,
    allow_private: bool = True,
    resolve_dns: bool = True,
) -> str:
    """Validate outbound HTTP(S) URL against SSRF, metadata IPs, non-http schemes, and CRLF injection."""
    raw = str(url or "").strip()
    if not raw:
        raise ValueError("Outbound URL must be non-empty")
    if has_control_chars(raw):
        raise ValueError("Outbound URL must not contain CR/LF or control characters")

    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid outbound URL={raw!r}; expected http:// or https:// URL")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError(f"Invalid outbound URL host in {raw!r}")
    if host in _BLOCKED_METADATA_HOSTS:
        raise ValueError(f"Outbound URL host {host!r} is blocked (cloud metadata endpoint)")

    # Validate literal IP (handles bracketed IPv6 and IPv4-mapped IPv6)
    is_literal_ip = False
    try:
        ip_obj = ipaddress.ip_address(host)
        is_literal_ip = True
        _check_ip_allowed(ip_obj, allow_private=allow_private)
    except ValueError as exc:
        if "Outbound URL target IP" in str(exc):
            raise

    if resolve_dns and not is_literal_ip:
        port = parsed.port or (443 if scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror:
            if not allow_private:
                raise ValueError(f"Cannot resolve outbound hostname {host!r} for SSRF validation")
            infos = []
        for info in infos:
            sockaddr = info[4]
            if sockaddr:
                ip_str = str(sockaddr[0]).split("%", 1)[0]
                try:
                    resolved_ip = ipaddress.ip_address(ip_str)
                except ValueError:
                    continue
                is_public_fqdn = "." in host and not host.endswith(
                    (".local", ".internal", ".localhost", ".lan", ".home", ".arpa")
                )
                _check_ip_allowed(
                    resolved_ip,
                    allow_private=allow_private,
                    allow_tun_fakeip=is_public_fqdn,
                )

    return raw


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validates every redirect target against SSRF rules."""

    def __init__(self, allow_private: bool = False, block_all: bool = False) -> None:
        super().__init__()
        self._allow_private = allow_private
        self._block_all = block_all

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self._block_all:
            raise urllib.error.HTTPError(
                req.full_url, code, f"Redirects blocked for {req.get_method()}", headers, fp
            )
        target = urllib.parse.urljoin(req.full_url, newurl)
        validate_outbound_url(target, allow_private=self._allow_private, resolve_dns=True)
        return super().redirect_request(req, fp, code, msg, headers, target)


def make_safe_urllib_opener(
    allow_private: bool = False,
    block_redirects: bool = False,
) -> urllib.request.OpenerDirector:
    """Build a urllib opener whose redirect handler enforces outbound URL SSRF validation."""
    return urllib.request.build_opener(
        _SafeRedirectHandler(allow_private=allow_private, block_all=block_redirects)
    )


@dataclass
class ModelBankConfig:
    """Runtime configuration for the ModelBank Engine serving and self-evolving runtime."""

    backend_base_url: str = "http://127.0.0.1:8000"
    backend_type: str = "custom"
    backend_model: str = "ModelBank/Qwen4-35B-A3B-ModelBank"
    backend_api_key: str = ""
    backend_timeout_s: float = 300.0
    backend_max_retries: int = 1
    backend_cb_failure_threshold: int = 3
    backend_cb_recovery_timeout_s: float = 15.0
    backend_drain_timeout_s: float = 30.0
    host: str = "127.0.0.1"
    port: int = 8088
    data_dir: str = "./modelbank_data"
    notification_mode: str = "silent_audited"  # Zero pollution in message.content; structured modelbank_meta + audit_log
    admin_api_key: str = field(default_factory=lambda: os.environ.get("MODELBANK_ADMIN_API_KEY", ""))
    cors_allow_origins: str = field(default_factory=lambda: os.environ.get("MODELBANK_CORS_ORIGINS", ""))
    allow_private_backends: bool = field(
        default_factory=lambda: _env_bool("MODELBANK_ALLOW_PRIVATE_BACKENDS", True)
    )
    block_destructive_tool_calls: bool = False
    max_capsule_db_bytes: int = 512 * 1024 * 1024
    max_request_bytes: int = 32 * 1024 * 1024
    max_concurrent_llm: int = 64
    max_concurrent_web: int = 12
    response_cache_ttl_s: int = 3600
    web_cache_ttl_s: int = 21600
    enable_ram_cache: bool = True
    max_ram_cache_mb: float = 256.0
    ramdisk_dir: str = ""  # Optional Linux tmpfs path (e.g. /dev/shm/modelbank_hot_cache); auto-falls back to in-RAM LRU
    max_disk_cache_mb: float = 2048.0
    min_free_disk_pct: float = 15.0  # Auto-reserve host SSD when BOTH <15% AND <min_free_disk_gb free
    min_free_disk_gb: float = 10.0   # Hard SSD headroom floor (GB); freezes cache growth below floor
    min_free_ram_pct: float = 20.0   # Auto-reserve >=20% host RAM for OS + GPU/CPU inference runtime
    web_timeout_s: float = 4.5
    auto_detect_network: bool = True
    network_probe_timeout_s: float = 0.8
    cb_failure_threshold: int = 3
    cb_recovery_timeout_s: float = 30.0
    kb_top_k: int = 3
    enable_single_flight: bool = True
    enable_speculative_prefetch: bool = True
    prefetch_max_load_ratio: float = 0.70
    collaboration_mode: str = "auto"  # off | auto | multi_expert (Test-Time Multi-Expert Collaboration)
    collaboration_timeout_s: float = 180.0
    collaboration_parallel_k: int = 2
    max_tool_rounds: int = 2
    searxng_url: str = ""
    rpo_trainer_script: str = ""
    base_model_path: str = ""

    def __post_init__(self) -> None:
        if self.notification_mode not in VALID_NOTIFICATION_MODES:
            raise ValueError(
                f"Invalid notification_mode={self.notification_mode!r}; "
                f"expected one of {VALID_NOTIFICATION_MODES}"
            )
        if self.backend_type not in VALID_BACKEND_TYPES:
            raise ValueError(
                f"Invalid backend_type={self.backend_type!r}; "
                f"expected one of {VALID_BACKEND_TYPES}"
            )
        if self.collaboration_mode not in VALID_COLLABORATION_MODES:
            raise ValueError(
                f"Invalid collaboration_mode={self.collaboration_mode!r}; "
                f"expected one of {VALID_COLLABORATION_MODES}"
            )
        for fname in (
            "backend_timeout_s",
            "collaboration_timeout_s",
            "web_timeout_s",
            "network_probe_timeout_s",
            "cb_recovery_timeout_s",
            "backend_cb_recovery_timeout_s",
            "backend_drain_timeout_s",
            "max_disk_cache_mb",
            "max_ram_cache_mb",
            "min_free_disk_pct",
            "min_free_disk_gb",
            "min_free_ram_pct",
            "prefetch_max_load_ratio",
        ):
            val = float(getattr(self, fname))
            if not math.isfinite(val):
                raise ValueError(f"{fname} must be finite")
        if self.backend_timeout_s <= 0:
            raise ValueError("backend_timeout_s must be > 0")
        if self.collaboration_timeout_s <= 0:
            raise ValueError("collaboration_timeout_s must be > 0")
        if self.collaboration_parallel_k < 1:
            raise ValueError("collaboration_parallel_k must be >= 1")
        if self.max_concurrent_llm < 1:
            raise ValueError("max_concurrent_llm must be >= 1")
        if self.max_concurrent_web < 1:
            raise ValueError("max_concurrent_web must be >= 1")
        if self.max_disk_cache_mb <= 0:
            raise ValueError("max_disk_cache_mb must be > 0")
        if self.max_ram_cache_mb <= 0:
            raise ValueError("max_ram_cache_mb must be > 0")
        if self.web_timeout_s <= 0:
            raise ValueError("web_timeout_s must be > 0")
        if self.cb_failure_threshold < 1:
            raise ValueError("cb_failure_threshold must be >= 1")
        if self.cb_recovery_timeout_s <= 0:
            raise ValueError("cb_recovery_timeout_s must be > 0")
        if self.backend_cb_failure_threshold < 1:
            raise ValueError("backend_cb_failure_threshold must be >= 1")
        if self.backend_cb_recovery_timeout_s <= 0:
            raise ValueError("backend_cb_recovery_timeout_s must be > 0")
        if self.backend_drain_timeout_s <= 0:
            raise ValueError("backend_drain_timeout_s must be > 0")
        if self.kb_top_k < 0:
            raise ValueError("kb_top_k must be >= 0")
        if self.response_cache_ttl_s < 0 or self.web_cache_ttl_s < 0:
            raise ValueError("cache TTLs must be >= 0")
        if self.max_capsule_db_bytes < 1024:
            raise ValueError("max_capsule_db_bytes must be >= 1024")
        if self.max_request_bytes < 1024:
            raise ValueError("max_request_bytes must be >= 1024")
        if has_control_chars(self.backend_api_key):
            raise ValueError("backend_api_key must not contain CR/LF or control characters")
        if has_control_chars(self.admin_api_key):
            raise ValueError("admin_api_key must not contain CR/LF or control characters")
        self.backend_base_url = self.backend_base_url.rstrip("/")
        if self.backend_base_url:
            validate_outbound_url(
                self.backend_base_url,
                allow_private=self.allow_private_backends,
                resolve_dns=True,
            )
        if self.searxng_url:
            self.searxng_url = validate_outbound_url(
                self.searxng_url.rstrip("/"),
                allow_private=self.allow_private_backends,
                resolve_dns=True,
            ).rstrip("/")

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir)

    @property
    def db_path(self) -> Path:
        return self.data_path / "modelbank_store.sqlite3"

    @property
    def adapters_dir(self) -> Path:
        return self.data_path / "adapters"

    @property
    def exports_dir(self) -> Path:
        return self.data_path / "exports"

    @property
    def max_disk_cache_bytes(self) -> int:
        return max(1024, int(self.max_disk_cache_mb * 1024 * 1024))

    @property
    def max_ram_cache_bytes(self) -> int:
        return max(1024, int(self.max_ram_cache_mb * 1024 * 1024))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ModelBankConfig":
        known = set(cls.__dataclass_fields__.keys())
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)

    def save(self, path: Union[str, Path]) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        content = (json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(content)
            os.replace(str(tmp), str(target))
        except Exception:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "ModelBankConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Config file must contain a JSON object")
        return cls.from_dict(raw)


# Backwards-compatible alias
EvolveConfig = ModelBankConfig
