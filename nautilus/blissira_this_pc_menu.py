#!/usr/bin/env python3
"""Nautilus 50 extension: adds 'Open This PC Drive Dashboard' to Files background menu."""

import subprocess
from gi.repository import GObject, Nautilus


class BlissiraThisPCMenuProvider(GObject.GObject, Nautilus.MenuProvider):
    def get_background_items(self, current_folder):
        item = Nautilus.MenuItem(
            name="BlissiraThisPC::OpenDashboard",
            label="Open This PC Drive Dashboard",
            tip="Open the Blissira This PC Drive & Sync Dashboard",
        )
        item.connect("activate", self._on_activate)
        return [item]

    def _on_activate(self, _menu):
        subprocess.Popen(["blissira-this-pc"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
