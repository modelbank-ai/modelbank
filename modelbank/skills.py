"""Pluggable Hot-Swappable Skill Cartridge Hub for ModelBank Engine v1.1+.

Enables modular "plug-and-play" domain skill expansion WITHOUT retraining or
re-merging the base model, while mathematically eliminating cross-tier
interference via Effort-Tier Isolation (e.g. keeping specialist short-CoT LoRA
cartridges isolated to `off`/`low`/`high` so native `xhigh` deep Olympiad math
& competitive programming weights remain 100% untouched).

Supports three execution backends seamlessly:
  1. `vllm`      : Per-request dynamic LoRA routing (`model=<lora_name>`) + graceful
                   base-model fallback if an adapter is not currently loaded.
  2. `llama.cpp` : Native per-request `lora: [{"id": N, "scale": S}]` scaling
                   (`scale=0.0` on isolated efforts/disabled/no-match, `scale=cartridge.scale` on match).
  3. `harness`   : Universal prompt + tool-schema + deterministic validator skill
                   injection that works on ANY standard Chat Completions backend even with
                   zero LoRA weights attached.

Pure Python standard library only. Security-hardened against path traversal,
Windows UNC probing, symlink escapes, oversized manifests, NaN/Inf JSON corruption,
and concurrent lock contention.
"""
from __future__ import annotations

import copy
import json
import math
import ntpath
import os
import pathlib
import re
import stat
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .config import has_control_chars

_SKILL_ID_RE = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,63}\Z")
_VLLM_NAME_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}\Z")
_VALID_EFFORTS = frozenset({"off", "low", "high", "xhigh"})
_EFFORT_ALIASES = {
    "off": "off",
    "none": "off",
    "low": "low",
    "minimal": "low",
    "medium": "high",
    "high": "high",
    "xhigh": "xhigh",
}
_VALID_BUCKETS = frozenset({
    "code",
    "math_logic",
    "knowledge_qa",
    "terminal_swe",
    "osworld_gui",
    "browsecomp_research",
    "science_math_arc",
    "visual_3d",
    "visual_aesthetic_3d",
    "zh_strict",
    "general",
    "*",
})
_BUCKET_ALIASES = {
    "visual_aesthetic_3d": "visual_3d",
}
_VALID_ADAPTER_FORMATS = frozenset({"harness", "peft_dir", "gguf_lora", "vllm_lora"})
_MAX_MANIFEST_BYTES = 262_144
_MAX_REGISTRY_BYTES = _MAX_MANIFEST_BYTES * 8
_MAX_CARTRIDGES = 64
_MAX_SYSTEM_PROMPT_CHARS = 8_192
_MAX_KEYWORDS = 64
_MAX_BUCKETS = 16
_MAX_EFFORTS_LIST = 16

# Built-in lightweight prompt-harness starter cartridges (default disabled -> zero surprise!)
_BUILTIN_TEMPLATES: List[Dict[str, Any]] = [
    {
        "skill_id": "mb1-gencoding-3d",
        "name": "GenCoding & 3D Craft",
        "name_zh": "泛编程与 3D / 着色器工坊",
        "version": "1.1.0",
        "description": "Self-contained WebGL2/GLSL, Three.js, Canvas, SVG, and OpenSCAD visual engineering harness (xhigh-isolated).",
        "description_zh": "单文件 WebGL2/GLSL、Three.js、Canvas、SVG 与 OpenSCAD 视觉工程卡带（严格隔离 xhigh 推理）。",
        "adapter_format": "harness",
        "adapter_path": "",
        "vllm_lora_name": "",
        "llamacpp_lora_id": None,
        "scale": 1.0,
        "enabled": False,
        "priority": 70,
        "trigger_buckets": ["visual_3d"],
        "trigger_keywords": ["webgl", "glsl", "shader", "three.js", "threejs", "canvas", "openscad", "svg", "3d", "着色器", "动画"],
        "allowed_efforts": ["off", "low", "high"],
        "system_prompt": (
            "[Skill Cartridge: mb1-gencoding-3d] Produce clean, self-contained, zero-CDN runnable code with "
            "high-craft aesthetics, WCAG-compliant contrast, responsive viewport handling, and smooth 60fps rendering."
        ),
        "builtin": True,
    },
    {
        "skill_id": "mb1-cua-supertools",
        "name": "Computer-Use & SuperTools",
        "name_zh": "桌面操控与超强工具链",
        "version": "1.1.0",
        "description": "OSWorld GUI coordinate precision, parallel tool batching, and destructive-command abstention (xhigh-isolated).",
        "description_zh": "OSWorld 桌面坐标精准定位、多工具并行调用与高危命令拦截护栏（严格隔离 xhigh 推理）。",
        "adapter_format": "harness",
        "adapter_path": "",
        "vllm_lora_name": "",
        "llamacpp_lora_id": None,
        "scale": 1.0,
        "enabled": False,
        "priority": 80,
        "trigger_buckets": ["osworld_gui", "terminal_swe"],
        "trigger_keywords": ["click", "screenshot", "browser", "terminal", "shell", "osworld", "gui", "点击", "截屏", "桌面"],
        "allowed_efforts": ["off", "low", "high"],
        "system_prompt": (
            "[Skill Cartridge: mb1-cua-supertools] Verify screen bounds before GUI actions, batch independent "
            "read-only tool calls in parallel, preserve strict JSON schema types, and refuse destructive root commands."
        ),
        "builtin": True,
    },
    {
        "skill_id": "mb1-zh-strict",
        "name": "Strict Chinese Writing & Constraints",
        "name_zh": "中文严苛约束写作",
        "version": "1.1.0",
        "description": "Exact character-count, formatting, ban-word, and stylistic precision for Chinese constraints (xhigh-isolated).",
        "description_zh": "中文精确字数、禁用词、押韵与多维结构约束校验卡带（严格隔离 xhigh 推理）。",
        "adapter_format": "harness",
        "adapter_path": "",
        "vllm_lora_name": "",
        "llamacpp_lora_id": None,
        "scale": 1.0,
        "enabled": False,
        "priority": 75,
        "trigger_buckets": ["zh_strict"],
        "trigger_keywords": ["字数", "禁用词", "每句", "藏头", "押韵", "不得出现", "严格按照"],
        "allowed_efforts": ["off", "low", "high"],
        "system_prompt": (
            "[Skill Cartridge: mb1-zh-strict] Count every character, sentence ending, and forbidden token "
            "strictly before finalizing; output only the verified final Chinese text without extra meta commentary."
        ),
        "builtin": True,
    },
]


