#!/usr/bin/env python3
"""Nautilus 50 extension for Blissira:
- Background menu: 'Open This PC Drive Dashboard'
- File menu on .sh scripts:
    1) '▶ Run Script in Terminal' (in its exact folder, via xdg-terminal-exec)
    2) '⚡ Create 1-Click App Shortcut (Desktop & App Grid)'
"""

import os
import re
import shlex
import stat
import subprocess
from pathlib import Path
from urllib.parse import unquote

from gi.repository import GObject, Nautilus


def _file_path(nautilus_file) -> str | None:
    uri = nautilus_file.get_uri()
    if not uri or not uri.startswith("file://"):
        return None
    return unquote(uri[7:])


def _run_in_terminal(script_path: str):
    p = Path(script_path).resolve()
    try:
        st = os.stat(p)
        os.chmod(p, st.st_mode | stat.S_IXUSR | stat.S_IXGRP)
    except Exception:
        pass
    cmd = f"cd {shlex.quote(str(p.parent))} && ./{shlex.quote(p.name)}; echo; echo '--- Script finished (exit '$?') ---'; read -n 1 -s -p 'Press any key to close...'"
    subprocess.Popen(
        ["xdg-terminal-exec", f"--dir={p.parent}", "--", "bash", "-c", cmd],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _create_shortcut(script_path: str):
    p = Path(script_path).resolve()
    try:
        st = os.stat(p)
        os.chmod(p, st.st_mode | stat.S_IXUSR | stat.S_IXGRP)
    except Exception:
        pass

    stem = p.stem.replace("_", " ").replace("-", " ").strip()
    display_name = " ".join(w.capitalize() for w in stem.split()) or p.name
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", p.stem.lower()).strip("-") or "script"
    fname = f"blissira-script-{slug}.desktop"

    run_cmd = f"cd {shlex.quote(str(p.parent))} && ./{shlex.quote(p.name)}; echo; read -n 1 -s -p 'Press any key to close...'"
    desktop_content = f"""[Desktop Entry]
Name={display_name}
Comment=1-Click launcher for {p.name}
Exec=xdg-terminal-exec --dir={shlex.quote(str(p.parent))} -- bash -c {shlex.quote(run_cmd)}
Path={p.parent}
Icon=utilities-terminal
Terminal=false
Type=Application
Categories=Utility;
"""

    app_file = Path.home() / ".local/share/applications" / fname
    desk_file = Path.home() / "Desktop" / f"{display_name}.desktop"
    app_file.parent.mkdir(parents=True, exist_ok=True)
    desk_file.parent.mkdir(parents=True, exist_ok=True)

    for target in (app_file, desk_file):
        target.write_text(desktop_content)
        os.chmod(target, 0o755)
        subprocess.run(["gio", "set", str(target), "metadata::trusted", "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    subprocess.run(
        ["notify-send", "1-Click Shortcut Created", f"Added '{display_name}' to your Desktop and App Grid."],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class BlissiraThisPCMenuProvider(GObject.GObject, Nautilus.MenuProvider):
    def get_background_items(self, current_folder):
        item = Nautilus.MenuItem(
            name="BlissiraThisPC::OpenDashboard",
            label="Open This PC Drive Dashboard",
            tip="Open the Blissira This PC Drive & Sync Dashboard",
        )
        item.connect("activate", self._on_open_dashboard)
        return [item]

    def get_file_items(self, files):
        if len(files) != 1:
            return []
        path = _file_path(files[0])
        if not path or not path.endswith(".sh") or not os.path.isfile(path):
            return []

        run_item = Nautilus.MenuItem(
            name="BlissiraScript::RunInTerminal",
            label="▶ Run Script in Terminal",
            tip="Make executable and run this .sh script in its own folder",
        )
        run_item.connect("activate", lambda _m, p=path: _run_in_terminal(p))

        shortcut_item = Nautilus.MenuItem(
            name="BlissiraScript::CreateShortcut",
            label="⚡ Create 1-Click App Shortcut",
            tip="Create a clickable launcher on Desktop and in App Grid",
        )
        shortcut_item.connect("activate", lambda _m, p=path: _create_shortcut(p))

        return [run_item, shortcut_item]

    def _on_open_dashboard(self, _menu):
        subprocess.Popen(["blissira-this-pc"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
