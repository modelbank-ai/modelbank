"""Zero-dependency Universal Hardware Profiler & Low-VRAM MoE Auto-Tuner for ModelBank Engine.

Supports out-of-the-box hardware auto-detection and optimal `Qwen4-35B-A3B-ModelBank` (35B-total / 3B-active MoE)
deployment planning across:
  - Consumer Low-VRAM GPUs: 4 GB & 8 GB & 12 GB VRAM (NVIDIA CUDA / AMD ROCm & Vulkan) via MoE Expert-Offload
    (`-ot "\\.ffn_.*_exps\\.=CPU"` / layer-partial offload + Q8_0 KV cache + Flash Attention)
  - High-Memory Unified APUs: AMD Ryzen AI Max+ 395 / 495 (Strix Halo / Radeon 8060S / 8050S / gfx1151 / gfx1152)
    with 64 GB / 96 GB / 128 GB Unified LPDDR5X via Vulkan / ROCm zero-copy unified heap
  - Apple Silicon: M1 / M2 / M3 / M4 / M5 (Base / Pro / Max / Ultra, 16 GB - 512 GB Unified Memory) via Metal
  - Google Cloud TPU: v5e / v6e Trillium / v5p single-chip & multi-chip Pod slices via vLLM-TPU / JAX / torch_tpu
  - Discrete High-VRAM NVIDIA & AMD GPUs (16 GB - 96 GB+ CUDA / ROCm / Vulkan)
  - Pure CPU fallback (AVX-512 / AVX2 / ARM64 SIMD physical-core thread tuning)

100% pure Python stdlib (Python >= 3.9), safe timeouts, zero shell injection, deterministic unit-test hooks.
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


# Canonical Hugging Face repositories for Qwen4-35B-A3B-ModelBank
HF_REPO_BF16 = "ModelBank/Qwen4-35B-A3B-ModelBank"
HF_REPO_FP8 = "ModelBank/Qwen4-35B-A3B-ModelBank-FP8"
HF_REPO_GGUF = "ModelBank/Qwen4-35B-A3B-ModelBank-GGUF"
HF_REPO_STRATA = "ModelBank/Qwen4-35B-A3B-ModelBank-Strata"

# Recognized AMD Ryzen AI Max+ / Strix Halo unified-memory markers
_AMD_UNIFIED_APU_RE = re.compile(
    r"(ryzen\s+ai\s+max\+?\s*(?:38[05]|39[05]|49[05])?|strix\s+halo|radeon\s+80[56]0s|gfx115[123])",
    re.IGNORECASE,
)


@dataclass
class GPUDevice:
    name: str
    vendor: str  # "nvidia" | "amd" | "apple" | "tpu" | "intel" | "unknown"
    vram_gb: float
    backend_api: str  # "cuda" | "rocm" | "vulkan" | "metal" | "tpu" | "cpu"
    is_unified_memory: bool = False
    is_strix_halo: bool = False
    compute_cap: str = ""
    gpu_cores: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HardwareProfile:
    os_name: str  # "Darwin" | "Linux" | "Windows"
    arch: str  # "arm64" | "x86_64" | ...
    cpu_brand: str
    physical_cores: int
    logical_cores: int
    total_ram_gb: float
    available_ram_gb: float
    gpus: List[GPUDevice] = field(default_factory=list)
    primary_vendor: str = "cpu"  # "nvidia" | "amd" | "apple" | "tpu" | "intel" | "cpu"
    primary_accelerator: str = "cpu"  # "cuda" | "rocm" | "vulkan" | "metal" | "tpu" | "cpu"
    effective_vram_gb: float = 0.0
    is_unified_memory: bool = False
    is_amd_ai_max: bool = False
    is_apple_silicon: bool = False
    is_tpu: bool = False
    tpu_chips: int = 0
    installed_runtimes: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["gpus"] = [g.to_dict() for g in self.gpus]
        return d


@dataclass
class TierOption:
    tier_id: str
    label: str
    label_zh: str
    engine: str  # "llama.cpp" | "strata" | "vllm"
    accelerator: str  # "cuda" | "rocm" | "vulkan" | "metal" | "cpu"
    repo_id: str
    artifact: str
    disk_gb: float
    min_vram_gb: float
    min_ram_gb: float
    fit: str  # "optimal" | "good" | "tight" | "incompatible"
    fit_reason: str
    fit_reason_zh: str
    estimated_tok_s: str
    context_length: int
    moe_offload_mode: str  # "full_gpu" | "hybrid_moe" | "all_experts_cpu" | "strata_stream" | "cpu_only"
    moe_offload_regex: str
    command_argv: List[str]
    env_vars: Dict[str, str] = field(default_factory=dict)
    recommended: bool = False

    def to_dict(self, os_name: str = "") -> Dict[str, Any]:
        d = asdict(self)
        d["command_str"] = format_shell_command(self.command_argv, self.env_vars, os_name=os_name)
        return d


@dataclass
class HardwarePlan:
    profile: HardwareProfile
    hardware_class: str  # "vram_4gb" | "vram_8gb" | "vram_12gb" | "vram_16_24gb" | "unified_high_mem" | "server_gpu" | "tpu_single" | "tpu_pod" | "cpu_only"
    headline: str
    headline_zh: str
    recommended_tier: TierOption
    all_tiers: List[TierOption]
    tuning_tips: List[str]
    tuning_tips_zh: List[str]

    def to_dict(self) -> Dict[str, Any]:
        os_name = self.profile.os_name
        return {
            "profile": self.profile.to_dict(),
            "hardware_class": self.hardware_class,
            "headline": self.headline,
            "headline_zh": self.headline_zh,
            "recommended": self.recommended_tier.to_dict(os_name=os_name),
            "tiers": [t.to_dict(os_name=os_name) for t in self.all_tiers],
            "tuning_tips": list(self.tuning_tips),
            "tuning_tips_zh": list(self.tuning_tips_zh),
        }


_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _ps_quote(val: str) -> str:
    """Single-quote a string safely for Windows PowerShell."""
    clean = str(val).replace("\x00", "").replace("\r", " ").replace("\n", " ")
    if not clean or any(ch in clean for ch in " \t\"'\\|&;<>()$*`!{}[]#,"):
        return "'" + clean.replace("'", "''") + "'"
    return clean


def format_shell_command(
    argv: List[str],
    env_vars: Optional[Dict[str, str]] = None,
    *,
    os_name: str = "",
) -> str:
    """Format an argv list + optional env vars as a copy-paste-safe display string for POSIX or PowerShell."""
    is_win = (os_name or platform.system()) == "Windows"
    env_parts: List[str] = []
    for k, v in (env_vars or {}).items():
        ks = str(k)
        if not _ENV_KEY_RE.fullmatch(ks):
            continue
        vs = str(v).replace("\x00", "").replace("\r", "").replace("\n", "")
        if is_win:
            env_parts.append(f"$env:{ks}='{vs.replace(chr(39), chr(39) * 2)}';")
        else:
            env_parts.append(f"{ks}={shlex.quote(vs)}")
    arg_parts: List[str] = []
    for arg in argv:
        a = str(arg).replace("\x00", "").replace("\r", " ").replace("\n", " ")
        if is_win:
            arg_parts.append(_ps_quote(a))
        else:
            arg_parts.append(shlex.quote(a))
    return " ".join(env_parts + arg_parts)


def _run_probe(cmd: List[str], timeout_s: float = 3.0) -> str:
    """Run a read-only system probe command safely without shell=True."""
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        return (r.stdout or "").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _probe_host_ram_gb(os_name: str) -> Tuple[float, float]:
    """Return (total_ram_gb, available_ram_gb) using pure stdlib across Linux/macOS/Windows."""
    if os_name == "Linux":
        try:
            mem_tot = mem_avail = 0
            for ln in Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore").splitlines():
                if ln.startswith("MemTotal:"):
                    mem_tot = int(ln.split()[1]) * 1024
                elif ln.startswith("MemAvailable:"):
                    mem_avail = int(ln.split()[1]) * 1024
            if mem_tot > 0:
                return round(mem_tot / (1024 ** 3), 2), round((mem_avail or mem_tot // 2) / (1024 ** 3), 2)
        except OSError:
            pass
    elif os_name == "Darwin":
        tot_s = _run_probe(["sysctl", "-n", "hw.memsize"], timeout_s=2.0)
        tot_b = int(tot_s) if tot_s.isdigit() else 0
        avail_b = 0
        vm = _run_probe(["vm_stat"], timeout_s=2.0)
        if vm:
            ps_m = re.search(r"page size of (\d+) bytes", vm)
            page_sz = int(ps_m.group(1)) if ps_m else 16384
            pages = 0
            for key in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
                m = re.search(rf"{re.escape(key)}:\s+(\d+)", vm)
                if m:
                    pages += int(m.group(1))
            avail_b = pages * page_sz
        if tot_b > 0:
            return round(tot_b / (1024 ** 3), 2), round((avail_b or int(tot_b * 0.6)) / (1024 ** 3), 2)
    elif os_name == "Windows":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                return (
                    round(stat.ullTotalPhys / (1024 ** 3), 2),
                    round(stat.ullAvailPhys / (1024 ** 3), 2),
                )
        except Exception:
            pass
    return 16.0, 8.0


def _probe_cpu_info(os_name: str) -> Tuple[str, int, int]:
    """Return (cpu_brand, physical_cores, logical_cores)."""
    logical = max(1, os.cpu_count() or 4)
    physical = max(1, logical // 2) if logical >= 4 else logical
    brand = platform.processor() or platform.machine() or "Unknown CPU"

    if os_name == "Darwin":
        b = _run_probe(["sysctl", "-n", "machdep.cpu.brand_string"], timeout_s=2.0)
        if b:
            brand = b
        p = _run_probe(["sysctl", "-n", "hw.physicalcpu"], timeout_s=2.0)
        if p.isdigit() and int(p) > 0:
            physical = int(p)
        # Prefer performance cores on Apple Silicon to avoid E-core stragglers in matrix ops
        perf = _run_probe(["sysctl", "-n", "hw.perflevel0.physicalcpu"], timeout_s=2.0)
        if perf.isdigit() and int(perf) >= 4:
            physical = int(perf)
    elif os_name == "Linux":
        try:
            txt = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"model name\s*:\s*(.+)", txt)
            if m:
                brand = m.group(1).strip()
            # Count unique (physical id, core id) pairs
            pairs = set()
            phys_id = core_id = None
            for ln in txt.splitlines():
                if ln.startswith("physical id"):
                    phys_id = ln.split(":", 1)[1].strip()
                elif ln.startswith("core id"):
                    core_id = ln.split(":", 1)[1].strip()
                elif not ln.strip():
                    if phys_id is not None and core_id is not None:
                        pairs.add((phys_id, core_id))
                    phys_id = core_id = None
            if phys_id is not None and core_id is not None:
                pairs.add((phys_id, core_id))
            if pairs:
                physical = len(pairs)
        except OSError:
            pass
    elif os_name == "Windows":
        out = _run_probe(
            ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Processor | Select-Object -First 1 Name,NumberOfCores | ConvertTo-Json -Compress"],
            timeout_s=4.0,
        )
        if out:
            try:
                parsed = json.loads(out)
                if isinstance(parsed, list) and parsed:
                    parsed = parsed[0]
                if isinstance(parsed, dict):
                    nm = str(parsed.get("Name") or "").strip()
                    cores = parsed.get("NumberOfCores")
                    if nm:
                        brand = nm
                    if isinstance(cores, (int, float)) and int(cores) > 0:
                        physical = int(cores)
            except (ValueError, TypeError):
                pass

    return brand, max(1, physical), logical


def _probe_nvidia_gpus() -> List[GPUDevice]:
    if not shutil.which("nvidia-smi"):
        return []
    out = _run_probe(
        ["nvidia-smi", "--query-gpu=name,memory.total,compute_cap", "--format=csv,noheader,nounits"],
        timeout_s=3.5,
    )
    gpus: List[GPUDevice] = []
    for ln in out.splitlines():
        parts = [p.strip() for p in ln.split(",")]
        if len(parts) < 2:
            continue
        name = parts[0]
        try:
            vram_gb = round(float(parts[1]) / 1024.0, 2)
        except ValueError:
            vram_gb = 0.0
        cc = parts[2] if len(parts) >= 3 else ""
        if vram_gb > 0:
            gpus.append(GPUDevice(name=name, vendor="nvidia", vram_gb=vram_gb, backend_api="cuda", compute_cap=cc))
    return gpus


def _parse_windows_amd_gpu_json(cim_json: str, reg_json: str, cpu_brand: str, total_ram_gb: float) -> List[GPUDevice]:
    """Parse Windows CIM + 64-bit registry qwMemorySize JSON cleanly without the 4 GB uint32 AdapterRAM cap."""
    gpus: List[GPUDevice] = []
    cpu_is_ai_max = bool(_AMD_UNIFIED_APU_RE.search(cpu_brand))

    # Build 64-bit VRAM lookup by normalized adapter name from display class registry
    reg_vram_by_name: Dict[str, int] = {}
    if reg_json:
        try:
            reg_raw = json.loads(reg_json)
            reg_items = reg_raw if isinstance(reg_raw, list) else ([reg_raw] if isinstance(reg_raw, dict) else [])
            for item in reg_items:
                if not isinstance(item, dict):
                    continue
                desc = str(item.get("DriverDesc") or "").strip().lower()
                qw = item.get("HardwareInformation.qwMemorySize")
                if desc and isinstance(qw, (int, float)) and int(qw) > 0:
                    reg_vram_by_name[desc] = max(reg_vram_by_name.get(desc, 0), int(qw))
        except (ValueError, TypeError):
            pass

    if not cim_json:
        return gpus
    try:
        raw = json.loads(cim_json)
    except (ValueError, TypeError):
        return gpus
    items = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
    for item in items:
        if not isinstance(item, dict):
            continue
        nm = str(item.get("Name") or "").strip()
        if not nm or not re.search(r"(amd|radeon|ryzen)", nm, re.I):
            continue
        raw_adapter = item.get("AdapterRAM")
        adapter_b = int(raw_adapter) if isinstance(raw_adapter, (int, float)) and raw_adapter > 0 else 0
        reg_b = reg_vram_by_name.get(nm.lower(), 0)
        vram_b = max(adapter_b, reg_b)
        vram_gb = round(vram_b / (1024 ** 3), 2)
        is_halo = cpu_is_ai_max or bool(_AMD_UNIFIED_APU_RE.search(nm))
        if is_halo and total_ram_gb >= 32.0:
            eff_gb = max(vram_gb, round(total_ram_gb * 0.78, 1))
            gpus.append(
                GPUDevice(
                    name=f"{nm} · {cpu_brand}",
                    vendor="amd",
                    vram_gb=round(eff_gb, 1),
                    backend_api="vulkan",
                    is_unified_memory=True,
                    is_strix_halo=True,
                )
            )
        elif vram_gb >= 2.0:
            gpus.append(GPUDevice(name=nm, vendor="amd", vram_gb=vram_gb, backend_api="vulkan"))
    return gpus


def _probe_linux_amd_sysfs(drm_root: Path, cpu_brand: str, total_ram_gb: float, has_rocm: bool) -> List[GPUDevice]:
    """Enumerate AMD GPUs from Linux /sys/class/drm strictly on card<N> devices (excluding connector symlinks)."""
    gpus: List[GPUDevice] = []
    if not drm_root.exists():
        return gpus
    cpu_is_ai_max = bool(_AMD_UNIFIED_APU_RE.search(cpu_brand))
    seen_devs = set()
    entries = sorted(drm_root.iterdir(), key=lambda p: p.name)
    for entry in entries:
        # Strict card<N> match — excludes connector entries like card0-DP-1, card0-HDMI-A-1
        if not re.fullmatch(r"card\d+", entry.name):
            continue
        dev_dir = entry / "device"
        if not dev_dir.exists():
            continue
        try:
            dev_real = dev_dir.resolve()
        except OSError:
            dev_real = dev_dir
        if dev_real in seen_devs:
            continue
        seen_devs.add(dev_real)
        try:
            vendor = (dev_dir / "vendor").read_text(encoding="utf-8").strip().lower()
        except OSError:
            continue
        if vendor != "0x1002":  # AMD PCI vendor ID
            continue
        vram_b = 0
        try:
            vram_b = int((dev_dir / "mem_info_vram_total").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            pass
        gtt_b = 0
        try:
            gtt_b = int((dev_dir / "mem_info_gtt_total").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            pass
        vram_gb = round(vram_b / (1024 ** 3), 2)
        gtt_gb = round(gtt_b / (1024 ** 3), 2)
        nm = "AMD Radeon GPU"
        if shutil.which("lspci"):
            pci_slot = dev_real.name
            lp = _run_probe(["lspci", "-s", pci_slot], timeout_s=2.0) if re.fullmatch(r"[0-9a-fA-F:.]+", pci_slot) else _run_probe(["lspci"], timeout_s=2.0)
            m_gpu = re.search(r"(?:VGA|Display|3D).*AMD/ATI[^\n]*\[([^\]]+)\]", lp, re.I)
            if m_gpu:
                nm = f"AMD {m_gpu.group(1).strip()}"
        is_halo = cpu_is_ai_max or bool(_AMD_UNIFIED_APU_RE.search(nm))
        if is_halo and total_ram_gb >= 32.0:
            # Respect actual Linux kernel GTT allocation when exposed (>0), otherwise estimate ~78% unified heap
            if gtt_gb >= 16.0:
                eff_gb = max(vram_gb, gtt_gb)
            else:
                eff_gb = max(vram_gb, round(total_ram_gb * 0.78, 1))
            gpus.append(
                GPUDevice(
                    name=f"{nm} · {cpu_brand}",
                    vendor="amd",
                    vram_gb=round(eff_gb, 1),
                    backend_api="rocm" if has_rocm else "vulkan",
                    is_unified_memory=True,
                    is_strix_halo=True,
                )
            )
        elif vram_gb >= 2.0:
            gpus.append(
                GPUDevice(
                    name=nm,
                    vendor="amd",
                    vram_gb=vram_gb,
                    backend_api="rocm" if has_rocm else "vulkan",
                )
            )
    return gpus


def _probe_amd_gpus(os_name: str, cpu_brand: str, total_ram_gb: float) -> List[GPUDevice]:
    gpus: List[GPUDevice] = []
    has_rocm = bool(shutil.which("rocm-smi") or shutil.which("amd-smi") or Path("/opt/rocm").exists())
    cpu_is_ai_max = bool(_AMD_UNIFIED_APU_RE.search(cpu_brand))

    # 1. Try rocm-smi on Linux/Windows (case-insensitive parser)
    if shutil.which("rocm-smi"):
        out = _run_probe(["rocm-smi", "--showproductname", "--showmeminfo", "vram"], timeout_s=3.5)
        if out:
            names = (
                re.findall(r"card\s+series:\s*(.+)", out, re.I)
                or re.findall(r"card\s+model:\s*(.+)", out, re.I)
            )
            vrams = re.findall(r"vram\s+total\s+memory\s*\(b\):\s*(\d+)", out, re.I)
            for idx, v_s in enumerate(vrams):
                nm = names[idx].strip() if idx < len(names) else "AMD Radeon GPU"
                vram_gb = round(int(v_s) / (1024 ** 3), 2)
                is_halo = cpu_is_ai_max or bool(_AMD_UNIFIED_APU_RE.search(nm))
                eff_gb = round(total_ram_gb * 0.78, 1) if (is_halo and total_ram_gb >= 32.0) else vram_gb
                gpus.append(
                    GPUDevice(
                        name=nm if not is_halo else f"{nm} ({cpu_brand})",
                        vendor="amd",
                        vram_gb=max(vram_gb, eff_gb),
                        backend_api="rocm" if has_rocm else "vulkan",
                        is_unified_memory=is_halo,
                        is_strix_halo=is_halo,
                    )
                )

    # 2. Linux sysfs / lspci fallback (covers Vulkan-only AMD desktops & Strix Halo mini-PCs without ROCm!)
    if not gpus and os_name == "Linux":
        gpus.extend(_probe_linux_amd_sysfs(Path("/sys/class/drm"), cpu_brand, total_ram_gb, has_rocm))

    # 3. Windows CIM + 64-bit Registry fallback (overcomes Win32_VideoController uint32 4 GB AdapterRAM cap!)
    if not gpus and os_name == "Windows":
        cim_out = _run_probe(
            ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress"],
            timeout_s=4.0,
        )
        reg_out = _run_probe(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Class\\{4d36e968-e325-11ce-bfc1-08002be10318}\\0*' -ErrorAction SilentlyContinue | Select-Object DriverDesc,'HardwareInformation.qwMemorySize' | ConvertTo-Json -Compress",
            ],
            timeout_s=4.0,
        )
        gpus.extend(_parse_windows_amd_gpu_json(cim_out, reg_out, cpu_brand, total_ram_gb))

    # 4. Direct Ryzen AI Max+ CPU brand fallback when BIOS hides GPU sysfs
    if not gpus and cpu_is_ai_max and total_ram_gb >= 32.0:
        gpus.append(
            GPUDevice(
                name=f"AMD Radeon 8060S Unified ({cpu_brand})",
                vendor="amd",
                vram_gb=round(total_ram_gb * 0.78, 1),
                backend_api="vulkan",
                is_unified_memory=True,
                is_strix_halo=True,
            )
        )

    return gpus


def _probe_apple_silicon(os_name: str, arch: str, cpu_brand: str, total_ram_gb: float) -> List[GPUDevice]:
    if os_name != "Darwin" or ("arm" not in arch.lower() and "apple" not in cpu_brand.lower()):
        return []
    gpu_cores = 0
    sp = _run_probe(["system_profiler", "SPDisplaysDataType"], timeout_s=4.0)
    m_cores = re.search(r"Total Number of Cores:\s*(\d+)", sp)
    if m_cores:
        gpu_cores = int(m_cores.group(1))
    # Respect custom macOS `sysctl iogpu.wired_limit_mb` when explicitly tuned (>0)
    usable_gb = 0.0
    wired_s = _run_probe(["sysctl", "-n", "iogpu.wired_limit_mb"], timeout_s=2.0)
    if wired_s.isdigit() and int(wired_s) > 0:
        usable_gb = round(min(total_ram_gb * 0.92, int(wired_s) / 1024.0), 1)
    if usable_gb <= 0.0:
        # macOS default Metal wired limit is ~68% on 16 GB and ~75% on >=32 GB unified memory
        usable_ratio = 0.75 if total_ram_gb >= 32.0 else 0.68
        usable_gb = round(total_ram_gb * usable_ratio, 1)
    return [
        GPUDevice(
            name=f"{cpu_brand} Metal GPU" + (f" ({gpu_cores}-core)" if gpu_cores else ""),
            vendor="apple",
            vram_gb=usable_gb,
            backend_api="metal",
            is_unified_memory=True,
            gpu_cores=gpu_cores,
        )
    ]


_TPU_HBM_GIB_BY_GEN = {
    "v6e": 31.25,
    "v5e": 16.0,
    "v5litepod": 16.0,
    "v5p": 95.0,
    "v4": 32.0,
}

_TPU_MARKETING_BY_GEN = {
    "v6e": "Trillium",
    "v5e": "v5e Lite",
    "v5litepod": "v5e Lite",
    "v5p": "v5p Pod",
    "v4": "v4",
}


def _has_google_tpu_pci_device() -> bool:
    """Confirm physical Google Cloud TPU PCI vendor (0x1ae0) via sysfs PCI or accel device vendor."""
    for root in (Path("/sys/bus/pci/devices"), Path("/sys/class/accel")):
        if not root.exists():
            continue
        try:
            for dev in root.iterdir():
                vf = (dev / "device" / "vendor") if root.name == "accel" else (dev / "vendor")
                try:
                    if vf.read_text(encoding="utf-8", errors="ignore").strip().lower() == "0x1ae0":
                        return True
                except OSError:
                    continue
        except OSError:
            continue
    return False


def _parse_tpu_info_output(tpu_info_out: str) -> List[GPUDevice]:
    """Parse `tpu-info` stdout into one GPUDevice per physical TPU chip."""
    if not tpu_info_out:
        return []
    m_gen = re.search(r"Accelerator\s+type:\s*(v\d+[a-z]*)", tpu_info_out, re.I)
    gen = (m_gen.group(1).lower() if m_gen else "unknown")
    hbm_matches = re.findall(
        r"\|\s*\d+\s*\|\s*[\d.]+\s*GiB\s*/\s*([\d.]+)\s*GiB\s*\|",
        tpu_info_out,
    )
    chip_rows = re.findall(r"\|\s*/dev/(?:vfio|accel)\d+\s*\|", tpu_info_out)
    chip_count = max(len(hbm_matches), len(chip_rows))
    if chip_count <= 0:
        return []
    default_hbm = _TPU_HBM_GIB_BY_GEN.get(gen, 16.0)
    label_suffix = _TPU_MARKETING_BY_GEN.get(gen, "")
    gen_display = gen if gen != "unknown" else "TPU"
    title = f"Google Cloud TPU {gen_display}" + (f" {label_suffix}" if label_suffix else "")
    devices: List[GPUDevice] = []
    for idx in range(chip_count):
        hbm_gb = default_hbm
        if idx < len(hbm_matches):
            try:
                parsed_gb = float(hbm_matches[idx])
                if parsed_gb > 0:
                    hbm_gb = round(parsed_gb, 2)
            except ValueError:
                pass
        devices.append(
            GPUDevice(
                name=f"{title} (chip {idx})" if chip_count > 1 else f"{title} ({gen_display}-1)",
                vendor="tpu",
                vram_gb=hbm_gb,
                backend_api="tpu",
                compute_cap=gen,
            )
        )
    return devices


def _probe_google_tpus(os_name: str) -> List[GPUDevice]:
    """Detect Google Cloud TPU v5e / v6e Trillium / v5p chips on Linux via tpu-info or confirmed PCI + env."""
    if os_name != "Linux":
        return []
    if shutil.which("tpu-info"):
        out = _run_probe(["tpu-info"], timeout_s=4.0)
        parsed = _parse_tpu_info_output(out)
        if parsed:
            return parsed

    accel_env = (
        os.environ.get("TPU_ACCELERATOR_TYPE")
        or os.environ.get("CLOUD_TPU_ACCELERATOR_TYPE")
        or ""
    ).strip().lower()
    if not accel_env or not _has_google_tpu_pci_device():
        return []
    m = re.fullmatch(r"(v\d+[a-z]*)(?:-(\d+))?", accel_env)
    if not m:
        return []
    gen = m.group(1)
    if gen not in _TPU_HBM_GIB_BY_GEN:
        return []
    raw_count = max(1, int(m.group(2) or "1"))
    # v5p & v4 slice names count TensorCores (2 per physical chip, max 4 local chips/host);
    # v6e & v5e count chips directly (max 8 local chips/host).
    if gen in ("v5p", "v4"):
        chips = min(4, max(1, raw_count // 2))
    else:
        chips = min(8, raw_count)
    hbm_gb = _TPU_HBM_GIB_BY_GEN.get(gen, 16.0)
    label_suffix = _TPU_MARKETING_BY_GEN.get(gen, "")
    title = f"Google Cloud TPU {gen}" + (f" {label_suffix}" if label_suffix else "")
    return [
        GPUDevice(
            name=f"{title} (chip {idx})" if chips > 1 else f"{title} ({accel_env})",
            vendor="tpu",
            vram_gb=hbm_gb,
            backend_api="tpu",
            compute_cap=gen,
        )
        for idx in range(chips)
    ]


def _safe_absolute_path_env() -> str:
    """Filter PATH to absolute, non-CWD directories to prevent untrusted CWD binary hijacking (CWE-426)."""
    raw = os.environ.get("PATH", "")
    safe_dirs: List[str] = []
    for entry in raw.split(os.pathsep):
        e = entry.strip()
        if not e or e == "." or not os.path.isabs(e):
            continue
        safe_dirs.append(e)
    return os.pathsep.join(safe_dirs)


def _is_trusted_executable(cand: Path) -> bool:
    """Verify executable exists, is executable, and is not group/world-writable."""
    try:
        st = cand.stat()
        if not stat.S_ISREG(st.st_mode) or not os.access(str(cand), os.X_OK):
            return False
        if os.name != "nt" and (st.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
            return False
        return True
    except OSError:
        return False


def detect_installed_runtimes() -> Dict[str, str]:
    """Locate locally installed inference engine binaries on sanitized absolute PATH or trusted locations."""
    found: Dict[str, str] = {}
    safe_path = _safe_absolute_path_env()
    py_bin = str(Path(sys.executable).resolve().parent / "vllm")
    candidates = {
        "llama-server": ["llama-server", str(Path.home() / ".local/bin/llama-server"), "/opt/homebrew/bin/llama-server", "/usr/local/bin/llama-server"],
        "strata": ["strata", str(Path.home() / ".local/bin/strata"), "/opt/homebrew/bin/strata", "/usr/local/bin/strata"],
        "vllm": [
            "vllm",
            py_bin,
            str(Path.home() / ".local/bin/vllm"),
            "/opt/homebrew/bin/vllm",
            "/usr/local/bin/vllm",
            "/content/tpu-vllm-env/bin/vllm",
            "/content/vllm-env/bin/vllm",
        ],
    }
    for key, paths in candidates.items():
        for cand in paths:
            if os.sep not in cand and (os.altsep is None or os.altsep not in cand):
                resolved = shutil.which(cand, path=safe_path) if safe_path else None
            else:
                cp = Path(cand)
                resolved = cand if _is_trusted_executable(cp) else None
            if resolved:
                try:
                    found[key] = str(Path(resolved).resolve())
                except OSError:
                    found[key] = resolved
                break
    return found


def detect_hardware(
    *,
    override_os: Optional[str] = None,
    override_arch: Optional[str] = None,
    override_cpu: Optional[Tuple[str, int, int]] = None,
    override_ram: Optional[Tuple[float, float]] = None,
    override_gpus: Optional[List[GPUDevice]] = None,
    override_runtimes: Optional[Dict[str, str]] = None,
) -> HardwareProfile:
    """Detect local CPU, RAM, GPUs, Apple Silicon, AMD Ryzen AI Max+ 395/495, and installed runtimes."""
    os_name = override_os or platform.system()
    arch = override_arch or platform.machine()
    total_ram_gb, avail_ram_gb = override_ram if override_ram is not None else _probe_host_ram_gb(os_name)
    cpu_brand, phys_cores, log_cores = override_cpu if override_cpu is not None else _probe_cpu_info(os_name)

    if override_gpus is not None:
        gpus = list(override_gpus)
    else:
        gpus = []
        gpus.extend(_probe_apple_silicon(os_name, arch, cpu_brand, total_ram_gb))
        gpus.extend(_probe_google_tpus(os_name))
        gpus.extend(_probe_nvidia_gpus())
        gpus.extend(_probe_amd_gpus(os_name, cpu_brand, total_ram_gb))

    runtimes = dict(override_runtimes) if override_runtimes is not None else detect_installed_runtimes()

    # Rank GPUs/TPUs: prefer highest effective HBM/VRAM, preferring CUDA/Metal/ROCm/TPU
    gpus.sort(key=lambda g: (g.vram_gb, 1 if g.backend_api in ("cuda", "metal", "rocm", "tpu") else 0), reverse=True)

    is_apple = any(g.vendor == "apple" for g in gpus)
    is_tpu = any(g.vendor == "tpu" for g in gpus)
    tpu_chips = sum(1 for g in gpus if g.vendor == "tpu")
    is_amd_ai_max = any(g.is_strix_halo for g in gpus) or bool(_AMD_UNIFIED_APU_RE.search(cpu_brand))
    is_unified = any(g.is_unified_memory for g in gpus)

    if gpus:
        primary = gpus[0]
        # Sum VRAM across identical-vendor discrete GPUs (e.g., 2x 24GB RTX 4090)
        same_vendor_discrete = [g for g in gpus if g.vendor == primary.vendor and not g.is_unified_memory]
        if same_vendor_discrete and not primary.is_unified_memory:
            eff_vram = round(sum(g.vram_gb for g in same_vendor_discrete), 2)
        else:
            eff_vram = primary.vram_gb
        primary_vendor = primary.vendor
        primary_acc = primary.backend_api
    else:
        eff_vram = 0.0
        primary_vendor = "cpu"
        primary_acc = "cpu"

    return HardwareProfile(
        os_name=os_name,
        arch=arch,
        cpu_brand=cpu_brand,
        physical_cores=phys_cores,
        logical_cores=log_cores,
        total_ram_gb=total_ram_gb,
        available_ram_gb=avail_ram_gb,
        gpus=gpus,
        primary_vendor=primary_vendor,
        primary_accelerator=primary_acc,
        effective_vram_gb=eff_vram,
        is_unified_memory=is_unified,
        is_amd_ai_max=is_amd_ai_max,
        is_apple_silicon=is_apple,
        is_tpu=is_tpu,
        tpu_chips=tpu_chips,
        installed_runtimes=runtimes,
    )


def _llama_base_cmd(
    artifact_hf_tag: str,
    *,
    ctx: int,
    threads: int,
    ngl: int,
    offload_regex: str = "",
    offload_ple_cpu: bool = False,
    port: int = 8000,
    kv_q8: bool = True,
    batch: int = 512,
    ubatch: int = 256,
    no_mmap: bool = False,
    model_path: str = "",
    mmproj_path: str = "",
) -> List[str]:
    argv = ["llama-server"]
    if model_path:
        argv.extend(["-m", model_path])
    else:
        argv.extend(["-hf", f"{HF_REPO_GGUF}:{artifact_hf_tag}"])
    if mmproj_path:
        argv.extend(["--mmproj", mmproj_path])
    argv.extend([
        "--alias", "Qwen4-35B-A3B-ModelBank",
        "-ngl", str(ngl),
        "-c", str(ctx),
        "-t", str(threads),
        "-b", str(batch),
        "-ub", str(ubatch),
        "--flash-attn", "on",
        "--jinja",
        "--reasoning-format", "auto",
        "--host", "127.0.0.1",
        "--port", str(port),
    ])
    if kv_q8:
        argv.extend(["-ctk", "q8_0", "-ctv", "q8_0"])
    if offload_ple_cpu:
        argv.extend(["-ot", r"per_layer_token_embd\.weight=CPU"])
    if offload_regex:
        argv.extend(["-ot", offload_regex])
    if no_mmap:
        argv.append("--no-mmap")
    return argv


def _classify_hardware(p: HardwareProfile) -> Tuple[str, str, str]:
    v = p.effective_vram_gb
    r = p.total_ram_gb
    if p.primary_vendor == "tpu":
        tpu_devs = [g for g in p.gpus if g.vendor == "tpu"]
        gen = (tpu_devs[0].compute_cap if tpu_devs and tpu_devs[0].compute_cap else "v6e").lower()
        chips = max(1, p.tpu_chips)
        if v >= 90.0:
            return (
                "tpu_pod",
                f"Google Cloud TPU Pod ({gen}-{chips} · {v:.0f} GB HBM3e) — Native vLLM-TPU FP8 / Expert-Parallel Ready",
                f"Google Cloud TPU 集群（{gen}-{chips} · {v:.0f} GB HBM3e）— 原生 vLLM-TPU FP8 与专家并行满血加速",
            )
        return (
            "tpu_single",
            f"Google Cloud TPU ({gen}-{chips} · {v:.1f} GB HBM3e + {r:.0f} GB RAM) — Native TPU W4A16 & Strata Hybrid Ready",
            f"Google Cloud TPU（{gen}-{chips} · {v:.1f} GB HBM3e + {r:.0f} GB 内存）— 原生 TPU 4-bit / Strata 混算加速就绪",
        )
    if p.is_amd_ai_max and r >= 48.0:
        return (
            "unified_high_mem",
            f"AMD Ryzen AI Max+ Unified ({r:.0f} GB LPDDR5X · ~{v:.0f} GB GPU Heap) — Full-Precision Zero-Copy Ready",
            f"AMD Ryzen AI Max+ 统一内存（{r:.0f} GB 内存 · ~{v:.0f} GB 显存池）— 零拷贝满血直跑",
        )
    if p.is_apple_silicon:
        if r >= 48.0:
            return (
                "unified_high_mem",
                f"Apple Silicon Unified ({r:.0f} GB · ~{v:.0f} GB Metal) — Full-Speed Metal Ready",
                f"Apple Silicon 统一内存（{r:.0f} GB · ~{v:.0f} GB Metal）— 满血原生加速",
            )
        if r >= 24.0:
            return (
                "vram_16_24gb",
                f"Apple Silicon Unified ({r:.0f} GB · ~{v:.0f} GB Metal) — Dynamic 2.0 & Strata Ready",
                f"Apple Silicon（{r:.0f} GB · ~{v:.0f} GB Metal）— 动态量化与 Strata 丝滑运行",
            )
        return (
            "vram_12gb",
            f"Apple Silicon 16 GB ({r:.0f} GB · ~{v:.0f} GB Metal) — Compact Strata v3 / Edge GGUF Ready",
            f"Apple Silicon {r:.0f} GB — 推荐 Strata Compact-v3 / Edge 2-bit 轻量化高速直跑",
        )
    if v >= 62.0:
        return (
            "server_gpu",
            f"Server-Class GPU ({v:.0f} GB VRAM · {p.primary_accelerator.upper()}) — Native vLLM FP8 / BF16 Ready",
            f"服务器级显卡（{v:.0f} GB 显存 · {p.primary_accelerator.upper()}）— 原生 vLLM FP8 / BF16 满血推理",
        )
    if v >= 15.5:
        return (
            "vram_16_24gb",
            f"High-VRAM Desktop GPU ({v:.0f} GB VRAM · {p.primary_accelerator.upper()}) — Fast MoE & Strata Balanced Ready",
            f"高显存独显（{v:.0f} GB · {p.primary_accelerator.upper()}）— 高速全量/轻卸载直跑",
        )
    if v >= 10.5:
        return (
            "vram_12gb",
            f"12 GB Mainstream GPU ({v:.0f} GB VRAM · {p.primary_accelerator.upper()}) — Strata Compact-v3 & Hybrid MoE Ready",
            f"12 GB 主流显卡（{v:.0f} GB · {p.primary_accelerator.upper()}）— Strata 12G 专版 + 智能 MoE 专家分流",
        )
    if v >= 6.5:
        return (
            "vram_8gb",
            f"8 GB Consumer GPU ({v:.0f} GB VRAM + {r:.0f} GB RAM · {p.primary_accelerator.upper()}) — Hybrid MoE Expert Offload Ready",
            f"8 GB 消费级显卡（{v:.0f} GB 显存 + {r:.0f} GB 内存 · {p.primary_accelerator.upper()}）— 智能 MoE 专家分流高速直跑",
        )
    if v >= 3.5:
        return (
            "vram_4gb",
            f"4 GB Entry GPU ({v:.0f} GB VRAM + {r:.0f} GB RAM · {p.primary_accelerator.upper()}) — 3B-Active MoE Spine-on-GPU Turbo Mode",
            f"4 GB 入门显卡（{v:.0f} GB 显存 + {r:.0f} GB 内存 · {p.primary_accelerator.upper()}）— 3B 激活热主干驻留显存极速模式",
        )
    return (
        "cpu_only",
        f"CPU-Only Mode ({p.physical_cores} Physical Cores · {r:.0f} GB RAM) — Sparse 3B-Active CPU Fast Path",
        f"纯 CPU 模式（{p.physical_cores} 物理核心 · {r:.0f} GB 内存）— 3B 激活稀疏 MoE 纯 CPU 高效推理",
    )


def build_hardware_plan(
    profile: Optional[HardwareProfile] = None,
    *,
    backend_port: int = 8000,
    model_path: str = "",
    mmproj_path: str = "",
) -> HardwarePlan:
    """Compute the optimal Qwen4-35B-A3B-ModelBank deployment plan & all runnable tiers for the detected machine."""
    p = profile or detect_hardware()
    hw_class, headline, headline_zh = _classify_hardware(p)
    v = p.effective_vram_gb
    r = p.total_ram_gb
    threads = max(2, min(p.physical_cores, 32))
    acc = p.primary_accelerator

    env_vars: Dict[str, str] = {}
    if p.primary_vendor == "amd" and acc == "vulkan":
        env_vars["GGML_VK_VISIBLE_DEVICES"] = "0"
    elif p.primary_vendor == "amd" and acc == "rocm" and p.is_amd_ai_max:
        env_vars["HSA_ENABLE_SDMA"] = "0"

    # Build comprehensive tier catalog tailored to THIS machine's exact VRAM + RAM.
    # Note: GGUF disk_gb values (25.4 / 27.6 / 31.2 / 38.2 / 51.8 GB) reflect verified
    # Qwen4-35B-A3B-ModelBank-GGUF quantized-PLE artifacts (q2_k..q6_k per_layer_token_embd).
    tiers: List[TierOption] = []

    # 1. 4 GB Ultra-Low-VRAM Turbo (or Pure CPU Sparse 3B Fallback when v < 3.5 GB)
    ram_ok_4g_gguf = r >= 28.0
    is_cpu_fallback = v < 3.5
    if hw_class == "vram_4gb" and ram_ok_4g_gguf:
        fit_4g = "optimal"
    elif (v >= 3.5 and r >= 20.0) or (is_cpu_fallback and r >= 28.0):
        fit_4g = "good"
    elif r >= 15.0:
        fit_4g = "tight"
    else:
        fit_4g = "incompatible"
    offload_4g = r"\.ffn_.*_exps\.=CPU"
    tiers.append(
        TierOption(
            tier_id="moe_4gb_turbo",
            label="CPU Sparse 3B · UD-IQ2_XXS (Pure CPU Fallback)" if is_cpu_fallback else "4 GB GPU Turbo · UD-IQ2_XXS (MoE Spine-on-GPU)",
            label_zh="纯 CPU 稀疏 3B 极速版 · UD-IQ2_XXS" if is_cpu_fallback else "4 GB 显卡极速版 · UD-IQ2_XXS（注意力/共享专家驻显存）",
            engine="llama.cpp",
            accelerator="cpu" if is_cpu_fallback else acc,
            repo_id=HF_REPO_GGUF,
            artifact="Qwen4-35B-A3B-ModelBank-UD-IQ2_XXS.gguf",
            disk_gb=25.4,
            min_vram_gb=0.0 if is_cpu_fallback else 3.5,
            min_ram_gb=16.0,
            fit=fit_4g,
            fit_reason=(
                "Runs full 35B MoE purely on CPU RAM by activating only 3B parameters per token."
                if is_cpu_fallback
                else "Pins Attention, Q8_0 KV Cache & Shared Experts (~2.9 GB) in 4 GB VRAM; CPU handles PLE + 3B active routed experts."
            ),
            fit_reason_zh=(
                "纯 CPU 内存运行满血 35B MoE，每 Token 仅激活 3B 参数，无需独显即可离线畅跑。"
                if is_cpu_fallback
                else "将注意力、Q8_0 KV 缓存与共享专家（仅约 2.9 GB）锁在 4 GB 显存内，PLE 与 3B 路由专家在内存运行，彻底告别 OOM。"
            ),
            estimated_tok_s="6–12 tok/s" if is_cpu_fallback else "10–22 tok/s",
            context_length=16384,
            moe_offload_mode="cpu_only" if is_cpu_fallback else "all_experts_cpu",
            moe_offload_regex="" if is_cpu_fallback else offload_4g,
            command_argv=_llama_base_cmd(
                "UD-IQ2_XXS",
                ctx=16384,
                threads=threads,
                ngl=0 if is_cpu_fallback else 99,
                offload_regex="" if is_cpu_fallback else offload_4g,
                offload_ple_cpu=not is_cpu_fallback,
                port=backend_port,
                kv_q8=True,
                batch=512,
                ubatch=256,
                model_path=model_path,
                mmproj_path=mmproj_path,
            ),
            env_vars=dict(env_vars),
        )
    )

    # 2. Strata v3 Compact-v3 (15.26 GB disk — BEST for 16 GB RAM + 4–12 GB GPU & 16 GB Apple Silicon!)
    fit_strata_c = (
        "optimal"
        if (hw_class in ("vram_12gb",) or (hw_class == "vram_4gb" and r < 28.0) or (p.is_apple_silicon and r <= 18.0))
        else ("good" if (r >= 15.0 or v >= 12.0) else "tight")
    )
    strata_cmd = [
        "strata", "launch",
        "--family", "qwen4-35b-a3b",
        "--model", "compact-v3",
        "--host", "127.0.0.1",
        "--port", str(backend_port),
        "--context", "32768",
        "--yes",
        "--no-tui",
    ]
    if model_path:
        strata_cmd.extend(["--model-path", model_path])
    tiers.append(
        TierOption(
            tier_id="strata_compact_v3",
            label="Strata v3 Compact-v3 (15.3 GB · 4–12 GB GPU / 16 GB Mac)",
            label_zh="Strata v3 Compact-v3（仅 15.3 GB · 4–12 GB 显卡 / 16 GB 苹果首选）",
            engine="strata",
            accelerator=acc,
            repo_id=HF_REPO_STRATA,
            artifact="Qwen4-35B-A3B-ModelBank-Compact-v3.strata",
            disk_gb=15.3,
            min_vram_gb=4.0,
            min_ram_gb=16.0,
            fit=fit_strata_c,
            fit_reason="Smallest full-capability footprint (15.3 GB) with native Strata v3 streaming from GPU+RAM+NVMe.",
            fit_reason_zh="最小体积满血版（仅 15.3 GB），支持 Strata v3 原生显存+内存+NVMe 流式加载，16 GB 内存即可畅跑。",
            estimated_tok_s="25–65 tok/s" if v >= 10.5 else "14–32 tok/s",
            context_length=32768,
            moe_offload_mode="strata_stream",
            moe_offload_regex="",
            command_argv=strata_cmd,
            env_vars=dict(env_vars),
        )
    )

    # 3. 8 GB Consumer GPU Hybrid MoE (Top 12 hot MoE layers + full attention in 8 GB VRAM, PLE + layers 12+ on CPU)
    offload_8g = r"blk\.(1[2-9]|[2-9][0-9])\.ffn_.*_exps\.=CPU"
    fit_8g = "optimal" if hw_class == "vram_8gb" else ("good" if (v >= 6.5 and r >= 24.0) else ("tight" if v >= 6.5 else "incompatible"))
    tiers.append(
        TierOption(
            tier_id="moe_8gb_hybrid",
            label="8 GB GPU Hybrid · UD-Q2_K_XL (12 Hot Layers in VRAM)",
            label_zh="8 GB 显卡混算极速版 · UD-Q2_K_XL（前 12 层热点专家驻显存）",
            engine="llama.cpp",
            accelerator=acc if v >= 6.5 else "cpu",
            repo_id=HF_REPO_GGUF,
            artifact="Qwen4-35B-A3B-ModelBank-UD-Q2_K_XL.gguf",
            disk_gb=27.6,
            min_vram_gb=6.5,
            min_ram_gb=16.0,
            fit=fit_8g,
            fit_reason="Keeps Attention, KV Cache, Shared Experts + 12 hot MoE layers (~6.8 GB) in 8 GB VRAM for 20-40 tok/s.",
            fit_reason_zh="将全部注意力、KV 缓存、共享专家与前 12 层热点 MoE 专家锁在 8 GB 显存（~6.8 GB），速度可达 20–40 tok/s。",
            estimated_tok_s="20–40 tok/s",
            context_length=32768,
            moe_offload_mode="hybrid_moe",
            moe_offload_regex=offload_8g,
            command_argv=_llama_base_cmd(
                "UD-Q2_K_XL",
                ctx=32768,
                threads=threads,
                ngl=99,
                offload_regex=offload_8g,
                offload_ple_cpu=True,
                port=backend_port,
                kv_q8=True,
                model_path=model_path,
                mmproj_path=mmproj_path,
            ),
            env_vars=dict(env_vars),
        )
    )

    # 4. 12 GB GPU Hybrid MoE (Top 20 hot MoE layers in 12 GB VRAM -> 35-65 tok/s)
    offload_12g = r"blk\.(2[0-9]|[3-9][0-9])\.ffn_.*_exps\.=CPU"
    fit_12g = "good" if (v >= 10.5 and r >= 24.0) else ("tight" if v >= 10.5 else "incompatible")
    tiers.append(
        TierOption(
            tier_id="moe_12gb_hybrid",
            label="12 GB GPU Hybrid · UD-Q3_K_XL (20 Hot Layers in VRAM)",
            label_zh="12 GB 显卡混算高质版 · UD-Q3_K_XL（前 20 层热点专家驻显存）",
            engine="llama.cpp",
            accelerator=acc if v >= 10.5 else "cpu",
            repo_id=HF_REPO_GGUF,
            artifact="Qwen4-35B-A3B-ModelBank-UD-Q3_K_XL.gguf",
            disk_gb=31.2,
            min_vram_gb=10.5,
            min_ram_gb=24.0,
            fit=fit_12g,
            fit_reason="Fits 20 MoE layers + full attention in 12 GB VRAM with Dynamic 2.0 3-bit precision.",
            fit_reason_zh="12 GB 显存直接驻留前 20 层 MoE 专家与全部注意力层，动态 3-bit 兼顾高智商与 35–65 tok/s 高速。",
            estimated_tok_s="35–65 tok/s",
            context_length=65536,
            moe_offload_mode="hybrid_moe",
            moe_offload_regex=offload_12g,
            command_argv=_llama_base_cmd(
                "UD-Q3_K_XL",
                ctx=65536,
                threads=threads,
                ngl=99,
                offload_regex=offload_12g,
                offload_ple_cpu=True,
                port=backend_port,
                kv_q8=True,
                model_path=model_path,
                mmproj_path=mmproj_path,
            ),
            env_vars=dict(env_vars),
        )
    )

    # 5. Flagship GGUF UD-Q4_K_XL (38.2 GB — #1 GGUF for 24–48 GB discrete GPU / 48–64 GB Mac & AI Max+ 395 64 GB)
    # Never recommend 38.2 GB UD-Q4_K_XL on 24–32 GB unified memory or 16 GB GPU + 16 GB RAM hosts (would OOM),
    # and never emit CPU expert offload on unified memory (GPU and CPU share physical DRAM).
    q4_mem_ok = (r >= 44.0) if p.is_unified_memory else (v >= 40.0 or (v >= 15.5 and r >= 32.0))
    q4_needs_partial = (not p.is_unified_memory) and (15.5 <= v < 40.0)
    offload_q4 = (
        ""
        if p.is_unified_memory
        else (
            r"blk\.(2[4-9]|[3-9][0-9])\.ffn_.*_exps\.=CPU"
            if (15.5 <= v < 26.0)
            else (r"blk\.(3[2-9]|[4-9][0-9])\.ffn_.*_exps\.=CPU" if (26.0 <= v < 40.0) else "")
        )
    )
    fit_q4 = (
        "optimal"
        if (q4_mem_ok and (hw_class == "vram_16_24gb" or (hw_class == "unified_high_mem" and v < 62.0)))
        else ("good" if (q4_mem_ok and v >= 15.5) else "incompatible")
    )
    tiers.append(
        TierOption(
            tier_id="gguf_ud_q4_k_xl",
            label="Flagship GGUF · UD-Q4_K_XL (#1 Quality/Speed Balance)",
            label_zh="旗舰 GGUF · UD-Q4_K_XL（动态 4-bit 质量与速度甜点）",
            engine="llama.cpp",
            accelerator=acc if v >= 15.5 else "cpu",
            repo_id=HF_REPO_GGUF,
            artifact="Qwen4-35B-A3B-ModelBank-UD-Q4_K_XL.gguf",
            disk_gb=38.2,
            min_vram_gb=16.0,
            min_ram_gb=44.0 if p.is_unified_memory else 32.0,
            fit=fit_q4,
            fit_reason="Full GPU zero-offload on >=40 GB VRAM / >=48 GB Unified; smart partial offload on 16-32 GB discrete GPUs.",
            fit_reason_zh="40 GB+ 显存或 48 GB+ 统一内存可全量 100% 进 GPU 零卸载；16–32 GB 独显自动启用轻量局部卸载。",
            estimated_tok_s="65–110 tok/s" if not q4_needs_partial else "40–75 tok/s",
            context_length=131072 if v >= 44.0 else 65536,
            moe_offload_mode="full_gpu" if not offload_q4 else "hybrid_moe",
            moe_offload_regex=offload_q4,
            command_argv=_llama_base_cmd(
                "UD-Q4_K_XL",
                ctx=131072 if v >= 44.0 else 65536,
                threads=threads,
                ngl=99,
                offload_regex=offload_q4,
                offload_ple_cpu=(not p.is_unified_memory and 15.5 <= v < 26.0),
                port=backend_port,
                kv_q8=True,
                no_mmap=bool(p.is_amd_ai_max and v >= 48.0),
                model_path=model_path,
                mmproj_path=mmproj_path,
            ),
            env_vars=dict(env_vars),
        )
    )

    # 6. Studio Unified 6-bit / 8-bit (AMD Ryzen AI Max+ 395/495 96-128 GB & Apple M-Max/Ultra 96-192 GB!)
    fit_q6 = "optimal" if (hw_class == "unified_high_mem" and v >= 62.0) else ("good" if v >= 58.0 else "incompatible")
    tiers.append(
        TierOption(
            tier_id="unified_studio_q6k",
            label="AI Max+ 395/495 & Mac Studio · Q6_K + 262K Context (Zero-Copy)",
            label_zh="AI Max+ 395/495 & Mac Studio 满血版 · Q6_K + 262K 长上下文",
            engine="llama.cpp",
            accelerator=acc if v >= 56.0 else "cpu",
            repo_id=HF_REPO_GGUF,
            artifact="Qwen4-35B-A3B-ModelBank-Q6_K.gguf",
            disk_gb=51.8,
            min_vram_gb=58.0,
            min_ram_gb=64.0,
            fit=fit_q6,
            fit_reason="Near-lossless 6-bit full GPU load with 262K context window on 96-128 GB Unified Memory (Strix Halo / M-Max/Ultra).",
            fit_reason_zh="专为 96–128 GB 统一内存（Ryzen AI Max+ 395/495、Apple M Max/Ultra）优化：近无损 6-bit 全量常驻 GPU + 262K 长上下文。",
            estimated_tok_s="55–105 tok/s",
            context_length=262144,
            moe_offload_mode="full_gpu",
            moe_offload_regex="",
            command_argv=_llama_base_cmd(
                "Q6_K",
                ctx=262144,
                threads=threads,
                ngl=99,
                port=backend_port,
                kv_q8=True,
                no_mmap=bool(p.is_amd_ai_max),
                model_path=model_path,
                mmproj_path=mmproj_path,
            ),
            env_vars=dict(env_vars),
        )
    )

    # 7. Server-Class vLLM Official 2D Blockwise FP8 / BF16 (64-96 GB+ Datacenter GPU)
    use_bf16 = v >= 92.0 and not p.is_unified_memory and p.primary_vendor in ("nvidia", "amd")
    fit_vllm = "optimal" if hw_class == "server_gpu" else ("good" if (v >= 62.0 and p.primary_vendor in ("nvidia", "amd") and not p.is_unified_memory) else "incompatible")
    vllm_repo = HF_REPO_BF16 if use_bf16 else HF_REPO_FP8
    tiers.append(
        TierOption(
            tier_id="vllm_server_flagship",
            label=f"vLLM Server Flagship · {'BF16 (113.7 GB)' if use_bf16 else 'Official 2D FP8 (60.2 GB)'}",
            label_zh=f"vLLM 服务器满血版 · {'BF16 全精度 (113.7 GB)' if use_bf16 else '官方 2D FP8 (60.2 GB)'}",
            engine="vllm",
            accelerator=acc if acc in ("cuda", "rocm") else "cuda",
            repo_id=vllm_repo,
            artifact=vllm_repo,
            disk_gb=113.7 if use_bf16 else 60.2,
            min_vram_gb=90.0 if use_bf16 else 62.0,
            min_ram_gb=64.0,
            fit=fit_vllm,
            fit_reason="Production high-concurrency serving via vLLM >= 0.36.0 with prefix caching & native Qwen4 tool/reasoning parsers.",
            fit_reason_zh="生产级高并发 vLLM 0.36.0 原生引擎，开启前缀缓存与 Qwen4 工具/思考解析，单流可达 160 tok/s。",
            estimated_tok_s="150–165 tok/s",
            context_length=131072,
            moe_offload_mode="full_gpu",
            moe_offload_regex="",
            command_argv=[
                "vllm", "serve", model_path or vllm_repo,
                "--host", "127.0.0.1",
                "--port", str(backend_port),
                "--served-model-name", "Qwen4-35B-A3B-ModelBank",
                "--enable-prefix-caching",
                "--enable-auto-tool-choice",
                "--tool-call-parser", "qwen4",
                "--reasoning-parser", "qwen4",
                "--trust-remote-code",
            ],
            env_vars=dict(env_vars),
        )
    )

    # 8. Google Cloud TPU tiers (included when primary accelerator is Cloud TPU)
    per_chip_tpu_hbm = min((g.vram_gb for g in p.gpus if g.vendor == "tpu"), default=0.0)
    if p.primary_vendor == "tpu":
        xla_cache_dir = str(Path.home() / ".cache" / "modelbank" / "xla")
        tpu_env = {
            "PJRT_DEVICE": "TPU",
            "VLLM_USE_V1": "1",
            "JAX_COMPILATION_CACHE_DIR": xla_cache_dir,
        }
        chips = max(1, p.tpu_chips)
        tp_size = 8 if chips >= 8 else (4 if chips >= 4 else (2 if chips >= 2 else 1))
        # Single-chip W4A16 requires >=28 GiB HBM3e ON EACH CHIP (e.g. v6e-1 = 31.25 GiB);
        # 16 GiB/chip v5e-1 / v5e-2 / v5e-4 cannot hold 20 GB W4A16 on 1 chip -> incompatible (no OOM!).
        w4_tpu_repo = "ModelBank/Qwen4-35B-A3B-ModelBank-W4A16-TPU"
        fit_tpu_single = (
            "optimal" if (hw_class == "tpu_single" and per_chip_tpu_hbm >= 28.0 and bool(model_path))
            else ("good" if per_chip_tpu_hbm >= 28.0 else "incompatible")
        )
        tiers.append(
            TierOption(
                tier_id="tpu_v6e_single",
                label=f"Cloud TPU v6e-1 W4A16 ({v:.1f} GB HBM3e · 4-bit XLA)",
                label_zh=f"Cloud TPU v6e-1 4-bit 加速（{v:.1f} GB HBM3e · vLLM-TPU / XLA）",
                engine="vllm",
                accelerator="tpu",
                repo_id=w4_tpu_repo,
                artifact=w4_tpu_repo,
                disk_gb=20.0,
                min_vram_gb=28.0,
                min_ram_gb=64.0,
                fit=fit_tpu_single,
                fit_reason="Fits 4-bit W4A16 weights (~20 GB) + FP8 KV cache in 31.25 GiB v6e-1 HBM3e (pass local W4 checkpoint via --model-path; v5e-1 16 GB uses Strata).",
                fit_reason_zh="适配单卡 31.25 GiB v6e-1 HBM3e：4-bit W4A16 权重（~20 GB）+ FP8 KV 缓存不爆显存（16 GB v5e-1 自动回落 Strata 混算）。",
                estimated_tok_s="65–115 tok/s",
                context_length=32768,
                moe_offload_mode="full_gpu",
                moe_offload_regex="",
                command_argv=[
                    "vllm", "serve", model_path or w4_tpu_repo,
                    "--host", "127.0.0.1",
                    "--port", str(backend_port),
                    "--served-model-name", "Qwen4-35B-A3B-ModelBank",
                    "--max-model-len", "32768",
                    "--kv-cache-dtype", "fp8",
                    "--enable-prefix-caching",
                    "--enable-auto-tool-choice",
                    "--tool-call-parser", "qwen4",
                    "--reasoning-parser", "qwen4",
                    "--trust-remote-code",
                ],
                env_vars=dict(tpu_env),
            )
        )
        # Gate FP8 (60.2 GB) on >=90 GiB HBM (e.g. v6e-4=125 GiB, v5e-8=128 GiB) and BF16 (113.7 GB) on >=180 GiB (v6e-8=250 GiB, v5p-4=380 GiB)
        pod_bf16 = v >= 180.0
        pod_ctx = 131072 if v >= 160.0 else 65536
        fit_tpu_pod = "optimal" if (hw_class == "tpu_pod" and v >= 90.0) else "incompatible"
        pod_repo = HF_REPO_BF16 if pod_bf16 else HF_REPO_FP8
        tiers.append(
            TierOption(
                tier_id="tpu_pod_vllm",
                label=f"Cloud TPU Pod · TP={tp_size} Expert-Parallel ({'BF16' if pod_bf16 else 'FP8'})",
                label_zh=f"Cloud TPU 集群满血版 · TP={tp_size} 专家并行（{'BF16' if pod_bf16 else 'FP8'}）",
                engine="vllm",
                accelerator="tpu",
                repo_id=pod_repo,
                artifact=pod_repo,
                disk_gb=113.7 if pod_bf16 else 60.2,
                min_vram_gb=180.0 if pod_bf16 else 90.0,
                min_ram_gb=128.0,
                fit=fit_tpu_pod,
                fit_reason=f"Multi-chip TPU Pod serving across {chips} chips with TP={tp_size}, Expert Parallelism & FP8 KV cache (zero OOM margin).",
                fit_reason_zh=f"多芯片 TPU Pod 原生张量与专家并行（{chips} 芯片 / TP={tp_size}），留足 KV 与 XLA 显存余量。",
                estimated_tok_s="180–260 tok/s",
                context_length=pod_ctx,
                moe_offload_mode="full_gpu",
                moe_offload_regex="",
                command_argv=[
                    "vllm", "serve", model_path or pod_repo,
                    "--host", "127.0.0.1",
                    "--port", str(backend_port),
                    "--served-model-name", "Qwen4-35B-A3B-ModelBank",
                    "--tensor-parallel-size", str(tp_size),
                    "--enable-expert-parallel",
                    "--kv-cache-dtype", "fp8",
                    "--max-model-len", str(pod_ctx),
                    "--enable-prefix-caching",
                    "--enable-auto-tool-choice",
                    "--tool-call-parser", "qwen4",
                    "--reasoning-parser", "qwen4",
                    "--trust-remote-code",
                ],
                env_vars=dict(tpu_env),
            )
        )

    # Pick exact #1 recommendation by hardware class
    rec_priority = {
        "tpu_pod": ["tpu_pod_vllm", "tpu_v6e_single", "strata_compact_v3"],
        "tpu_single": ["tpu_v6e_single", "strata_compact_v3", "moe_4gb_turbo"] if per_chip_tpu_hbm >= 28.0 else ["strata_compact_v3", "moe_4gb_turbo"],
        "server_gpu": ["vllm_server_flagship", "unified_studio_q6k", "gguf_ud_q4_k_xl"],
        "unified_high_mem": ["unified_studio_q6k", "gguf_ud_q4_k_xl", "strata_compact_v3"],
        "vram_16_24gb": ["gguf_ud_q4_k_xl", "strata_compact_v3", "moe_12gb_hybrid"],
        "vram_12gb": ["strata_compact_v3", "moe_12gb_hybrid", "moe_8gb_hybrid"],
        "vram_8gb": ["moe_8gb_hybrid", "strata_compact_v3", "moe_4gb_turbo"],
        "vram_4gb": ["moe_4gb_turbo", "strata_compact_v3"] if r >= 28.0 else ["strata_compact_v3", "moe_4gb_turbo"],
        "cpu_only": ["strata_compact_v3", "moe_4gb_turbo"],
    }
    by_id = {t.tier_id: t for t in tiers}
    recommended: Optional[TierOption] = None
    for tid in rec_priority.get(hw_class, ["strata_compact_v3"]):
        cand = by_id.get(tid)
        if cand and cand.fit != "incompatible":
            recommended = cand
            break
    if recommended is None:
        recommended = by_id["strata_compact_v3"]
    recommended.recommended = True

    tips: List[str] = []
    tips_zh: List[str] = []
    if hw_class in ("vram_4gb", "vram_8gb", "vram_12gb"):
        tips.append("Low-VRAM MoE Turbo active: Attention + Q8_0 KV Cache + Shared Experts stay on GPU while only 3B active experts stream via CPU RAM.")
        tips_zh.append("已自动开启低显存 MoE 极速分流：注意力、Q8_0 KV 缓存与共享专家驻留显存，CPU 仅算 3B 激活专家，速度比传统切层快 5–10 倍。")
    if p.is_amd_ai_max:
        if p.os_name == "Linux" and v < r * 0.70:
            tips.append("AMD Ryzen AI Max+ (Strix Halo) Linux tip: increase TTM GTT pool via kernel param `amdttm.pages_limit` / `ttm.pages_limit` (~78% RAM) for full 64-96 GB GPU heap.")
            tips_zh.append("已识别 Linux 下 AMD Ryzen AI Max+ 395/495：检测到当前 GTT 显存池偏小，建议配置内核参数 `amdttm.pages_limit` / `ttm.pages_limit` 至 ~78% 物理内存以释放完整大显存。")
        else:
            tips.append("AMD Ryzen AI Max+ (Strix Halo) detected: Vulkan/ROCm zero-copy unified heap enabled (set BIOS UMA/GTT >= 64-96 GB for maximum context).")
            tips_zh.append("已识别 AMD Ryzen AI Max+ 395/495 统一内存架构：默认启用 Vulkan/ROCm 零拷贝大显存池（建议在 BIOS / Linux gttsize 分配 64–96 GB 共享显存）。")
    elif p.primary_vendor == "amd":
        tips.append("AMD GPU detected: Vulkan works zero-config on Windows & Linux without heavy ROCm installs; ROCm is auto-used when /opt/rocm is present.")
        tips_zh.append("已识别 AMD 显卡：Windows 与 Linux 均默认支持免驱动折腾的 Vulkan 加速，若已安装 ROCm 则自动优先启用。")
    elif p.is_apple_silicon:
        tips.append("Apple Silicon Metal detected: pinned to performance cores with Flash Attention + Q8_0 KV cache to maximize unified memory bandwidth.")
        tips_zh.append("已识别 Apple Silicon M 系列芯片：自动绑定性能大核 + Metal Flash Attention + Q8_0 KV 缓存，榨干统一内存带宽。")
    elif p.primary_vendor == "tpu":
        tips.append("Google Cloud TPU detected: enable Transparent Hugepages (`echo always > /sys/kernel/mm/transparent_hugepage/enabled`) and keep JAX_COMPILATION_CACHE_DIR under ~/.cache/modelbank/xla for fast cold starts.")
        tips_zh.append("已识别 Google Cloud TPU：建议开启 Transparent Hugepages 并将 JAX_COMPILATION_CACHE_DIR 持久化在 ~/.cache/modelbank/xla 以加速 XLA 冷启动。")
    elif p.primary_vendor == "nvidia":
        tips.append("NVIDIA CUDA detected: Flash Attention + Q8_0 KV cache enabled for maximum throughput and minimal VRAM footprint.")
        tips_zh.append("已识别 NVIDIA CUDA 显卡：已开启 Flash Attention 与 Q8_0 KV 缓存量化，兼顾吞吐与极低显存占用。")

    if not p.installed_runtimes:
        tips.append("Install llama.cpp (`brew install llama.cpp` on macOS / `winget install ggml.llamacpp` on Windows) for instant 1-click local launch.")
        tips_zh.append("本机暂未检测到 llama-server / strata：macOS 运行 `brew install llama.cpp`、Windows 运行 `winget install ggml.llamacpp` 后即可一键本地启动。")

    return HardwarePlan(
        profile=p,
        hardware_class=hw_class,
        headline=headline,
        headline_zh=headline_zh,
        recommended_tier=recommended,
        all_tiers=tiers,
        tuning_tips=tips,
        tuning_tips_zh=tips_zh,
    )