def _require_str(raw: Any, field_name: str, *, default: str = "", allow_none: bool = True) -> str:
    if raw is None:
        if allow_none:
            return default
        raise ValueError(f"'{field_name}' must be a string")
    if not isinstance(raw, str):
        raise ValueError(f"'{field_name}' must be a string")
    return raw


def _reject_unsafe_path_string(raw: str, field_name: str) -> str:
    if has_control_chars(raw):
        raise ValueError(f"'{field_name}' contains forbidden control characters")
    path_s = raw.strip()
    if path_s.startswith(("\\\\", "//")):
        raise ValueError(f"'{field_name}' must not be a UNC or network share path")
    if os.name == "nt" and path_s.lower().startswith("\\\\?\\"):
        raise ValueError(f"'{field_name}' must not use Windows device namespace paths")
    return path_s


def _safe_basename(raw_path: str) -> str:
    if "\\" in raw_path:
        return ntpath.basename(raw_path)
    return pathlib.Path(raw_path).name


def _read_bounded_file(path_obj: pathlib.Path, max_bytes: int, *, reject_symlink: bool = False) -> bytes:
    """Safely read a regular file with bounded byte cap (and optional O_NOFOLLOW symlink block)."""
    if reject_symlink and path_obj.is_symlink():
        raise ValueError("Symlink files are not permitted for skill manifests")
    flags = os.O_RDONLY
    if reject_symlink and hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        fd = os.open(str(path_obj), flags)
    except OSError as exc:
        raise ValueError("Unable to open manifest file") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("Manifest path must be a regular file")
        if st.st_size > max_bytes:
            raise ValueError(f"Skill manifest exceeds {max_bytes} byte limit")
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            data = fh.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"Skill manifest exceeds {max_bytes} byte limit")
        return data
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def normalize_effort_alias(effort: Any, *, default: str = "low") -> str:
    if effort is None:
        return default
    raw = str(effort).strip().lower()
    return _EFFORT_ALIASES.get(raw, default)


def validate_skill_id(skill_id: Any) -> str:
    if not isinstance(skill_id, str):
        raise ValueError("Invalid skill_id: must be a string")
    if has_control_chars(skill_id):
        raise ValueError("Invalid skill_id: contains forbidden control characters")
    sid = skill_id.strip()
    if not _SKILL_ID_RE.fullmatch(sid):
        raise ValueError(
            "Invalid skill_id: must be 1-64 lowercase alphanumeric characters (plus '.', '_', '-'), starting with [a-z0-9]"
        )
    return sid


def validate_adapter_path(adapter_format: str, raw_path: Any) -> str:
    raw_s = _require_str(raw_path, "adapter_path", default="")
    if adapter_format == "harness":
        return ""
    path_s = _reject_unsafe_path_string(raw_s, "adapter_path")
    if adapter_format == "vllm_lora" and not path_s:
        return ""
    if not path_s:
        raise ValueError(f"adapter_path is required for adapter_format={adapter_format!r}")
    expanded = pathlib.Path(path_s).expanduser()
    if expanded.is_symlink():
        raise ValueError("adapter_path must not be a symlink")
    p = expanded.resolve()
    if not p.exists():
        raise ValueError(f"adapter_path does not exist: {_safe_basename(path_s)}")
    if adapter_format == "gguf_lora":
        if not p.is_file() or p.suffix.lower() != ".gguf":
            raise ValueError("gguf_lora adapter_path must be an existing .gguf file")
    elif adapter_format == "peft_dir":
        if p.is_dir():
            if not (p / "adapter_config.json").is_file():
                raise ValueError("peft_dir adapter_path must contain adapter_config.json")
        elif p.is_file() and p.suffix.lower() == ".safetensors":
            pass
        else:
            raise ValueError("peft_dir adapter_path must be a PEFT adapter directory or .safetensors file")
    elif adapter_format == "vllm_lora":
        if p.is_dir():
            if not (p / "adapter_config.json").is_file():
                raise ValueError("vllm_lora directory must contain adapter_config.json")
        elif p.is_file() and p.suffix.lower() == ".safetensors":
            pass
        else:
            raise ValueError("vllm_lora adapter_path must be a PEFT adapter directory or .safetensors file")
    return str(p)


