"""Configuration schema and atomic JSON persistence for ModelBank Engine."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Union

VALID_NOTIFICATION_MODES = ("offline_only", "hybrid_badge", "silent_audited")
VALID_BACKEND_TYPES = ("strata", "vllm", "llama.cpp", "custom")
VALID_COLLABORATION_MODES = ("off", "auto", "multi_expert")


@dataclass
class ModelBankConfig:
    """Runtime configuration for the ModelBank Engine serving and self-evolving runtime."""

    backend_base_url: str = "http://127.0.0.1:8000"
    backend_type: str = "custom"
    backend_model: str = "ModelBank/ModelBank-MB1-Ultra"
    backend_api_key: str = ""
    backend_timeout_s: float = 120.0
    backend_max_retries: int = 1
    backend_cb_failure_threshold: int = 3
    backend_cb_recovery_timeout_s: float = 15.0
    backend_drain_timeout_s: float = 30.0
    host: str = "127.0.0.1"
    port: int = 8088
    data_dir: str = "./modelbank_data"
    notification_mode: str = "silent_audited"  # Zero pollution in message.content; structured modelbank_meta + audit_log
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
    web_timeout_s: float = 3.0
    auto_detect_network: bool = True
    network_probe_timeout_s: float = 0.8
    cb_failure_threshold: int = 3
    cb_recovery_timeout_s: float = 30.0
    kb_top_k: int = 3
    enable_single_flight: bool = True
    enable_speculative_prefetch: bool = True
    prefetch_max_load_ratio: float = 0.70
    collaboration_mode: str = "auto"  # off | auto | multi_expert (Test-Time Multi-Expert Collaboration)
    collaboration_timeout_s: float = 45.0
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
        self.backend_base_url = self.backend_base_url.rstrip("/")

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
        tmp.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(target)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "ModelBankConfig":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Config file must contain a JSON object")
        return cls.from_dict(raw)


# Backwards-compatible alias
EvolveConfig = ModelBankConfig
