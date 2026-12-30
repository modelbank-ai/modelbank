#!/usr/bin/env python3
"""PyInstaller GUI entrypoint for standalone ModelBank.app / ModelBank.exe bundles."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from modelbank.cli import main as cli_main
from modelbank.desktop import ensure_safe_stdio, main as desktop_main


def _entry() -> int:
    ensure_safe_stdio()
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    raw_arg0 = sys.argv[0] if sys.argv else ""
    raw_name = Path(raw_arg0).name if raw_arg0 else ""
    in_app_bundle = ".app/Contents/MacOS/" in raw_arg0.replace("\\", "/")
    if (
        os.environ.get("MODELBANK_CLI_MODE") == "1"
        or (not in_app_bundle and raw_name == "modelbank")
        or raw_name.lower() == "modelbank.exe"
    ):
        return cli_main(args)
    if args and args[0] in ("--version", "-V"):
        return cli_main(["version"])
    if args and args[0] in (
        "--help", "-h", "version", "doctor", "run", "serve", "skills", "capsule-export", "capsule-import", "desktop"
    ):
        return cli_main(args)
    return desktop_main(args)


if __name__ == "__main__":
    raise SystemExit(_entry())
