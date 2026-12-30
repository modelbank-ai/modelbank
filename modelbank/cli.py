"""Zero-dependency CLI entrypoint for ModelBank (`python3 -m modelbank ...` or `modelbank ...`)."""

from __future__ import annotations

import argparse
import asyncio
import json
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
from .ram_cache import probe_ramdisk_availability
from .server import __version__, run_server
from .storage import DiskEvolveStore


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
            if target_dir.exists()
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

    print(f"ModelBank Engine v{__version__} Environment Doctor")
    print("=" * 58)
    print(f"  Python Runtime   : {py_ver} ({'OK >= 3.9' if py_ok else 'UNSUPPORTED < 3.9'})")
    print(f"  Dependencies     : Pure Python stdlib (0 third-party packages)")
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
    print("=" * 58)
    return 0 if py_ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modelbank",
        description="ModelBank Engine v1.0.2 — Zero-Dependency, Crash-Proof, 4-Tier Self-Evolving Serving Engine",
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
        help="Default model identifier (default: ModelBank/ModelBank-MB1-Ultra)",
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

    if args.command == "doctor":
        return run_doctor(
            data_dir=args.data_dir,
            ramdisk_dir=args.ramdisk_dir,
            as_json=bool(args.json),
        )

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
