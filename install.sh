#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
NAUT_DIR="$HOME/.local/share/nautilus-python/extensions"
EXT_UUID="blissira-drives@blissirahq.github.io"
EXT_DIR="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"

echo "==> Installing Blissira This PC..."
mkdir -p "$BIN_DIR" "$APP_DIR" "$ICON_DIR" "$NAUT_DIR" "$EXT_DIR"

# 1. Install GTK4 app
cp "$REPO_DIR/blissira_this_pc.py" "$BIN_DIR/blissira-this-pc"
chmod +x "$BIN_DIR/blissira-this-pc"

# 2. Install vibrant app icon
cat > "$ICON_DIR/blissira-this-pc.svg" <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0ea5e9"/>
      <stop offset="50%" stop-color="#6366f1"/>
      <stop offset="100%" stop-color="#a855f7"/>
    </linearGradient>
    <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4ade80"/>
      <stop offset="100%" stop-color="#38bdf8"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="112" height="112" rx="28" fill="url(#bg)"/>
  <circle cx="64" cy="64" r="34" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="10"/>
  <path d="M64 30 A34 34 0 1 1 32 76" fill="none" stroke="url(#ring)" stroke-width="10" stroke-linecap="round"/>
  <circle cx="96" cy="96" r="10" fill="#22c55e" stroke="#0f172a" stroke-width="3"/>
</svg>
EOF

# 3. Install .desktop launcher
cat > "$APP_DIR/blissira-this-pc.desktop" <<EOF
[Desktop Entry]
Name=This PC
Comment=Blissira Drive & Sync Dashboard
Exec=$BIN_DIR/blissira-this-pc
Icon=blissira-this-pc
Terminal=false
Type=Application
Categories=System;Utility;FileManager;
Keywords=drives;disk;storage;this pc;sync;cloud;google drive;dropbox;
StartupWMClass=io.github.blissirahq.ThisPC
EOF

# 4. Install Nautilus Python extension
cp "$REPO_DIR/nautilus/blissira_this_pc_menu.py" "$NAUT_DIR/blissira_this_pc_menu.py"

# 5. Pin ~/Drives at the top of GTK bookmarks if not already present
BOOKMARKS="$HOME/.config/gtk-3.0/bookmarks"
mkdir -p "$(dirname "$BOOKMARKS")"
BOOKMARK_LINE="file://$HOME/Drives This PC — Drives"
if [[ ! -f "$BOOKMARKS" ]] || ! grep -qxF "$BOOKMARK_LINE" "$BOOKMARKS"; then
    TMP_BM="$(mktemp)"
    echo "$BOOKMARK_LINE" > "$TMP_BM"
    [[ -f "$BOOKMARKS" ]] && cat "$BOOKMARKS" >> "$TMP_BM"
    mv "$TMP_BM" "$BOOKMARKS"
fi

# 6. Install GNOME Shell 50 Top-Bar Drive Hub extension
cp "$REPO_DIR/gnome-extension/metadata.json" "$EXT_DIR/"
cp "$REPO_DIR/gnome-extension/extension.js" "$EXT_DIR/"

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APP_DIR" 2>/dev/null || true
fi

# Enable extension if gnome-extensions is available
if command -v gnome-extensions >/dev/null 2>&1; then
    gnome-extensions enable "$EXT_UUID" 2>/dev/null || echo "Note: Log out/in once or enable '$EXT_UUID' in Extension Manager."
fi

echo "==> Blissira This PC installed! Launch via 'blissira-this-pc' or 'This PC' in your App Grid."
