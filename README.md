# Blissira This PC

A modern, Windows **"This PC"**-inspired drive dashboard and GNOME Shell 50 drive-status indicator for Ubuntu Linux—built natively with **GTK4 + Libadwaita + Cairo** (instant startup, zero Electron bloat).

Part of the open-source **Blissira AIOS** toolkit (`github.com/BlissiraHQ`).

---

## Features
- **Switchable Gradient Chart Styles:** Toggle instantly between **Gradient Wheel (Donut)** cards and **Gradient Bar** cards from the header bar.
- **All Your Drives in One View:** Automatically discovers physical NVMe/SSD/HDD drives, VeraCrypt encrypted volumes, and **Blissira Drive Bay** mounts (**Google Drive**, **Dropbox**, **Sync / AGENTICA**).
- **Live Sync Telemetry & ETA:** Reads live status from `blissira-drive-bay` (`~/.cache/blissira-drive-bay/status.json`) to show **Green (Synced)**, **Yellow (Syncing · e.g. `56% · ETA 2:43`)**, and **Red (Error / Offline)** indicators on every cloud & sync drive.
- **Low-Space Protection:** Cards automatically shift to amber (>80%) and coral-red (>92%) so a root drive never silently fills up again.
- **Click-to-Open:** Click any drive card to open it directly in Nautilus (Files).
- **GNOME Shell 50 Top-Bar Indicator + Nautilus Right-Click Action:** Quick-access drive list with live Green/Yellow/Red dots in the top bar plus **"Open This PC Dashboard"** in Files.

---

## Quick Install

```bash
git clone https://github.com/BlissiraHQ/blissira-this-pc.git
cd blissira-this-pc
./install.sh
```

Launch anytime from your App Grid / Dock (**This PC**), the GNOME top-bar Drive Hub icon, or terminal:
```bash
blissira-this-pc
```

## Requirements
Ubuntu 24.04 / 26.04 with GNOME (`python3-gi`, `gir1.2-adw-1`, `python3-cairo`, `python3-nautilus`).

## License
MIT
