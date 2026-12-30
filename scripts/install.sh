#!/usr/bin/env bash
set -euo pipefail

# ModelBank one-line installer for macOS & Linux
# Usage: curl -fsSL https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.sh | bash

REPO="modelbank-ai/modelbank"
INSTALL_DIR="${MODELBANK_INSTALL_DIR:-$HOME/.local/bin}"
REQUESTED_TAG="${MODELBANK_VERSION:-latest}"

log() {
  printf '[ModelBank] %s\n' "$*"
}

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    printf '[ModelBank] ERROR: required command not found: %s\n' "$1" >&2
    exit 1
  }
}

need_cmd curl
need_cmd tar

OS="$(uname -s)"
ARCH="$(uname -m)"

case "${OS}" in
  Darwin) PLATFORM="macos" ;;
  Linux)  PLATFORM="linux" ;;
  *)
    log "Unsupported OS '${OS}'. Download the universal wheel from: https://github.com/${REPO}/releases/latest"
    exit 1
    ;;
esac

case "${ARCH}" in
  x86_64|amd64) ARCH_NORM="x64" ;;
  arm64|aarch64) ARCH_NORM="arm64" ;;
  *)
    log "No prebuilt binary for arch '${ARCH}'; falling back to Python wheel."
    ARCH_NORM="wheel"
    ;;
esac

if [ "${REQUESTED_TAG}" = "latest" ]; then
  TAG="$(curl -fsSL "https://api.github.com/repos/${REPO}/releases/latest" | grep -m1 '"tag_name"' | sed -E 's/.*"([^"]+)".*/\1/')"
else
  case "${REQUESTED_TAG}" in
    v*) TAG="${REQUESTED_TAG}" ;;
    *)  TAG="v${REQUESTED_TAG}" ;;
  esac
fi

if [ -z "${TAG}" ]; then
  log "ERROR: Unable to determine latest release tag from GitHub."
  exit 1
fi

VER="${TAG#v}"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

mkdir -p "${INSTALL_DIR}"

if [ "${PLATFORM}" = "macos" ] && [ "${ARCH_NORM}" = "arm64" ]; then
  ASSET="ModelBank-${TAG}-macos-arm64.zip"
  URL="https://github.com/${REPO}/releases/download/${TAG}/${ASSET}"
  log "Downloading ${ASSET}..."
  if curl -fsSL "${URL}" -o "${TMP_DIR}/${ASSET}"; then
    /usr/bin/ditto -x -k "${TMP_DIR}/${ASSET}" "${TMP_DIR}"
    DEST_APP="/Applications/ModelBank.app"
    if [ ! -w "/Applications" ]; then
      DEST_APP="${HOME}/Applications/ModelBank.app"
      mkdir -p "${HOME}/Applications"
    fi
    rm -rf "${DEST_APP}"
    mv "${TMP_DIR}/ModelBank.app" "${DEST_APP}"
    cat > "${INSTALL_DIR}/modelbank" <<EOF
#!/usr/bin/env bash
MODELBANK_CLI_MODE=1 exec "${DEST_APP}/Contents/MacOS/ModelBank" "\$@"
EOF
    chmod 0755 "${INSTALL_DIR}/modelbank"
    log "Installed ${DEST_APP} and CLI wrapper ${INSTALL_DIR}/modelbank"
    log "Launch with: open -a ModelBank   (or: modelbank doctor)"
    exit 0
  fi
fi

if [ "${PLATFORM}" = "linux" ] && [ "${ARCH_NORM}" = "x64" ]; then
  ASSET="ModelBank-${TAG}-linux-x64.tar.gz"
  URL="https://github.com/${REPO}/releases/download/${TAG}/${ASSET}"
  log "Downloading ${ASSET}..."
  if curl -fsSL "${URL}" -o "${TMP_DIR}/${ASSET}"; then
    tar -xzf "${TMP_DIR}/${ASSET}" -C "${TMP_DIR}"
    BIN_SRC="$(find "${TMP_DIR}" -maxdepth 2 -type f -name modelbank | head -n1)"
    if [ -n "${BIN_SRC}" ]; then
      install -m 0755 "${BIN_SRC}" "${INSTALL_DIR}/modelbank"
      log "Installed ${INSTALL_DIR}/modelbank"
      log "Make sure ${INSTALL_DIR} is in your PATH. Run: modelbank doctor"
      exit 0
    fi
  fi
fi

# Fallback: universal zero-dependency Python wheel (zero-pip PEP 668 safe)
WHEEL="modelbank-${VER}-py3-none-any.whl"
WHEEL_URL="https://github.com/${REPO}/releases/download/${TAG}/${WHEEL}"
log "Falling back to universal wheel ${WHEEL} (zero-pip PEP 668 safe)..."
need_cmd python3
curl -fsSL "${WHEEL_URL}" -o "${TMP_DIR}/${WHEEL}"
SITE_DIR="${HOME}/.local/share/modelbank/site-packages"
rm -rf "${SITE_DIR}"
mkdir -p "${SITE_DIR}" "${INSTALL_DIR}"
python3 -m zipfile -e "${TMP_DIR}/${WHEEL}" "${SITE_DIR}"
cat > "${INSTALL_DIR}/modelbank" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${SITE_DIR}\${PYTHONPATH:+:\${PYTHONPATH}}"
exec python3 -m modelbank.cli "\$@"
EOF
chmod 0755 "${INSTALL_DIR}/modelbank"
log "Installed ModelBank ${TAG} into ${SITE_DIR} (wrapper: ${INSTALL_DIR}/modelbank)"
log "Run: modelbank doctor   or   modelbank desktop"
