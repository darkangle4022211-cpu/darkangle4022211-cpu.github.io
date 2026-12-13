#!/usr/bin/env bash
set -euo pipefail

REPO="darkangle4022211-cpu/hyperdrain-releases"
API_LATEST_URL="https://api.github.com/repos/${REPO}/releases/latest"

ARCH="$(uname -m)"
if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
  echo "HyperDrain Linux AppImage currently supports x86_64/amd64 only (detected: $ARCH)." >&2
  exit 1
fi

for cmd in curl python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Required tool '$cmd' not found. Please install $cmd and re-run." >&2
    exit 1
  fi
done

TMP_DIR="$(mktemp -d -t hyperdrain-install-XXXXXX)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "Resolving latest HyperDrain AppImage release..."
API_FILE="$TMP_DIR/release.json"
curl -fsSL -H "Accept: application/vnd.github+json" "$API_LATEST_URL" -o "$API_FILE"

read -r VERSION DOWNLOAD_URL < <(
  python3 - "$API_FILE" <<'PY'
import json, sys
rel = json.load(open(sys.argv[1]))
assets = rel.get("assets", [])
picked = next((a for a in assets if str(a.get("name", "")).lower().endswith(".appimage")), None)
ver = str(rel.get("tag_name", "")).lstrip("v")
print(ver, picked.get("browser_download_url", "") if picked else "")
PY
)

if [ -z "$DOWNLOAD_URL" ]; then
  echo "Could not resolve an AppImage release from $REPO." >&2
  exit 1
fi

APPS_INSTALL_DIR="$HOME/Applications"
APPIMAGE_DEST="$APPS_INSTALL_DIR/HyperDrain.AppImage"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"

mkdir -p "$APPS_INSTALL_DIR" "$BIN_DIR" "$APPS_DIR"
pkill -x 'hyperdrain-engine' 2>/dev/null || true

echo "Downloading HyperDrain ${VERSION:-latest} AppImage..."
curl -fL --progress-bar "$DOWNLOAD_URL" -o "$TMP_DIR/HyperDrain.AppImage"
mv -f "$TMP_DIR/HyperDrain.AppImage" "$APPIMAGE_DEST"
chmod 755 "$APPIMAGE_DEST"

cat > "$BIN_DIR/hyperdrain" <<EOF
#!/usr/bin/env bash
exec "$APPIMAGE_DEST" --no-sandbox "\$@"
EOF
chmod 755 "$BIN_DIR/hyperdrain"

cat > "$APPS_DIR/hyperdrain.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HyperDrain
Comment=32-Stream High-Speed Downloader & Media Hub
Exec="$APPIMAGE_DEST" --no-sandbox %U
Terminal=false
Categories=Network;FileTransfer;AudioVideo;
StartupWMClass=hyperdrain
MimeType=x-scheme-handler/hyperdrain;
EOF
chmod 644 "$APPS_DIR/hyperdrain.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo ""
echo "HyperDrain ${VERSION:-latest} AppImage installed!"
echo "  • AppImage: $APPIMAGE_DEST"
echo "  • CLI:      $BIN_DIR/hyperdrain"
