#!/usr/bin/env python3
"""PyInstaller GUI entrypoint for standalone ModelBank.app / ModelBank.exe bundles."""

from __future__ import annotations

import sys

from modelbank.cli import main as cli_main
from modelbank.desktop import ensure_safe_stdio, main as desktop_main


def _entry() -> int:
    ensure_safe_stdio()
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    if args and args[0] in ("--version", "-V"):
        return cli_main(["version"])
    if args and args[0] in ("version", "doctor", "serve", "capsule-export", "capsule-import", "desktop"):
        return cli_main(args)
    return desktop_main(args)


if __name__ == "__main__":
    raise SystemExit(_entry())