def _normalize_bucket(raw_b: str) -> str:
    b = raw_b.strip().lower()
    return _BUCKET_ALIASES.get(b, b)


@dataclass
class SkillCartridge:
    skill_id: str
    name: str
    name_zh: str = ""
    version: str = "1.0.0"
    description: str = ""
    description_zh: str = ""
    adapter_format: str = "harness"  # harness | peft_dir | gguf_lora | vllm_lora
    adapter_path: str = ""
    vllm_lora_name: str = ""
    llamacpp_lora_id: Optional[int] = None
    scale: float = 1.0
    enabled: bool = True
    priority: int = 50
    trigger_buckets: List[str] = field(default_factory=lambda: ["*"])
    trigger_keywords: List[str] = field(default_factory=list)
    allowed_efforts: List[str] = field(default_factory=lambda: ["off", "low", "high"])
    system_prompt: str = ""
    builtin: bool = False
    installed_at: float = field(default_factory=time.time)
    invocations: int = 0
    xhigh_bypassed: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def isolates_xhigh(self) -> bool:
        return "xhigh" not in set(self.allowed_efforts)


@dataclass
class SkillRouteDecision:
    matched: bool
    cartridge: Optional[SkillCartridge] = None
    reason: str = "no_match"
    xhigh_isolated: bool = False
    applied_model_override: str = ""
    applied_llamacpp_lora: Optional[List[Dict[str, Any]]] = None
    applied_system_prompt: str = ""
    registry_version: int = 1
    bypassed_skill_ids: List[str] = field(default_factory=list)
    all_llamacpp_lora_ids: List[int] = field(default_factory=list)
    lora_fallback: bool = False

    def header_value(self) -> str:
        if self.matched and self.cartridge is not None:
            return self.cartridge.skill_id
        if self.reason == "xhigh_effort_isolated" and self.xhigh_isolated:
            return "xhigh_isolated"
        return "none"

    def llamacpp_lora_for_node(self) -> Optional[List[Dict[str, Any]]]:
        """Compute exact per-request `lora` array for a llama.cpp node (always zeroing non-selected LoRAs)."""
        if self.matched and self.cartridge is not None and self.cartridge.adapter_format == "gguf_lora" and self.cartridge.llamacpp_lora_id is not None:
            lids = sorted(set(self.all_llamacpp_lora_ids) | {int(self.cartridge.llamacpp_lora_id)})
            return [
                {"id": lid, "scale": float(self.cartridge.scale) if lid == int(self.cartridge.llamacpp_lora_id) else 0.0}
                for lid in lids
            ]
        if self.all_llamacpp_lora_ids:
            return [{"id": lid, "scale": 0.0} for lid in sorted(set(self.all_llamacpp_lora_ids))]
        return None

    def vllm_model_override_for_node(self) -> str:
        """Compute vLLM dynamic LoRA model override when matched cartridge targets vllm_lora."""
        if self.matched and self.cartridge is not None and self.cartridge.adapter_format == "vllm_lora":
            return self.cartridge.vllm_lora_name or ""
        return ""

    def to_meta(self) -> Dict[str, Any]:
        if not self.matched or self.cartridge is None:
            out: Dict[str, Any] = {
                "active": False,
                "skill_id": "",
                "reason": self.reason,
                "xhigh_isolated": self.xhigh_isolated,
            }
            if self.lora_fallback:
                out["lora_fallback"] = True
            return out
        out = {
            "active": True,
            "skill_id": self.cartridge.skill_id,
            "name": self.cartridge.name,
            "adapter_format": self.cartridge.adapter_format,
            "scale": self.cartridge.scale,
            "reason": self.reason,
            "xhigh_isolated": self.cartridge.isolates_xhigh,
            "model_override": self.applied_model_override,
        }
        if self.lora_fallback:
            out["lora_fallback"] = True
        return out


