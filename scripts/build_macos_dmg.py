#!/usr/bin/env python3
"""Build a clickable macOS ModelBank.app bundle and drag-to-Applications .dmg image.

Supports two modes:
- --app-dir <path>: Wrap an existing PyInstaller-built ModelBank.app into a .dmg.
- (default): Build a zero-dependency launcher ModelBank.app directly from this repo
  (copies modelbank/, assets/, ModelBank.icns, Info.plist, and a POSIX launcher script)
  and package it into ModelBank-v<VERSION>-macos.dmg via `hdiutil`.
"""

from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _read_version() -> str:
    init_file = REPO_ROOT / "modelbank" / "__init__.py"
    for line in init_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "1.0.3"


def build_app_bundle(out_app: Path, version: str) -> Path:
    """Create a self-contained pure-Python ModelBank.app bundle (no external deps)."""
    if out_app.exists():
        shutil.rmtree(out_app)

    contents = out_app / "Contents"
    macos_dir = contents / "MacOS"
    resources_dir = contents / "Resources"
    app_pkg_dir = resources_dir / "app"

    macos_dir.mkdir(parents=True, exist_ok=True)
    app_pkg_dir.mkdir(parents=True, exist_ok=True)

    # Copy Python package and theme assets
    shutil.copytree(
        REPO_ROOT / "modelbank",
        app_pkg_dir / "modelbank",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    (app_pkg_dir / "assets").mkdir(parents=True, exist_ok=True)
    theme_css = REPO_ROOT / "assets" / "modelbank_theme.css"
    if theme_css.is_file():
        shutil.copy2(theme_css, app_pkg_dir / "assets" / "modelbank_theme.css")

    icns_src = REPO_ROOT / "assets" / "icons" / "ModelBank.icns"
    if icns_src.is_file():
        shutil.copy2(icns_src, resources_dir / "ModelBank.icns")

    info_plist = {
        "CFBundleName": "ModelBank",
        "CFBundleDisplayName": "ModelBank",
        "CFBundleIdentifier": "ai.modelbank.studio",
        "CFBundleVersion": version,
        "CFBundleShortVersionString": version,
        "CFBundlePackageType": "APPL",
        "CFBundleSignature": "MBNK",
        "CFBundleExecutable": "ModelBank",
        "CFBundleIconFile": "ModelBank",
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
        "NSSupportsAutomaticGraphicsSwitching": True,
        "LSApplicationCategoryType": "public.app-category.developer-tools",
    }
    with open(contents / "Info.plist", "wb") as fh:
        plistlib.dump(info_plist, fh)

    launcher = macos_dir / "ModelBank"
    launcher.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
CONTENTS_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_ROOT="${CONTENTS_DIR}/Resources/app"
LOG_DIR="${HOME}/.modelbank"
mkdir -p "${LOG_DIR}"
export PYTHONPATH="${APP_ROOT}${PYTHONPATH:+:${PYTHONPATH}}"

PYTHON_BIN=""
for cand in "$(command -v python3 || true)" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if [ -n "${cand}" ] && [ -x "${cand}" ]; then
    if "${cand}" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
      PYTHON_BIN="${cand}"
      break
    fi
  fi
done

if [ -z "${PYTHON_BIN}" ]; then
  osascript -e 'display dialog "ModelBank requires Python 3.9+ to run from this bundle. Install Python 3 or download the standalone release DMG." buttons {"OK"} default button 1 with icon stop' || true
  exit 1
fi

if [ "$(basename "$0")" = "modelbank" ]; then
  exec "${PYTHON_BIN}" -m modelbank.cli "$@"
fi

case "${1:-}" in
  --version|-V)
    exec "${PYTHON_BIN}" -m modelbank.cli version
    ;;
  version|doctor|run|serve|skills|capsule-export|capsule-import|desktop|--help|-h)
    exec "${PYTHON_BIN}" -m modelbank.cli "$@"
    ;;
esac

if [ ! -t 1 ]; then
  exec "${PYTHON_BIN}" -m modelbank.desktop "$@" >>"${LOG_DIR}/desktop.log" 2>&1
else
  exec "${PYTHON_BIN}" -m modelbank.desktop "$@"
fi
""",
        encoding="utf-8",
    )
    mode = os.stat(launcher).st_mode
    os.chmod(launcher, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return out_app


def build_dmg(app_bundle: Path, out_dmg: Path, volname: str) -> Path:
    """Create a compressed UDZO macOS DMG containing ModelBank.app and /Applications symlink."""
    if shutil.which("hdiutil") is None:
        raise RuntimeError("hdiutil is required to build macOS .dmg images")

    out_dmg.parent.mkdir(parents=True, exist_ok=True)
    if out_dmg.exists():
        out_dmg.unlink()

    with tempfile.TemporaryDirectory(prefix="modelbank_dmg_stage_") as td:
        stage = Path(td)
        staged_app = stage / app_bundle.name
        shutil.copytree(app_bundle, staged_app, symlinks=True)
        os.symlink("/Applications", stage / "Applications")

        subprocess.run(
            [
                "hdiutil",
                "create",
                "-volname",
                volname,
                "-srcfolder",
                str(stage),
                "-ov",
                "-format",
                "UDZO",
                "-fs",
                "HFS+",
                str(out_dmg),
            ],
            check=True,
        )
    return out_dmg


def main() -> int:
    ap = argparse.ArgumentParser(description="Build macOS ModelBank.app + .dmg installer")
    ap.add_argument("--version", default="", help="Override version string (default: modelbank.__version__)")
    ap.add_argument("--out-dir", default="", help="Output directory for ModelBank.app and .dmg")
    ap.add_argument("--dmg-name", default="", help="Explicit .dmg filename")
    ap.add_argument("--app-dir", default="", help="Optional pre-built ModelBank.app path (e.g. from PyInstaller)")
    ap.add_argument("--verify", action="store_true", help="Run hdiutil verify on the created .dmg")
    args = ap.parse_args()

    version = (args.version or _read_version()).lstrip("v")
    out_dir = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "dist")
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.app_dir:
        app_path = Path(args.app_dir).resolve()
        if not app_path.is_dir():
            print(f"ERROR: --app-dir not found: {app_path}", file=sys.stderr)
            return 1
    else:
        app_path = out_dir / "ModelBank.app"
        build_app_bundle(app_path, version=version)
        print(f"Built app bundle: {app_path}")

    dmg_filename = args.dmg_name or f"ModelBank-v{version}-macos.dmg"
    dmg_path = out_dir / dmg_filename
    build_dmg(app_path, dmg_path, volname=f"ModelBank v{version}")
    print(f"Built DMG: {dmg_path} ({dmg_path.stat().st_size} bytes)")

    if args.verify:
        subprocess.run(["hdiutil", "verify", str(dmg_path)], check=True)
        print(f"Verified DMG: {dmg_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
