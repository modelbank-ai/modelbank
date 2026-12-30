#!/usr/bin/env python3
"""PyInstaller console CLI entrypoint using absolute imports."""

from __future__ import annotations

from modelbank.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