class SkillCartridgeHub:
    """Thread-safe, disk-persisted hot-swappable Skill Cartridge registry & effort-aware router."""

    def __init__(self, data_dir: str) -> None:
        self._data_dir = pathlib.Path(data_dir)
        self._registry_path = self._data_dir / "skills_registry.json"
        self._skills_root = (self._data_dir / "skills").resolve()
        self._lock = threading.RLock()
        self._cartridges: Dict[str, SkillCartridge] = {}
        self._registry_version = 1
        self._total_routed = 0
        self._total_xhigh_protected = 0
        self._load_or_init()

    @property
    def registry_version(self) -> int:
        with self._lock:
            return self._registry_version

    def _load_or_init(self) -> None:
        with self._lock:
            parsed_valid_file = False
            if self._registry_path.is_file():
                try:
                    raw_bytes = _read_bounded_file(self._registry_path, _MAX_REGISTRY_BYTES)
                    data = json.loads(raw_bytes.decode("utf-8"))
                    if isinstance(data, dict):
                        rv = data.get("registry_version")
                        if isinstance(rv, int) and not isinstance(rv, bool) and rv >= 1:
                            self._registry_version = int(rv)
                        tr = data.get("total_routed")
                        if isinstance(tr, int) and not isinstance(tr, bool) and tr >= 0:
                            self._total_routed = int(tr)
                        tx = data.get("total_xhigh_protected")
                        if isinstance(tx, int) and not isinstance(tx, bool) and tx >= 0:
                            self._total_xhigh_protected = int(tx)
                        items = data.get("cartridges")
                        if isinstance(items, list):
                            parsed_valid_file = True
                            for item in items[:_MAX_CARTRIDGES]:
                                if not isinstance(item, dict):
                                    continue
                                try:
                                    c = self._coerce_cartridge(
                                        item,
                                        validate_path_exists=False,
                                        trust_internal_fields=True,
                                    )
                                    self._cartridges[c.skill_id] = c
                                except Exception:
                                    continue
                except Exception:
                    parsed_valid_file = False
            # Seed built-in starter templates ONLY on fresh/unreadable install (never resurrect intentionally deleted ones!)
            if not parsed_valid_file:
                staged: Dict[str, SkillCartridge] = {}
                for tmpl in _BUILTIN_TEMPLATES:
                    c = self._coerce_cartridge(
                        tmpl,
                        validate_path_exists=False,
                        trust_internal_fields=True,
                    )
                    staged[c.skill_id] = c
                self._persist_snapshot_locked(staged, self._registry_version)
                self._cartridges = staged

    def _persist_snapshot_locked(
        self,
        cartridges: Dict[str, SkillCartridge],
        registry_version: int,
    ) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(cartridges.values(), key=lambda c: (-int(c.priority), c.skill_id))
        payload = {
            "schema_version": 1,
            "registry_version": registry_version,
            "total_routed": self._total_routed,
            "total_xhigh_protected": self._total_xhigh_protected,
            "updated_at": time.time(),
            "cartridges": [c.to_dict() for c in ordered],
        }
        raw = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix=".skills_reg_", suffix=".tmp", dir=str(self._data_dir))
        try:
            os.fchmod(fd, 0o600)
        except Exception:
            pass
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, self._registry_path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def _sorted_locked(self) -> List[SkillCartridge]:
        return sorted(
            self._cartridges.values(),
            key=lambda c: (-int(c.priority), c.skill_id),
        )

    @staticmethod
    def _parse_finite_float_strict(raw: Any, field_name: str, lo: float, hi: float) -> float:
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(f"{field_name} must be a finite number in [{lo}, {hi}]")
        try:
            val = float(raw)
        except (OverflowError, ValueError, TypeError) as exc:
            raise ValueError(f"{field_name} must be a finite number in [{lo}, {hi}]") from exc
        if not math.isfinite(val) or not (lo <= val <= hi):
            raise ValueError(f"{field_name} must be a finite number in [{lo}, {hi}]")
        return val

    @staticmethod
    def _parse_nonneg_int(raw: Any, field_name: str, default: int = 0) -> int:
        if raw is None:
            return default
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0 or raw > 10**12:
            raise ValueError(f"{field_name} must be a non-negative integer")
        return int(raw)

    @classmethod
    def _coerce_cartridge(
        cls,
        raw: Dict[str, Any],
        *,
        validate_path_exists: bool = True,
        trust_internal_fields: bool = False,
    ) -> SkillCartridge:
        if not isinstance(raw, dict):
            raise ValueError("Cartridge payload must be a JSON object")
        sid = validate_skill_id(raw.get("skill_id"))

        name_raw = _require_str(raw.get("name"), "name", default=sid)
        if has_control_chars(name_raw):
            raise ValueError("'name' contains forbidden control characters")
        name = name_raw.strip()[:120] or sid

        name_zh_raw = _require_str(raw.get("name_zh"), "name_zh", default=name)
        if has_control_chars(name_zh_raw):
            raise ValueError("'name_zh' contains forbidden control characters")
        name_zh = name_zh_raw.strip()[:120] or name

        ver_raw = _require_str(raw.get("version"), "version", default="1.0.0")
        if has_control_chars(ver_raw):
            raise ValueError("'version' contains forbidden control characters")
        version = ver_raw.strip()[:32] or "1.0.0"

        desc_raw = _require_str(raw.get("description"), "description", default="")
        description = desc_raw.strip()[:512]
        desc_zh_raw = _require_str(raw.get("description_zh"), "description_zh", default=description)
        description_zh = desc_zh_raw.strip()[:512]

        fmt_raw = _require_str(raw.get("adapter_format"), "adapter_format", default="harness")
        if has_control_chars(fmt_raw):
            raise ValueError("'adapter_format' contains forbidden control characters")
        fmt = fmt_raw.strip().lower()
        if fmt not in _VALID_ADAPTER_FORMATS:
            raise ValueError(f"Unsupported adapter_format {fmt!r}; expected one of {sorted(_VALID_ADAPTER_FORMATS)}")

        raw_path = _require_str(raw.get("adapter_path"), "adapter_path", default="").strip()
        if fmt == "harness":
            adapter_path = ""
        elif validate_path_exists and (fmt in ("peft_dir", "gguf_lora") or raw_path):
            adapter_path = validate_adapter_path(fmt, raw_path)
        else:
            adapter_path = _reject_unsafe_path_string(raw_path, "adapter_path") if raw_path else ""

        vllm_raw = _require_str(raw.get("vllm_lora_name"), "vllm_lora_name", default="")
        if has_control_chars(vllm_raw):
            raise ValueError("'vllm_lora_name' contains forbidden control characters")
        vllm_lora_name = vllm_raw.strip()[:128]
        if fmt == "vllm_lora" and not vllm_lora_name:
            vllm_lora_name = sid
        if vllm_lora_name and not _VLLM_NAME_RE.fullmatch(vllm_lora_name):
            raise ValueError("Invalid vllm_lora_name format")

        raw_lid = raw.get("llamacpp_lora_id")
        llamacpp_lora_id: Optional[int] = None
        if raw_lid is not None and raw_lid != "":
            if isinstance(raw_lid, bool) or not isinstance(raw_lid, int) or raw_lid < 0 or raw_lid > 1024:
                raise ValueError("llamacpp_lora_id must be an integer in [0, 1024]")
            llamacpp_lora_id = int(raw_lid)
        elif fmt == "gguf_lora":
            # Sensible default slot 0 so single-LoRA llama.cpp installs activate out-of-the-box
            llamacpp_lora_id = 0

        scale = cls._parse_finite_float_strict(raw.get("scale", 1.0), "scale", 0.0, 2.0)

        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean")

        raw_prio = raw.get("priority", 50)
        if isinstance(raw_prio, bool) or not isinstance(raw_prio, int) or not (0 <= raw_prio <= 1000):
            raise ValueError("priority must be an integer in [0, 1000]")

        raw_buckets = raw.get("trigger_buckets", ["*"])
        if not isinstance(raw_buckets, list) or not raw_buckets or len(raw_buckets) > _MAX_BUCKETS:
            raise ValueError(f"trigger_buckets must be a non-empty list of at most {_MAX_BUCKETS} strings")
        buckets: List[str] = []
        for b in raw_buckets:
            if not isinstance(b, str) or has_control_chars(b):
                raise ValueError("trigger_buckets entries must be clean strings")
            bs = _normalize_bucket(b)
            if bs not in _VALID_BUCKETS:
                raise ValueError(f"Unsupported trigger_bucket {bs!r}")
            if bs not in buckets:
                buckets.append(bs)

        raw_kws = raw.get("trigger_keywords", [])
        if not isinstance(raw_kws, list) or len(raw_kws) > _MAX_KEYWORDS:
            raise ValueError(f"trigger_keywords must be a list of at most {_MAX_KEYWORDS} strings")
        keywords: List[str] = []
        for k in raw_kws:
            if not isinstance(k, str) or has_control_chars(k):
                raise ValueError("trigger_keywords entries must be clean strings")
            ks = k.strip().lower()[:64]
            if ks and ks not in keywords:
                keywords.append(ks)

        raw_effs = raw.get("allowed_efforts", ["off", "low", "high"])
        if not isinstance(raw_effs, list) or not raw_effs or len(raw_effs) > _MAX_EFFORTS_LIST:
            raise ValueError(f"allowed_efforts must be a non-empty list of at most {_MAX_EFFORTS_LIST} items")
        efforts: List[str] = []
        for ef in raw_effs:
            if not isinstance(ef, str) or has_control_chars(ef):
                raise ValueError("allowed_efforts entries must be clean strings")
            efs = ef.strip().lower()
            if efs not in _VALID_EFFORTS:
                raise ValueError(f"Unsupported effort {efs!r}; expected one of {sorted(_VALID_EFFORTS)}")
            if efs not in efforts:
                efforts.append(efs)

        sys_prompt = _require_str(raw.get("system_prompt"), "system_prompt", default="").strip()
        if len(sys_prompt) > _MAX_SYSTEM_PROMPT_CHARS:
            raise ValueError(f"system_prompt exceeds {_MAX_SYSTEM_PROMPT_CHARS} chars")

        if trust_internal_fields:
            raw_builtin = raw.get("builtin", False)
            builtin_val = raw_builtin if isinstance(raw_builtin, bool) else False
            raw_inst = raw.get("installed_at")
            if raw_inst is None:
                installed_at = time.time()
            else:
                installed_at = cls._parse_finite_float_strict(raw_inst, "installed_at", 0.0, 1e12)
            invocations = cls._parse_nonneg_int(raw.get("invocations"), "invocations", 0)
            xhigh_bypassed = cls._parse_nonneg_int(raw.get("xhigh_bypassed"), "xhigh_bypassed", 0)
        else:
            builtin_val = False
            installed_at = time.time()
            invocations = 0
            xhigh_bypassed = 0

        return SkillCartridge(
            skill_id=sid,
            name=name,
            name_zh=name_zh,
            version=version,
            description=description,
            description_zh=description_zh,
            adapter_format=fmt,
            adapter_path=adapter_path,
            vllm_lora_name=vllm_lora_name,
            llamacpp_lora_id=llamacpp_lora_id,
            scale=round(scale, 3),
            enabled=enabled,
            priority=int(raw_prio),
            trigger_buckets=buckets,
            trigger_keywords=keywords,
            allowed_efforts=efforts,
            system_prompt=sys_prompt,
            builtin=builtin_val,
            installed_at=installed_at,
            invocations=invocations,
            xhigh_bypassed=xhigh_bypassed,
        )

    # ------------------------------------------------------------------
    # CRUD & Hot-Plug Operations
    # ------------------------------------------------------------------
    def list_cartridges(self, *, redact_sensitive: bool = False) -> Dict[str, Any]:
        with self._lock:
            items = [c.to_dict() for c in self._sorted_locked()]
            for d in items:
                d["isolates_xhigh"] = "xhigh" not in set(d.get("allowed_efforts") or [])
                if redact_sensitive:
                    if d.get("adapter_path"):
                        d["adapter_path"] = _safe_basename(str(d["adapter_path"]))
                    d["system_prompt"] = ""
                    d["trigger_keywords"] = []
                    d["vllm_lora_name"] = ""
                    d["invocations"] = 0
                    d["xhigh_bypassed"] = 0
            enabled_cnt = sum(1 for c in self._cartridges.values() if c.enabled)
            return {
                "registry_version": self._registry_version,
                "total": len(items),
                "enabled": enabled_cnt,
                "total_routed": 0 if redact_sensitive else self._total_routed,
                "total_xhigh_protected": 0 if redact_sensitive else self._total_xhigh_protected,
                "cartridges": items,
            }

    def get_summary(self) -> Dict[str, Any]:
        with self._lock:
            active_ids = [c.skill_id for c in self._sorted_locked() if c.enabled]
            return {
                "registry_version": self._registry_version,
                "total": len(self._cartridges),
                "enabled": len(active_ids),
                "active_ids": active_ids,
                "total_routed": self._total_routed,
                "total_xhigh_protected": self._total_xhigh_protected,
            }

    def install(
        self,
        payload: Dict[str, Any],
        *,
        replace: bool = True,
        allow_external_manifest: bool = False,
    ) -> SkillCartridge:
        if not isinstance(payload, dict):
            raise ValueError("Cartridge payload must be a JSON object")

        if payload.get("manifest_path"):
            raw_mp = _require_str(payload.get("manifest_path"), "manifest_path")
            clean_mp = _reject_unsafe_path_string(raw_mp, "manifest_path")
            mp_unres = pathlib.Path(clean_mp).expanduser()
            if mp_unres.is_symlink():
                raise ValueError("manifest_path must not be a symlink")
            mp = mp_unres.resolve()
            if not allow_external_manifest:
                # HTTP API manifest reads are strictly confined to <data_dir>/skills/
                try:
                    mp.relative_to(self._skills_root)
                except ValueError as exc:
                    raise ValueError("manifest_path must reside inside the ModelBank skills directory") from exc
            if mp.suffix.lower() != ".json":
                raise ValueError("manifest_path must point to an existing .json manifest")
            raw_b = _read_bounded_file(mp, _MAX_MANIFEST_BYTES, reject_symlink=True)
            try:
                loaded = json.loads(raw_b.decode("utf-8"))
            except Exception as exc:
                raise ValueError("Skill manifest is not valid UTF-8 JSON") from exc
            if not isinstance(loaded, dict):
                raise ValueError("Skill manifest JSON must be an object")
            merged = dict(loaded)
            # Resolve relative adapter_path inside manifest relative to manifest directory (rejecting symlinks first)
            if isinstance(merged.get("adapter_path"), str) and merged["adapter_path"].strip():
                ap_s = merged["adapter_path"].strip()
                if not os.path.isabs(ap_s) and not ap_s.startswith(("~", "\\\\", "//")):
                    rel_cand = mp.parent / ap_s
                    if rel_cand.is_symlink():
                        raise ValueError("adapter_path must not be a symlink")
                    merged["adapter_path"] = str(rel_cand.resolve())
            for k, v in payload.items():
                if k != "manifest_path" and v is not None:
                    merged[k] = v
            payload = merged

        cartridge = self._coerce_cartridge(
            payload,
            validate_path_exists=True,
            trust_internal_fields=False,
        )
        with self._lock:
            if cartridge.skill_id not in self._cartridges and len(self._cartridges) >= _MAX_CARTRIDGES:
                raise ValueError(f"Skill Cartridge Hub limit reached ({_MAX_CARTRIDGES})")
            if cartridge.skill_id in self._cartridges and not replace:
                raise ValueError(f"Skill cartridge {cartridge.skill_id!r} already exists")
            prev = self._cartridges.get(cartridge.skill_id)
            if prev is not None:
                cartridge.builtin = prev.builtin
                cartridge.invocations = prev.invocations
                cartridge.xhigh_bypassed = prev.xhigh_bypassed
                cartridge.installed_at = prev.installed_at
            staged = dict(self._cartridges)
            staged[cartridge.skill_id] = cartridge
            next_ver = self._registry_version + 1
            self._persist_snapshot_locked(staged, next_ver)
            self._cartridges = staged
            self._registry_version = next_ver
            return copy.deepcopy(cartridge)

    def toggle(
        self,
        skill_id: str,
        *,
        enabled: Optional[bool] = None,
        scale: Optional[float] = None,
        allowed_efforts: Optional[List[str]] = None,
        priority: Optional[int] = None,
    ) -> SkillCartridge:
        sid = validate_skill_id(skill_id)
        with self._lock:
            orig = self._cartridges.get(sid)
            if orig is None:
                raise KeyError(f"Skill cartridge not found: {sid}")
            c = copy.deepcopy(orig)
            changed = False
            if enabled is not None:
                if not isinstance(enabled, bool):
                    raise ValueError("enabled must be a boolean")
                if c.enabled != enabled:
                    c.enabled = enabled
                    changed = True
            if scale is not None:
                s_val = round(self._parse_finite_float_strict(scale, "scale", 0.0, 2.0), 3)
                if c.scale != s_val:
                    c.scale = s_val
                    changed = True
            if allowed_efforts is not None:
                if not isinstance(allowed_efforts, list) or not allowed_efforts or len(allowed_efforts) > _MAX_EFFORTS_LIST:
                    raise ValueError(f"allowed_efforts must be a non-empty list of at most {_MAX_EFFORTS_LIST} items")
                cleaned: List[str] = []
                for ef in allowed_efforts:
                    if not isinstance(ef, str) or has_control_chars(ef):
                        raise ValueError("allowed_efforts entries must be clean strings")
                    efs = ef.strip().lower()
                    if efs not in _VALID_EFFORTS:
                        raise ValueError(f"Invalid effort: {efs!r}")
                    if efs not in cleaned:
                        cleaned.append(efs)
                if c.allowed_efforts != cleaned:
                    c.allowed_efforts = cleaned
                    changed = True
            if priority is not None:
                if isinstance(priority, bool) or not isinstance(priority, int) or not (0 <= priority <= 1000):
                    raise ValueError("priority must be in [0, 1000]")
                if c.priority != int(priority):
                    c.priority = int(priority)
                    changed = True
            if not changed:
                return c
            staged = dict(self._cartridges)
            staged[sid] = c
            next_ver = self._registry_version + 1
            self._persist_snapshot_locked(staged, next_ver)
            self._cartridges = staged
            self._registry_version = next_ver
            return copy.deepcopy(c)

    def remove(self, skill_id: str) -> bool:
        sid = validate_skill_id(skill_id)
        with self._lock:
            if sid not in self._cartridges:
                return False
            staged = dict(self._cartridges)
            del staged[sid]
            next_ver = self._registry_version + 1
            self._persist_snapshot_locked(staged, next_ver)
            self._cartridges = staged
            self._registry_version = next_ver
            return True

    def record_decision(self, decision: SkillRouteDecision) -> None:
        """Record live invocation & per-cartridge xhigh-protection telemetry after upstream execution."""
        with self._lock:
            if decision.matched and decision.cartridge is not None:
                c = self._cartridges.get(decision.cartridge.skill_id)
                if c is not None:
                    c.invocations += 1
                self._total_routed += 1
            if decision.bypassed_skill_ids:
                for b_sid in decision.bypassed_skill_ids:
                    bc = self._cartridges.get(b_sid)
                    if bc is not None:
                        bc.xhigh_bypassed += 1
                self._total_xhigh_protected += 1

    # ------------------------------------------------------------------
    # Effort-Isolated Per-Request Routing
    # ------------------------------------------------------------------
    def route(
        self,
        *,
        prompt: str,
        effort: str,
        context_bucket: str,
        task_profile: str = "",
        backend_type: str = "custom",
        requested_skills: Any = "auto",
        record_stats: bool = True,
    ) -> SkillRouteDecision:
        """Select the highest-priority matching enabled Skill Cartridge respecting Effort-Tier Isolation.

        - `requested_skills == "off"` / `False` / `[]`: strictly bypasses all cartridges AND zeroes
          pre-loaded llama.cpp LoRAs so default adapters never leak.
        - `requested_skills == ["id1", ...]` or `"id1"`: selects explicitly named ENABLED cartridge
          while still strictly enforcing `allowed_efforts` (`xhigh` isolation).
        - `requested_skills == "auto"` (default): matches enabled cartridges by domain bucket/profile
          and keywords (`"*"` acts as wildcard ONLY when no keywords are specified; when keywords are
          set, `"*"` requires a keyword match rather than firing on every unrelated prompt!).
        """
        # Snapshot candidates & version under lock, then run keyword scans lock-free!
        with self._lock:
            candidates = [copy.deepcopy(c) for c in self._sorted_locked()]
            reg_ver = self._registry_version
            all_gguf_lids = sorted({
                int(c.llamacpp_lora_id)
                for c in candidates
                if c.llamacpp_lora_id is not None
            })

        bt = str(backend_type or "custom").strip().lower()
        zero_loras = (
            [{"id": lid, "scale": 0.0} for lid in all_gguf_lids]
            if (all_gguf_lids and bt in ("llama.cpp", "llamacpp"))
            else None
        )

        if (
            requested_skills is False
            or requested_skills == []
            or (isinstance(requested_skills, str) and requested_skills.strip().lower() == "off")
        ):
            return SkillRouteDecision(
                matched=False,
                reason="caller_disabled",
                applied_llamacpp_lora=zero_loras,
                registry_version=reg_ver,
                all_llamacpp_lora_ids=all_gguf_lids,
            )

        eff = normalize_effort_alias(effort, default="low")
        bucket = _normalize_bucket(str(context_bucket or "general"))
        profile = _normalize_bucket(str(task_profile or ""))
        prompt_l = str(prompt or "")[:16_384].lower()

        explicit_ids: Optional[List[str]] = None
        if isinstance(requested_skills, list):
            explicit_ids = [str(x).strip().lower() for x in requested_skills if isinstance(x, str) and str(x).strip()]
        elif isinstance(requested_skills, str) and requested_skills.strip().lower() not in ("", "auto"):
            explicit_ids = [requested_skills.strip().lower()]

        bypassed_ids: List[str] = []

        for c in candidates:
            # Never allow unauthenticated chat callers to activate admin-disabled cartridges!
            if not c.enabled:
                continue

            if explicit_ids is not None:
                if c.skill_id not in explicit_ids:
                    continue
            else:
                explicit_buckets = [b for b in c.trigger_buckets if b != "*"]
                exp_bucket_ok = bool(explicit_buckets) and (
                    bucket in explicit_buckets or (bool(profile) and profile in explicit_buckets)
                )
                kw_ok = bool(c.trigger_keywords) and any(kw in prompt_l for kw in c.trigger_keywords)
                if c.trigger_keywords:
                    # Wildcard "*" + keywords => keywords gate activation (prevents firing on unrelated prompts!)
                    matched_trigger = exp_bucket_ok or kw_ok
                else:
                    matched_trigger = ("*" in c.trigger_buckets) or exp_bucket_ok
                if not matched_trigger:
                    continue

            # CRITICAL SCIENTIFIC GUARD: Effort-Tier Isolation!
            if eff not in c.allowed_efforts:
                if eff == "xhigh":
                    bypassed_ids.append(c.skill_id)
                continue

            model_override = ""
            llamacpp_lora: Optional[List[Dict[str, Any]]] = None
            if c.adapter_format == "vllm_lora" and c.vllm_lora_name and bt in ("vllm", "custom"):
                model_override = c.vllm_lora_name
            elif c.adapter_format == "gguf_lora" and c.llamacpp_lora_id is not None and bt in ("llama.cpp", "llamacpp"):
                lids_set = sorted(set(all_gguf_lids) | {int(c.llamacpp_lora_id)})
                llamacpp_lora = [
                    {"id": lid, "scale": float(c.scale) if lid == int(c.llamacpp_lora_id) else 0.0}
                    for lid in lids_set
                ]
            elif zero_loras is not None:
                llamacpp_lora = zero_loras

            decision = SkillRouteDecision(
                matched=True,
                cartridge=c,
                reason="explicit" if explicit_ids is not None else f"auto:{profile or bucket}",
                xhigh_isolated=c.isolates_xhigh,
                applied_model_override=model_override,
                applied_llamacpp_lora=llamacpp_lora,
                applied_system_prompt=c.system_prompt,
                registry_version=reg_ver,
                bypassed_skill_ids=bypassed_ids,
                all_llamacpp_lora_ids=all_gguf_lids,
            )
            if record_stats:
                self.record_decision(decision)
            return decision

        decision = SkillRouteDecision(
            matched=False,
            reason="xhigh_effort_isolated" if bypassed_ids else "no_match",
            xhigh_isolated=bool(bypassed_ids),
            applied_llamacpp_lora=zero_loras,
            registry_version=reg_ver,
            bypassed_skill_ids=bypassed_ids,
            all_llamacpp_lora_ids=all_gguf_lids,
        )
        if record_stats:
            self.record_decision(decision)
        return decision


def inject_skill_system_prompt(messages: List[Dict[str, Any]], skill_prompt: str) -> List[Dict[str, Any]]:
    """Prepend/append a matched Skill Cartridge instruction safely without mutating caller messages."""
    if not skill_prompt.strip():
        return copy.deepcopy(messages)
    updated = copy.deepcopy(messages)
    if updated and str(updated[0].get("role") or "") == "system":
        orig = updated[0].get("content")
        if isinstance(orig, list):
            orig.append({"type": "text", "text": skill_prompt})
            updated[0]["content"] = orig
        elif orig is None or isinstance(orig, str):
            updated[0]["content"] = f"{orig or ''}\n\n{skill_prompt}".strip()
        else:
            updated[0]["content"] = f"{orig}\n\n{skill_prompt}".strip()
    else:
        updated.insert(0, {"role": "system", "content": skill_prompt})
    return updated
