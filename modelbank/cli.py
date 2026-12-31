"""Zero-dependency CLI entrypoint for ModelBank (`python3 -m modelbank ...` or `modelbank ...`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import (
    VALID_BACKEND_TYPES,
    VALID_COLLABORATION_MODES,
    VALID_NOTIFICATION_MODES,
    ModelBankConfig,
)
from .desktop import (
    DEFAULT_DESKTOP_HOST,
    DEFAULT_DESKTOP_MAX_PORT,
    DEFAULT_DESKTOP_PORT,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    launch_desktop,
)
from .collaborator import classify_task_profile
from .evolve_loop import AdaptiveBanditRouter
from .hardware import build_hardware_plan, detect_hardware
from .mbpack import (
    VALID_DOMAINS,
    VALID_TTL_CLASSES,
    MBPackRecord,
    MBPackRegistry,
    audit_mbpack,
    build_mbpack_from_folder,
    compact_mbpack,
)
from .mbpack_distill import distill_jsonl_to_mbpack
from .ram_cache import probe_ramdisk_availability
from .runtime_manager import ManagedRuntimeManager
from .server import __version__, run_server
from .skills import SkillCartridgeHub
from .storage import DiskEvolveStore


def _print_utf8(text: str) -> None:
    """Print UTF-8 safely even on Windows cp1252 consoles (avoids UnicodeEncodeError on CJK JSON)."""
    try:
        print(text)
    except UnicodeEncodeError:
        buf = getattr(sys.stdout, "buffer", None)
        if buf is not None:
            buf.write((text + "\n").encode("utf-8", errors="replace"))
            buf.flush()
        else:
            print(text.encode("ascii", errors="backslashreplace").decode("ascii"))


def _check_sqlite_fts5() -> TupleResult:
    try:
        conn = sqlite3.connect(":memory:")
        try:
            conn.execute("CREATE VIRTUAL TABLE _t USING fts5(x);")
            return True, sqlite3.sqlite_version
        finally:
            conn.close()
    except sqlite3.OperationalError:
        return False, sqlite3.sqlite_version


# Simple alias kept Python 3.9 safe without runtime union syntax
TupleResult = Any


def run_doctor(
    data_dir: str = "./modelbank_data",
    ramdisk_dir: str = "/dev/shm/modelbank_hot_cache",
    as_json: bool = False,
) -> int:
    """Inspect runtime environment, SQLite FTS5, /dev/shm RAMDisk, and host RAM/SSD watermarks."""
    py_ver = platform.python_version()
    py_ok = sys.version_info >= (3, 9)
    fts5_ok, sqlite_ver = _check_sqlite_fts5()
    ramdisk_info = probe_ramdisk_availability(ramdisk_dir)

    target_dir = Path(data_dir)
    with tempfile.TemporaryDirectory(prefix="modelbank_doc_") as td:
        probe_db = (
            target_dir / ".modelbank_doctor_probe.sqlite3"
            if (target_dir.exists() and os.access(target_dir, os.W_OK))
            else Path(td) / "probe.sqlite3"
        )
        store = DiskEvolveStore(db_path=probe_db)
        try:
            watermarks = store.check_resource_watermarks()
        finally:
            store.close()
            if probe_db.exists():
                try:
                    probe_db.unlink()
                except OSError:
                    pass
            for suffix in ("-wal", "-shm"):
                p = Path(str(probe_db) + suffix)
                if p.exists():
                    try:
                        p.unlink()
                    except OSError:
                        pass

    hw_plan = build_hardware_plan(detect_hardware())
    hw_prof = hw_plan.profile

    report: Dict[str, Any] = {
        "engine": "ModelBank",
        "version": __version__,
        "platform": platform.platform(),
        "python_version": py_ver,
        "python_ok": py_ok,
        "zero_external_deps": True,
        "sqlite_version": sqlite_ver,
        "sqlite_fts5_enabled": fts5_ok,
        "ramdisk": ramdisk_info,
        "watermarks": watermarks,
        "hardware": hw_plan.to_dict(),
        "status": "ok" if py_ok else "warn",
    }

    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if py_ok else 1

    ram_badge = (
        f"AVAILABLE ({ramdisk_info['ramdisk_dir']}, {ramdisk_info['free_mb']} MB free)"
        if ramdisk_info["writable"]
        else f"FALLBACK -> bounded in-RAM LRU ({ramdisk_info['reason']})"
    )
    ssd_state = "FROZEN (below floor)" if watermarks["disk_growth_frozen"] else "HEALTHY"
    ram_state = "PRESSURE (auto-shrink)" if watermarks["ram_pressure_active"] else "HEALTHY"
    gpu_summary = (
        f"{hw_prof.gpus[0].name} ({hw_prof.effective_vram_gb:.1f} GB · {hw_prof.primary_accelerator.upper()})"
        if hw_prof.gpus
        else f"CPU-Only ({hw_prof.physical_cores} physical cores)"
    )
    runtimes_str = ", ".join(sorted(hw_prof.installed_runtimes.keys())) or "none detected (install llama.cpp or strata)"

    print(f"ModelBank Engine v{__version__} Environment & Hardware Doctor")
    print("=" * 64)
    print(f"  Python Runtime   : {py_ver} ({'OK >= 3.9' if py_ok else 'UNSUPPORTED < 3.9'})")
    print(f"  Dependencies     : Pure Python stdlib (0 third-party packages)")
    print(f"  CPU / RAM        : {hw_prof.cpu_brand} ({hw_prof.physical_cores}P cores) | {hw_prof.total_ram_gb:.1f} GB RAM")
    print(f"  Accelerator      : {gpu_summary}")
    print(f"  Hardware Class   : {hw_plan.hardware_class} -> {hw_plan.recommended_tier.label}")
    print(f"  MoE Offload Mode : {hw_plan.recommended_tier.moe_offload_mode} (est. {hw_plan.recommended_tier.estimated_tok_s})")
    print(f"  Local Runtimes   : {runtimes_str}")
    print(f"  SQLite Engine    : {sqlite_ver} | WAL=enabled | FTS5={'enabled' if fts5_ok else 'fallback-BM25'}")
    print(f"  Tier-0 RAMDisk   : {ram_badge}")
    print(
        f"  Host RAM Headroom: {watermarks['ram_free_pct']:.1f}% free "
        f"(floor >= {watermarks['min_free_ram_pct']:.1f}%) [{ram_state}]"
    )
    print(
        f"  Host SSD Headroom: {watermarks['disk_free_pct']:.1f}% / {watermarks['disk_free_gb']:.1f} GB free "
        f"(floor >= {watermarks['min_free_disk_pct']:.1f}% or {watermarks['min_free_disk_gb']:.1f} GB) [{ssd_state}]"
    )
    print("=" * 64)
    print(f"  Recommended Cmd  : {hw_plan.recommended_tier.to_dict(os_name=hw_prof.os_name)['command_str']}")
    return 0 if py_ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modelbank",
        description="ModelBank Engine v2.0.0 — Zero-Dependency Studio 2.0, Multi-Protocol External API, Cloud TPU & Universal Low-VRAM Serving Engine",
    )
    sub = parser.add_subparsers(dest="command")

    # modelbank version
    sub.add_parser("version", help="Print ModelBank Engine version")

    # modelbank serve
    p_serve = sub.add_parser("serve", help="Start the ModelBank Engine HTTP/1.1 server and ModelBank Studio UI")
    p_serve.add_argument("--config", default="", help="Optional JSON config file path")
    p_serve.add_argument("--host", default=None, help="Bind host (default: 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=None, help="Bind port (default: 8088)")
    p_serve.add_argument(
        "--backend",
        "--backend-url",
        dest="backend",
        default=None,
        help="Initial inference backend URL (e.g. http://127.0.0.1:8000)",
    )
    p_serve.add_argument(
        "--backend-type",
        choices=VALID_BACKEND_TYPES,
        default=None,
        help="Initial backend engine type (strata | vllm | llama.cpp | custom)",
    )
    p_serve.add_argument(
        "--backend-model",
        default=None,
        help="Default model identifier (default: ModelBank/Qwen4-35B-A3B-ModelBank)",
    )
    p_serve.add_argument("--data-dir", default=None, help="Persistent NVMe SQLite data directory")
    p_serve.add_argument(
        "--ramdisk-dir",
        default=None,
        help="Optional tmpfs RAMDisk path (e.g. /dev/shm/modelbank_hot_cache or 'auto')",
    )
    p_serve.add_argument(
        "--max-ram-cache-mb",
        type=float,
        default=None,
        help="Tier-0 RAMDisk/LRU cache cap in MB (default: 256)",
    )
    p_serve.add_argument(
        "--mode",
        choices=VALID_NOTIFICATION_MODES,
        default=None,
        help="Notification/network mode (silent_audited | hybrid_badge | offline_only)",
    )
    p_serve.add_argument(
        "--collaboration-mode",
        choices=VALID_COLLABORATION_MODES,
        default=None,
        help="Test-time multi-expert collaboration mode (off | auto | multi_expert)",
    )

    # modelbank capsule-export
    p_exp = sub.add_parser(
        "capsule-export",
        help="Export a live, SHA256-verified portable Knowledge Capsule (.tar.gz)",
    )
    p_exp.add_argument("--data-dir", required=True, help="Source ModelBank data directory")
    p_exp.add_argument("--out", required=True, help="Output .tar.gz capsule file path")
    p_exp.add_argument(
        "--base-fingerprint",
        default="",
        help="Optional base model fingerprint to record in capsule manifest",
    )

    # modelbank capsule-import
    p_imp = sub.add_parser(
        "capsule-import",
        help="Verify SHA256 and restore/migrate a Knowledge Capsule onto a node or upgraded base model",
    )
    p_imp.add_argument("--data-dir", required=True, help="Target ModelBank data directory")
    p_imp.add_argument("--capsule", required=True, help="Input .tar.gz capsule file path")
    p_imp.add_argument(
        "--new-base-fingerprint",
        default="",
        help="Optional new base model fingerprint (safely resets mismatched LoRA while keeping 100%% of knowledge)",
    )

    # modelbank desktop
    p_desk = sub.add_parser(
        "desktop",
        help="Launch ModelBank Studio in a standalone cross-platform desktop window",
    )
    p_desk.add_argument("--config", default="", help="Optional JSON config file path")
    p_desk.add_argument("--host", default=DEFAULT_DESKTOP_HOST, help="Bind host (default: 127.0.0.1)")
    p_desk.add_argument("--port", type=int, default=DEFAULT_DESKTOP_PORT, help="Preferred port (default: 8088)")
    p_desk.add_argument("--max-port", type=int, default=DEFAULT_DESKTOP_MAX_PORT, help="Max fallback port (default: 8120)")
    p_desk.add_argument("--backend", "--backend-url", dest="backend", default=None, help="Initial inference backend URL")
    p_desk.add_argument("--backend-type", choices=VALID_BACKEND_TYPES, default=None, help="Initial backend engine type")
    p_desk.add_argument("--backend-model", default=None, help="Default model identifier")
    p_desk.add_argument("--data-dir", default=None, help="Persistent data directory (default: ~/.modelbank/data)")
    p_desk.add_argument("--ramdisk-dir", default=None, help="Optional Tier-0 RAMDisk path")
    p_desk.add_argument("--max-ram-cache-mb", type=float, default=None, help="Tier-0 cache cap in MB")
    p_desk.add_argument("--mode", choices=VALID_NOTIFICATION_MODES, default=None, help="Notification/network mode")
    p_desk.add_argument("--collaboration-mode", choices=VALID_COLLABORATION_MODES, default=None, help="Collaboration mode")
    p_desk.add_argument("--no-browser", action="store_true", help="Start server without opening Studio window")
    p_desk.add_argument("--width", type=int, default=DEFAULT_WINDOW_WIDTH, help="Desktop window width (default: 1440)")
    p_desk.add_argument("--height", type=int, default=DEFAULT_WINDOW_HEIGHT, help="Desktop window height (default: 900)")

    # modelbank run (1-command auto-hardware launcher for 4G/8G/12G, NVIDIA/AMD/AI-Max-395/495, Apple Silicon!)
    p_run = sub.add_parser(
        "run",
        help="Auto-detect GPU/VRAM/Unified RAM (4G/8G/12G/AI Max+ 395/495/Apple M) and launch Qwen4-35B-A3B-ModelBank + Studio in one command",
    )
    p_run.add_argument(
        "--tier",
        default="auto",
        help="Hardware tier (auto | moe_4gb_turbo | moe_8gb_hybrid | moe_12gb_hybrid | strata_compact_v3 | gguf_ud_q4_k_xl | unified_studio_q6k | vllm_server_flagship | tpu_v6e_single | tpu_pod_vllm)",
    )
    p_run.add_argument("--model-path", default="", help="Optional local .gguf/.strata model file path")
    p_run.add_argument("--mmproj-path", default="", help="Optional local mmproj-BF16.gguf vision projector path")
    p_run.add_argument("--port", type=int, default=DEFAULT_DESKTOP_PORT, help="ModelBank Studio port (default: 8088)")
    p_run.add_argument("--backend-port", type=int, default=8000, help="Local inference engine port (default: 8000)")
    p_run.add_argument("--context", type=int, default=None, help="Optional context length override")
    p_run.add_argument("--mode", choices=VALID_NOTIFICATION_MODES, default="silent_audited", help="WebGuard network mode")
    p_run.add_argument("--collaboration-mode", choices=VALID_COLLABORATION_MODES, default="auto", help="Multi-expert mode")
    p_run.add_argument("--no-browser", action="store_true", help="Do not open Studio desktop window")
    p_run.add_argument("--dry-run", action="store_true", help="Print detected hardware plan and exact command without launching")

    # modelbank doctor
    p_doc = sub.add_parser(
        "doctor",
        help="Check Python runtime, SQLite FTS5, /dev/shm RAMDisk availability, and host RAM/SSD watermarks",
    )
    p_doc.add_argument("--data-dir", default="./modelbank_data", help="Data directory for disk watermark check")
    p_doc.add_argument(
        "--ramdisk-dir",
        default="/dev/shm/modelbank_hot_cache",
        help="RAMDisk directory to probe (default: /dev/shm/modelbank_hot_cache)",
    )
    p_doc.add_argument("--json", action="store_true", help="Emit structured JSON diagnostics")

    # modelbank skills (Pluggable Hot-Swappable Skill Cartridge Hub)
    p_sk = sub.add_parser(
        "skills",
        help="Manage pluggable hot-swappable Skill Cartridges (effort-isolated LoRA / harness modules)",
    )
    p_sk.add_argument("--data-dir", default="./modelbank_data", help="ModelBank data directory (default: ./modelbank_data)")
    sk_sub = p_sk.add_subparsers(dest="skills_action")

    p_sk_ls = sk_sub.add_parser("list", help="List installed Skill Cartridges")
    p_sk_ls.add_argument("--json", action="store_true", help="Emit JSON output")

    p_sk_in = sk_sub.add_parser("install", help="Install or update a Skill Cartridge")
    p_sk_in.add_argument("--manifest", default="", help="Optional .json cartridge manifest path")
    p_sk_in.add_argument("--id", dest="skill_id", default=None, help="Unique lowercase skill_id")
    p_sk_in.add_argument("--name", default=None, help="Human-readable display name")
    p_sk_in.add_argument("--format", dest="adapter_format", default=None, choices=("harness", "vllm_lora", "gguf_lora", "peft_dir"))
    p_sk_in.add_argument("--adapter-path", default=None, help="Path to local PEFT dir or .gguf LoRA file")
    p_sk_in.add_argument("--vllm-lora-name", default=None, help="Registered vLLM --lora-modules name")
    p_sk_in.add_argument("--llamacpp-lora-id", type=int, default=None, help="llama-server LoRA index ID")
    p_sk_in.add_argument("--scale", type=float, default=None, help="Adapter scale in [0.0, 2.0]")
    p_sk_in.add_argument("--priority", type=int, default=None, help="Priority in [0, 1000]")
    p_sk_in.add_argument("--efforts", default=None, help="Allowed efforts CSV (default: off,low,high — isolates xhigh)")
    p_sk_in.add_argument("--buckets", default=None, help="Trigger context buckets CSV (default: *)")
    p_sk_in.add_argument("--keywords", default=None, help="Trigger keywords CSV")
    p_sk_in.add_argument("--system-prompt", default=None, help="Optional harness instruction injected on match")
    p_sk_in.add_argument("--disabled", action="store_true", help="Install in disabled state")

    p_sk_tg = sk_sub.add_parser("toggle", help="Enable, disable, or tune a Skill Cartridge")
    p_sk_tg.add_argument("skill_id", help="Skill cartridge ID")
    tg_grp = p_sk_tg.add_mutually_exclusive_group()
    tg_grp.add_argument("--enable", action="store_true", help="Enable cartridge")
    tg_grp.add_argument("--disable", action="store_true", help="Disable cartridge")
    p_sk_tg.add_argument("--scale", type=float, default=None, help="New scale in [0.0, 2.0]")
    p_sk_tg.add_argument("--priority", type=int, default=None, help="New priority in [0, 1000]")
    p_sk_tg.add_argument("--efforts", default="", help="New allowed efforts CSV")

    p_sk_rm = sk_sub.add_parser("remove", help="Remove a Skill Cartridge")
    p_sk_rm.add_argument("skill_id", help="Skill cartridge ID")

    p_sk_pv = sk_sub.add_parser("preview", help="Dry-run effort-isolated routing preview for a prompt")
    p_sk_pv.add_argument("--prompt", required=True, help="Sample user prompt")
    p_sk_pv.add_argument("--effort", default="high", choices=("off", "none", "low", "minimal", "medium", "high", "xhigh"))
    p_sk_pv.add_argument("--bucket", default="", help="Context bucket (auto-classified from --prompt when omitted)")
    p_sk_pv.add_argument("--backend-type", default="custom", choices=VALID_BACKEND_TYPES)

    # modelbank pack (.mbpack v1.0 Open Knowledge & Skill Cartridge Standard)
    p_pk = sub.add_parser(
        "pack",
        help="Build, audit, mount, query, ingest, and LSM-compact portable .mbpack v1.0 knowledge vaults",
    )
    p_pk.add_argument("--data-dir", default="./modelbank_data", help="ModelBank data directory (default: ./modelbank_data)")
    pk_sub = p_pk.add_subparsers(dest="pack_action")

    p_pk_ls = pk_sub.add_parser("list", help="List mounted .mbpack vaults")
    p_pk_ls.add_argument("--json", action="store_true", help="Emit JSON output")

    p_pk_bd = pk_sub.add_parser("build", help="Build a finalized, SHA-256 verified .mbpack from a folder")
    p_pk_bd.add_argument("--src", required=True, help="Source folder of .md/.txt/.py/.json/.jsonl files")
    p_pk_bd.add_argument("--out", required=True, help="Output .mbpack directory path")
    p_pk_bd.add_argument("--pack-id", required=True, help="Unique lowercase pack_id")
    p_pk_bd.add_argument("--name", default="", help="Human-readable pack name")
    p_pk_bd.add_argument("--domain", default="general", choices=VALID_DOMAINS)
    p_pk_bd.add_argument("--ttl-class", default="evergreen_1y", choices=VALID_TTL_CLASSES)
    p_pk_bd.add_argument("--trust-score", type=float, default=0.90)
    p_pk_bd.add_argument("--codec", default="zlib", choices=("zlib", "raw", "zstd"))

    p_pk_au = pk_sub.add_parser("audit", help="Verify SHA-256 tree, SQLite safety, MBSQ contract, and temporal stats")
    p_pk_au.add_argument("pack_dir", help="Path to .mbpack directory")
    p_pk_au.add_argument("--encoder-id", default="", help="Optional expected MBSQ encoder_id")

    p_pk_mt = pk_sub.add_parser("mount", help="Audit and mount a verified .mbpack into ModelBank")
    p_pk_mt.add_argument("pack_dir", help="Path to .mbpack directory")
    p_pk_mt.add_argument("--disabled", action="store_true", help="Mount in disabled state")

    p_pk_um = pk_sub.add_parser("unmount", help="Unmount a .mbpack by pack_id")
    p_pk_um.add_argument("pack_id", help="Mounted pack_id to unmount")

    p_pk_cp = pk_sub.add_parser("compact", help="Run SIGBUS-safe atomic LSM temporal compaction on a .mbpack")
    p_pk_cp.add_argument("pack_dir", help="Path to .mbpack directory (or mounted pack_id with --by-id)")
    p_pk_cp.add_argument("--by-id", action="store_true", help="Treat argument as a mounted pack_id")
    p_pk_cp.add_argument("--drop-all-expired", action="store_true", help="Drop all expired records (including monthly/evergreen)")

    p_pk_qr = pk_sub.add_parser("query", help="Query mounted .mbpack cluster shards with temporal decay + RRF")
    p_pk_qr.add_argument("text", help="Search query (supports EN + CJK bigrams)")
    p_pk_qr.add_argument("--top-k", type=int, default=5)
    p_pk_qr.add_argument("--domain", default="", help="Optional domain filter")
    p_pk_qr.add_argument("--include-expired", action="store_true")

    p_pk_ig = pk_sub.add_parser("ingest", help="Ingest a verified record into a managed .mbpack")
    p_pk_ig.add_argument("--pack-id", default="live_web_vault")
    p_pk_ig.add_argument("--title", required=True)
    p_pk_ig.add_argument("--body", required=True)
    p_pk_ig.add_argument("--domain", default="")
    p_pk_ig.add_argument("--ttl-class", default="")
    p_pk_ig.add_argument("--trust-score", type=float, default=0.85)
    p_pk_ig.add_argument("--source-url", default="")

    p_pk_ds = pk_sub.add_parser(
        "distill",
        help="Distill verified essence from an open-weight specialist model or JSONL trajectories into a portable .mbpack",
    )
    p_pk_ds.add_argument("--src", required=True, help="Source .jsonl of prompts or verified teacher trajectories")
    p_pk_ds.add_argument("--out", required=True, help="Output .mbpack directory path")
    p_pk_ds.add_argument("--pack-id", required=True, help="Unique lowercase pack_id")
    p_pk_ds.add_argument("--name", default="", help="Human-readable pack name")
    p_pk_ds.add_argument("--domain", default="code_swe", choices=VALID_DOMAINS)
    p_pk_ds.add_argument("--ttl-class", default="evergreen_1y", choices=VALID_TTL_CLASSES)
    p_pk_ds.add_argument("--teacher-model", default="open-specialist-corpus", help="Open-weight teacher model identifier")
    p_pk_ds.add_argument("--teacher-endpoint", default="", help="Optional OpenAI-compatible teacher base URL")
    p_pk_ds.add_argument("--teacher-api-key", default="", help="Optional API key for teacher endpoint")
    p_pk_ds.add_argument("--no-verify-python", action="store_true", help="Skip Python AST/execution verification")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "version":
        print(f"ModelBank Engine v{__version__}")
        return 0

    if args.command == "desktop":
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

    if args.command == "run":
        from .hardware import format_shell_command

        plan = build_hardware_plan(
            detect_hardware(),
            backend_port=args.backend_port,
            model_path=args.model_path,
            mmproj_path=args.mmproj_path,
        )
        chosen = plan.recommended_tier
        if args.tier and args.tier != "auto":
            matched = [t for t in plan.all_tiers if t.tier_id == args.tier]
            if not matched:
                print(f"[ModelBank] Unknown --tier {args.tier!r}. Available: {[t.tier_id for t in plan.all_tiers]}", file=sys.stderr)
                return 2
            chosen = matched[0]
        else:
            # Mirror ManagedRuntimeManager auto selection (extension + installed binary fallback) for accurate --dry-run output
            fit_rank = {"optimal": 0, "good": 1, "tight": 2, "incompatible": 9}
            eng_bin = {"llama.cpp": "llama-server", "strata": "strata", "vllm": "vllm"}
            pref_eng = ""
            if args.model_path:
                low_mp = args.model_path.lower()
                if low_mp.endswith(".gguf"):
                    pref_eng = "llama.cpp"
                elif low_mp.endswith(".strata"):
                    pref_eng = "strata"
            if pref_eng and chosen.engine != pref_eng:
                cands = [t for t in plan.all_tiers if t.engine == pref_eng and t.fit != "incompatible"]
                if cands:
                    cands.sort(key=lambda t: (fit_rank.get(t.fit, 5), -t.min_vram_gb))
                    chosen = cands[0]
            if eng_bin.get(chosen.engine, "") not in plan.profile.installed_runtimes:
                runnable = [
                    t for t in plan.all_tiers
                    if t.fit != "incompatible"
                    and (not pref_eng or t.engine == pref_eng)
                    and eng_bin.get(t.engine, "") in plan.profile.installed_runtimes
                ]
                if runnable:
                    runnable.sort(key=lambda t: (fit_rank.get(t.fit, 5), -t.min_vram_gb))
                    chosen = runnable[0]

        preview_argv = list(chosen.command_argv)
        preview_ctx = chosen.context_length
        if args.context is not None:
            preview_ctx = max(2048, min(1048576, int(args.context)))
            flag = "-c" if chosen.engine == "llama.cpp" else ("--context" if chosen.engine == "strata" else "--max-model-len")
            if flag in preview_argv and preview_argv.index(flag) + 1 < len(preview_argv):
                preview_argv[preview_argv.index(flag) + 1] = str(preview_ctx)
            else:
                preview_argv.extend([flag, str(preview_ctx)])

        print(f"ModelBank One-Click Auto-Tuner (v{__version__})")
        print(f"  Hardware : {plan.headline}")
        print(f"  Selected : {chosen.label} ({chosen.estimated_tok_s}, ctx={preview_ctx})")
        print(f"  MoE Mode : {chosen.moe_offload_mode}" + (f" ({chosen.moe_offload_regex})" if chosen.moe_offload_regex else ""))
        print(f"  Command  : {format_shell_command(preview_argv, chosen.env_vars, os_name=plan.profile.os_name)}")
        if args.dry_run:
            return 0
        mgr = ManagedRuntimeManager()
        backend_url = None
        backend_type = None
        try:
            rt = mgr.start(
                tier_id=args.tier if args.tier else "auto",
                preferred_port=args.backend_port,
                model_path=args.model_path,
                mmproj_path=args.mmproj_path,
                context_length=args.context,
            )
            backend_url = rt["backend_url"]
            backend_type = rt["backend_type"]
            print(f"[ModelBank] Launched local {rt['tier_id']} (PID {rt['pid']}) -> {backend_url}")
        except FileNotFoundError as exc:
            print(f"[ModelBank] {exc}")
            print("[ModelBank] Opening ModelBank Studio anyway so you can copy the tuned command or connect a remote backend.")
        except (ValueError, RuntimeError) as exc:
            print(f"[ModelBank] Launch error: {exc}", file=sys.stderr)
            return 2
        try:
            return launch_desktop(
                host=DEFAULT_DESKTOP_HOST,
                port=args.port,
                max_port=DEFAULT_DESKTOP_MAX_PORT,
                open_browser=not args.no_browser,
                backend_url=backend_url,
                backend_type=backend_type,
                notification_mode=args.mode,
                collaboration_mode=args.collaboration_mode,
                allow_reuse=(backend_url is None),
            )
        finally:
            mgr.stop(timeout_s=4.0)

    if args.command == "doctor":
        return run_doctor(
            data_dir=args.data_dir,
            ramdisk_dir=args.ramdisk_dir,
            as_json=bool(args.json),
        )

    if args.command == "skills":
        act = args.skills_action or "list"
        try:
            hub = SkillCartridgeHub(args.data_dir)
            if act == "list":
                data = hub.list_cartridges()
                if getattr(args, "json", False):
                    _print_utf8(json.dumps(data, indent=2, ensure_ascii=False))
                else:
                    _print_utf8(f"ModelBank Skill Cartridge Hub (v{data['registry_version']}, {data['enabled']}/{data['total']} enabled)")
                    _print_utf8("-" * 72)
                    for c in data["cartridges"]:
                        st = "ON " if c["enabled"] else "OFF"
                        iso = "xhigh-ISOLATED" if c["isolates_xhigh"] else "ALL-EFFORTS"
                        _print_utf8(f"  [{st}] {c['skill_id']:22s} | {c['adapter_format']:9s} | scale={c['scale']:.2f} | {iso} | {c['name']}")
                return 0
            if act == "install":
                payload: Dict[str, Any] = {}
                if args.manifest:
                    payload["manifest_path"] = args.manifest
                if args.skill_id is not None:
                    payload["skill_id"] = args.skill_id
                if args.name is not None:
                    payload["name"] = args.name
                if args.adapter_format is not None:
                    payload["adapter_format"] = args.adapter_format
                elif not args.manifest:
                    payload["adapter_format"] = "harness"
                if args.adapter_path is not None:
                    payload["adapter_path"] = args.adapter_path
                if args.vllm_lora_name is not None:
                    payload["vllm_lora_name"] = args.vllm_lora_name
                if args.llamacpp_lora_id is not None:
                    payload["llamacpp_lora_id"] = args.llamacpp_lora_id
                if args.scale is not None:
                    payload["scale"] = args.scale
                if args.priority is not None:
                    payload["priority"] = args.priority
                if args.efforts is not None:
                    payload["allowed_efforts"] = [x.strip() for x in args.efforts.split(",") if x.strip()]
                if args.buckets is not None:
                    payload["trigger_buckets"] = [x.strip() for x in args.buckets.split(",") if x.strip()]
                if args.keywords is not None:
                    payload["trigger_keywords"] = [x.strip() for x in args.keywords.split(",") if x.strip()]
                if args.system_prompt is not None:
                    payload["system_prompt"] = args.system_prompt
                if args.disabled:
                    payload["enabled"] = False
                elif not args.manifest:
                    payload["enabled"] = True
                cart = hub.install(payload, replace=True, allow_external_manifest=True)
                _print_utf8(json.dumps(cart.to_dict(), indent=2, ensure_ascii=False))
                return 0
            if act == "toggle":
                en = True if args.enable else (False if args.disable else None)
                effs = [x.strip() for x in args.efforts.split(",") if x.strip()] if args.efforts else None
                if en is None and args.scale is None and args.priority is None and effs is None:
                    # Bare `modelbank skills toggle <id>` flips enabled state cleanly
                    cur = [c for c in hub.list_cartridges()["cartridges"] if c["skill_id"] == args.skill_id]
                    if not cur:
                        raise KeyError(f"Skill cartridge not found: {args.skill_id}")
                    en = not bool(cur[0]["enabled"])
                cart = hub.toggle(
                    args.skill_id,
                    enabled=en,
                    scale=args.scale,
                    priority=args.priority,
                    allowed_efforts=effs,
                )
                _print_utf8(json.dumps(cart.to_dict(), indent=2, ensure_ascii=False))
                return 0
            if act == "remove":
                ok = hub.remove(args.skill_id)
                if not ok:
                    print(f"[ModelBank] Skill cartridge not found: {args.skill_id}", file=sys.stderr)
                    return 1
                _print_utf8(json.dumps({"status": "ok", "removed": args.skill_id}, ensure_ascii=False))
                return 0
            if act == "preview":
                bucket_s = args.bucket.strip() if args.bucket else AdaptiveBanditRouter.classify_context(args.prompt)
                prof_s = classify_task_profile(args.prompt)
                dec = hub.route(
                    prompt=args.prompt,
                    effort=args.effort,
                    context_bucket=bucket_s,
                    task_profile=prof_s,
                    backend_type=args.backend_type,
                    record_stats=False,
                )
                _print_utf8(json.dumps({
                    "decision": dec.to_meta(),
                    "applied_llamacpp_lora": dec.applied_llamacpp_lora,
                    "has_system_prompt": bool(dec.applied_system_prompt),
                }, indent=2, ensure_ascii=False))
                return 0
        except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
            print(f"[ModelBank] Skill error: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.command == "pack":
        act = args.pack_action or "list"
        try:
            if act == "build":
                m = build_mbpack_from_folder(
                    src_dir=args.src,
                    out_dir=args.out,
                    pack_id=args.pack_id,
                    name=args.name,
                    domain=args.domain,
                    ttl_class=args.ttl_class,
                    trust_score=args.trust_score,
                    codec=args.codec,
                )
                _print_utf8(json.dumps(m.to_dict(), indent=2, ensure_ascii=False))
                return 0
            if act == "audit":
                rep = audit_mbpack(args.pack_dir, expected_encoder_id=args.encoder_id or None)
                _print_utf8(json.dumps(rep, indent=2, ensure_ascii=False))
                return 0 if rep.get("ok") else 1
            if act == "distill":
                manifest, stats = distill_jsonl_to_mbpack(
                    src_jsonl=args.src,
                    out_dir=args.out,
                    pack_id=args.pack_id,
                    name=args.name,
                    domain=args.domain,
                    ttl_class=args.ttl_class,
                    teacher_model=args.teacher_model,
                    teacher_endpoint=args.teacher_endpoint,
                    teacher_api_key=args.teacher_api_key,
                    verify_python=not bool(args.no_verify_python),
                )
                _print_utf8(json.dumps({"manifest": manifest.to_dict(), "stats": stats.to_dict()}, indent=2, ensure_ascii=False))
                return 0
            reg = MBPackRegistry(args.data_dir)
            try:
                if act == "list":
                    data = reg.list_packs()
                    if getattr(args, "json", False):
                        _print_utf8(json.dumps(data, indent=2, ensure_ascii=False))
                    else:
                        _print_utf8(f"ModelBank .mbpack v{data['spec_version']} Vaults ({data['enabled']}/{data['total']} enabled)")
                        _print_utf8("-" * 72)
                        for p in data["packs"]:
                            st = "ON " if p["enabled"] else "OFF"
                            _print_utf8(
                                f"  [{st}] {p['pack_id']:22s} | {p['domain']:12s} | recs={p['active_count']}/{p['record_count']} | shard={p['shard_id']}/{p['shard_count']} | {p['name']}"
                            )
                    return 0
                if act == "mount":
                    rep = reg.mount(args.pack_dir, enabled=not args.disabled)
                    _print_utf8(json.dumps(rep, indent=2, ensure_ascii=False))
                    return 0
                if act == "unmount":
                    ok = reg.unmount(args.pack_id)
                    if not ok:
                        print(f"[ModelBank] MBPack not mounted: {args.pack_id}", file=sys.stderr)
                        return 1
                    _print_utf8(json.dumps({"status": "ok", "unmounted": args.pack_id}, ensure_ascii=False))
                    return 0
                if act == "compact":
                    if args.by_id:
                        rep = reg.compact_pack(args.pack_dir, drop_all_expired=bool(args.drop_all_expired))
                    else:
                        rep = compact_mbpack(args.pack_dir, drop_all_expired=bool(args.drop_all_expired))
                    _print_utf8(json.dumps(rep, indent=2, ensure_ascii=False))
                    return 0
                if act == "query":
                    qres = reg.query(
                        args.text,
                        top_k=args.top_k,
                        domain=args.domain or None,
                        include_expired=bool(args.include_expired),
                    )
                    _print_utf8(json.dumps(qres.to_dict(), indent=2, ensure_ascii=False))
                    return 0
                if act == "ingest":
                    rec = MBPackRecord(
                        title=args.title,
                        body=args.body,
                        domain=args.domain,
                        ttl_class=args.ttl_class,
                        trust_score=args.trust_score,
                        source_url=args.source_url,
                    )
                    rep = reg.ingest_records(args.pack_id, [rec])
                    _print_utf8(json.dumps(rep, indent=2, ensure_ascii=False))
                    return 0
            finally:
                reg.close()
        except (ValueError, KeyError, FileNotFoundError, TypeError, OSError) as exc:
            print(f"[ModelBank] Pack error: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.command == "capsule-export":
        cfg = ModelBankConfig(data_dir=args.data_dir)
        store = DiskEvolveStore(db_path=cfg.db_path)
        try:
            manifest = store.export_capsule(
                capsule_path=args.out,
                base_model_fingerprint=args.base_fingerprint,
            )
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
            return 0
        finally:
            store.close()

    if args.command == "capsule-import":
        cfg = ModelBankConfig(data_dir=args.data_dir)
        store = DiskEvolveStore(db_path=cfg.db_path)
        try:
            result = store.import_capsule(
                capsule_path=args.capsule,
                new_base_model_fingerprint=args.new_base_fingerprint,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        finally:
            store.close()

    if args.command == "serve":
        cfg = ModelBankConfig.load(args.config) if args.config else ModelBankConfig()
        if args.host is not None:
            cfg.host = args.host
        if args.port is not None:
            cfg.port = args.port
        if args.backend is not None:
            cfg.backend_base_url = args.backend.rstrip("/")
        if args.backend_type is not None:
            cfg.backend_type = args.backend_type
        if args.backend_model is not None:
            cfg.backend_model = args.backend_model
        if args.data_dir is not None:
            cfg.data_dir = args.data_dir
        if args.ramdisk_dir is not None:
            cfg.ramdisk_dir = args.ramdisk_dir
        if args.max_ram_cache_mb is not None:
            cfg.max_ram_cache_mb = args.max_ram_cache_mb
        if args.mode is not None:
            cfg.notification_mode = args.mode
        if args.collaboration_mode is not None:
            cfg.collaboration_mode = args.collaboration_mode
        cfg.__post_init__()
        asyncio.run(run_server(cfg))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
