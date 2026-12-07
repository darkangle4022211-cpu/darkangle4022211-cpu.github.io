#!/usr/bin/env bash
set -euo pipefail

REPO="darkangle4022211-cpu/hyperdrain-releases"
RAW_MANIFEST_URL="https://raw.githubusercontent.com/${REPO}/main/update.json"
API_LATEST_URL="https://api.github.com/repos/${REPO}/releases/latest"

ARCH="$(uname -m)"
if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
  echo "HyperDrain Linux installer currently supports x86_64/amd64 only (detected: $ARCH)." >&2
  exit 1
fi

for cmd in curl python3 tar; do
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

MODE="tar"
if [ "$(id -u)" -eq 0 ] && command -v dpkg >/dev/null 2>&1; then
  MODE="deb"
fi

echo "Resolving latest HyperDrain installer metadata..."
MANIFEST_FILE="$TMP_DIR/update.json"
API_FILE="$TMP_DIR/release.json"

DOWNLOAD_URL=""
EXPECTED_SHA=""
VERSION=""

if curl -fsSL -H "Accept: application/json" "$RAW_MANIFEST_URL" -o "$MANIFEST_FILE" 2>/dev/null; then
  read -r VERSION DOWNLOAD_URL EXPECTED_SHA < <(
    python3 - "$MANIFEST_FILE" "$MODE" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
mode = sys.argv[2]
plats = data.get("platforms", {})
key = "linux-deb-x64" if mode == "deb" else "linux-tar-x64"
p = plats.get(key) or plats.get("linux-tar-x64") or plats.get("linux-deb-x64") or {}
print(data.get("version", ""), p.get("url", ""), p.get("sha256", ""))
PY
  )
fi

if [ -z "$DOWNLOAD_URL" ] && curl -fsSL -H "Accept: application/vnd.github+json" "$API_LATEST_URL" -o "$API_FILE" 2>/dev/null; then
  read -r VERSION DOWNLOAD_URL < <(
    python3 - "$API_FILE" "$MODE" <<'PY'
import json, sys
rel = json.load(open(sys.argv[1]))
mode = sys.argv[2]
assets = rel.get("assets", [])
suffix = ".deb" if mode == "deb" else ".tar.gz"
picked = next((a for a in assets if a.get("name", "").endswith(suffix)), None)
if not picked:
    picked = next((a for a in assets if a.get("name", "").endswith((".tar.gz", ".deb"))), None)
ver = str(rel.get("tag_name", "")).lstrip("v")
print(ver, picked.get("browser_download_url", "") if picked else "")
PY
  )
fi

if [ -z "$DOWNLOAD_URL" ]; then
  echo "Could not resolve an installer package from $REPO." >&2
  exit 1
fi

echo "Installing HyperDrain ${VERSION:-latest} (${MODE} package)..."
PKG_FILE="$TMP_DIR/hyperdrain-pkg"
curl -fL --progress-bar "$DOWNLOAD_URL" -o "$PKG_FILE"

if [ -n "$EXPECTED_SHA" ] && command -v sha256sum >/dev/null 2>&1; then
  ACTUAL_SHA="$(sha256sum "$PKG_FILE" | awk '{print $1}')"
  if [ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]; then
    echo "SHA-256 verification failed!" >&2
    echo "Expected: $EXPECTED_SHA" >&2
    echo "Actual:   $ACTUAL_SHA" >&2
    exit 1
  fi
  echo "SHA-256 checksum verified."
fi

if [ "$MODE" = "deb" ] && echo "$DOWNLOAD_URL" | grep -q '\.deb$'; then
  mv "$PKG_FILE" "$TMP_DIR/hyperdrain.deb"
  dpkg -i "$TMP_DIR/hyperdrain.deb" || apt-get install -f -y
  echo "HyperDrain ${VERSION:-latest} installed system-wide in /opt/HyperDrain."
  exit 0
fi

# User-space clean installation (no standalone AppImage left behind, no sudo needed)
INSTALL_DIR="$HOME/.local/opt/hyperdrain"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/512x512/apps"
AUTOSTART_DIR="$HOME/.config/autostart"

pkill -x 'hyperdrain-engine' 2>/dev/null || true

STAGE_DIR="$TMP_DIR/stage"
mkdir -p "$STAGE_DIR"
tar -xzf "$PKG_FILE" -C "$STAGE_DIR"

rm -rf "$INSTALL_DIR.old" 2>/dev/null || true
if [ -d "$INSTALL_DIR" ]; then
  mv "$INSTALL_DIR" "$INSTALL_DIR.old"
fi
mkdir -p "$(dirname "$INSTALL_DIR")"
mv "$STAGE_DIR" "$INSTALL_DIR"
rm -rf "$INSTALL_DIR.old" 2>/dev/null || true

chmod +x "$INSTALL_DIR/hyperdrain" "$INSTALL_DIR/resources/app.asar.unpacked/hyperdrain-engine" 2>/dev/null || true

mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR" "$AUTOSTART_DIR"

cat > "$BIN_DIR/hyperdrain" <<EOF
#!/usr/bin/env bash
exec "$INSTALL_DIR/hyperdrain" --no-sandbox --disable-gpu-watchdog "\$@"
EOF
chmod +x "$BIN_DIR/hyperdrain"

if [ -f "$INSTALL_DIR/resources/app.asar.unpacked/assets/hyperdrain.png" ]; then
  cp -f "$INSTALL_DIR/resources/app.asar.unpacked/assets/hyperdrain.png" "$ICON_DIR/hyperdrain.png"
fi

cat > "$APPS_DIR/hyperdrain.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HyperDrain
Comment=32GB High-Speed Resilient Downloader
Exec="$INSTALL_DIR/hyperdrain" --no-sandbox --disable-gpu-watchdog %U
Icon=hyperdrain
Terminal=false
Categories=Network;FileTransfer;
StartupWMClass=HyperDrain
MimeType=x-scheme-handler/hyperdrain;
EOF

cat > "$AUTOSTART_DIR/hyperdrain.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HyperDrain
Comment=32GB High-Speed Resilient Downloader
Exec="$INSTALL_DIR/hyperdrain" --no-sandbox --disable-gpu-watchdog --hidden
Icon=hyperdrain
Terminal=false
Categories=Network;FileTransfer;
StartupNotify=false
X-GNOME-Autostart-enabled=true
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi
if command -v xdg-mime >/dev/null 2>&1; then
  xdg-mime default hyperdrain.desktop x-scheme-handler/hyperdrain >/dev/null 2>&1 || true
fi

echo ""
echo "HyperDrain ${VERSION:-latest} is now installed!"
echo "  • App location: $INSTALL_DIR"
echo "  • Launcher:     Applications -> HyperDrain"
echo "  • CLI command:  $BIN_DIR/hyperdrain"
if ! printf '%s' "$PATH" | tr ':' '\n' | grep -qx "$BIN_DIR"; then
  echo "  • Note: add $BIN_DIR to your PATH to run 'hyperdrain' directly from a terminal."
fi
