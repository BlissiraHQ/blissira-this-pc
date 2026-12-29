#!/usr/bin/python3
"""Blissira This PC — Modern GTK4/Libadwaita Drive & Sync Dashboard."""

import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

STATUS_FILE = Path.home() / ".cache" / "blissira-drive-bay" / "status.json"
AUTH_SCRIPT = Path.home() / "projects" / "blissira-drive-bay" / "auth-cloud.sh"

IGNORED_FSTYPES = {
    "tmpfs", "devtmpfs", "squashfs", "proc", "sysfs", "cgroup", "cgroup2",
    "devpts", "mqueue", "hugetlbfs", "debugfs", "tracefs", "securityfs",
    "pstore", "efivarfs", "autofs", "fusectl", "configfs", "ramfs",
    "overlay", "nsfs", "binfmt_misc", "fuse.gvfsd-fuse", "fuse.portal",
    "fuse.veracrypt", "rpc_pipefs", "bpf",
}

CSS = """
window.blissira-window {
    background: linear-gradient(160deg, #0b1020 0%, #11182c 55%, #0d1324 100%);
    color: #f1f5f9;
}
headerbar {
    background: rgba(15, 23, 42, 0.72);
    border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}
.section-title {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.08em;
    color: #94a3b8;
    margin-top: 8px;
    margin-bottom: 4px;
}
.summary-strip {
    background: rgba(30, 41, 59, 0.55);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 16px;
    padding: 14px 20px;
}
.summary-value {
    font-size: 20px;
    font-weight: 800;
    color: #f8fafc;
}
.summary-label {
    font-size: 11px;
    color: #94a3b8;
    letter-spacing: 0.04em;
}
button.drive-card {
    background: rgba(30, 41, 59, 0.52);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 18px;
    padding: 16px 18px;
    transition: all 160ms ease;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.22);
}
button.drive-card:hover {
    background: rgba(41, 55, 78, 0.76);
    border-color: rgba(56, 189, 248, 0.50);
    box-shadow: 0 10px 26px rgba(14, 165, 233, 0.18);
}
.drive-title {
    font-size: 15px;
    font-weight: 700;
    color: #f8fafc;
}
.drive-sub {
    font-size: 12px;
    color: #94a3b8;
}
.drive-stats {
    font-size: 12px;
    font-weight: 600;
    color: #cbd5e1;
}
.pill-synced {
    background: rgba(34, 197, 94, 0.16);
    color: #4ade80;
    border: 1px solid rgba(34, 197, 94, 0.42);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.pill-syncing {
    background: rgba(250, 204, 21, 0.16);
    color: #fde047;
    border: 1px solid rgba(250, 204, 21, 0.45);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.pill-error {
    background: rgba(239, 68, 68, 0.16);
    color: #f87171;
    border: 1px solid rgba(239, 68, 68, 0.45);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.pill-local {
    background: rgba(56, 189, 248, 0.14);
    color: #7dd3fc;
    border: 1px solid rgba(56, 189, 248, 0.35);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.sync-detail {
    font-size: 11px;
    color: #cbd5e1;
}
.chart-toggle button {
    border-radius: 10px;
    padding: 4px 12px;
    font-weight: 600;
}
"""


@dataclass
class DriveInfo:
    id: str
    name: str
    mount_point: str
    category: str  # "cloud" or "physical"
    fstype: str
    total_bytes: int
    used_bytes: int
    free_bytes: int
    mounted: bool = True
    sync_status: str | None = None  # "synced", "syncing", "error", or None
    sync_percent: float = 100.0
    sync_eta: str | None = None
    sync_speed_bps: float = 0.0
    sync_detail: str = ""

    @property
    def used_pct(self) -> float:
        if self.total_bytes <= 0:
            return 0.0
        return max(0.0, min(100.0, 100.0 * self.used_bytes / self.total_bytes))


def fmt_bytes(b: int | float) -> str:
    if b <= 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if b < 1024.0:
            return f"{b:.1f} {unit}" if unit != "B" else f"{int(b)} B"
        b /= 1024.0
    return f"{b:.1f} EB"


def load_sync_telemetry() -> dict:
    if STATUS_FILE.exists():
        try:
            return json.loads(STATUS_FILE.read_text()).get("drives", {})
        except Exception:
            pass
    return {}


def get_gio_labels() -> dict[str, str]:
    labels = {}
    try:
        vm = Gio.VolumeMonitor.get()
        for m in vm.get_mounts():
            root = m.get_root()
            if root and root.get_path():
                labels[root.get_path()] = m.get_name()
    except Exception:
        pass
    return labels


def discover_drives() -> tuple[list[DriveInfo], list[DriveInfo]]:
    telemetry = load_sync_telemetry()
    gio_labels = get_gio_labels()

    cloud_drives: list[DriveInfo] = []
    cloud_mounts: set[str] = set()

    # 1. Cloud & Sync drives from Blissira Drive Bay telemetry (always show even if unmounted)
    defaults = [
        ("sync", "Sync (AGENTICA)", str(Path.home() / "Drives" / "Sync")),
        ("gdrive", "Google Drive", str(Path.home() / "Drives" / "Google Drive")),
        ("dropbox", "Dropbox", str(Path.home() / "Drives" / "Dropbox")),
    ]
    for did, fallback_name, fallback_mnt in defaults:
        t = telemetry.get(did, {})
        mnt = t.get("mount_point") or fallback_mnt
        cloud_mounts.add(os.path.realpath(mnt))
        cloud_mounts.add(mnt)
        mounted = bool(t.get("mounted", False))
        total_b = used_b = free_b = 0
        if mounted and os.path.exists(mnt):
            try:
                st = os.statvfs(mnt)
                total_b = st.f_blocks * st.f_frsize
                free_b = st.f_bavail * st.f_frsize
                used_b = max(0, total_b - (st.f_bfree * st.f_frsize))
            except Exception:
                pass
        cloud_drives.append(
            DriveInfo(
                id=did,
                name=t.get("name") or fallback_name,
                mount_point=mnt,
                category="cloud",
                fstype="rclone" if did != "sync" else "syncthing",
                total_bytes=total_b,
                used_bytes=used_b,
                free_bytes=free_b,
                mounted=mounted,
                sync_status=t.get("status", "error" if not mounted else "synced"),
                sync_percent=float(t.get("percent", 100.0 if mounted else 0.0)),
                sync_eta=t.get("eta_text"),
                sync_speed_bps=float(t.get("speed_bps", 0.0)),
                sync_detail=t.get("detail", "Not configured" if not mounted else ""),
            )
        )

    # 2. Physical & VeraCrypt drives from /proc/mounts
    physical_drives: list[DriveInfo] = []
    seen_devs: set[str] = set()
    try:
        with open("/proc/mounts") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                dev, mnt, fstype = parts[0], parts[1].replace("\\040", " "), parts[2]
                if fstype in IGNORED_FSTYPES:
                    continue
                if mnt.startswith(("/snap/", "/boot", "/run/", "/sys/", "/proc/")):
                    continue
                if mnt in cloud_mounts or os.path.realpath(mnt) in cloud_mounts:
                    continue
                if fstype.startswith("fuse.rclone"):
                    continue
                if not (dev.startswith("/dev/") or mnt.startswith(("/mnt/", "/media/"))):
                    continue
                if dev in seen_devs:
                    continue
                seen_devs.add(dev)
                try:
                    st = os.statvfs(mnt)
                    total_b = st.f_blocks * st.f_frsize
                    if total_b <= 0:
                        continue
                    free_b = st.f_bavail * st.f_frsize
                    used_b = max(0, total_b - (st.f_bfree * st.f_frsize))
                except Exception:
                    continue

                if mnt == "/":
                    name = "System Root (Ubuntu)"
                elif "veracrypt" in mnt.lower() or "veracrypt" in dev.lower():
                    name = f"VeraCrypt ({os.path.basename(mnt)})"
                else:
                    name = gio_labels.get(mnt) or os.path.basename(mnt) or mnt

                physical_drives.append(
                    DriveInfo(
                        id=dev,
                        name=name,
                        mount_point=mnt,
                        category="physical",
                        fstype=fstype,
                        total_bytes=total_b,
                        used_bytes=used_b,
                        free_bytes=free_b,
                        mounted=True,
                    )
                )
    except Exception:
        pass

    return cloud_drives, physical_drives


def gradient_colors(drive: DriveInfo) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    if drive.sync_status == "error":
        return (0.94, 0.27, 0.27), (0.98, 0.45, 0.09)
    if drive.sync_status == "syncing":
        return (0.98, 0.80, 0.08), (0.98, 0.45, 0.09)
    if drive.category == "cloud":
        if drive.id == "gdrive":
            return (0.06, 0.72, 0.51), (0.22, 0.74, 0.97)
        if drive.id == "dropbox":
            return (0.23, 0.51, 0.96), (0.65, 0.33, 0.97)
        return (0.13, 0.77, 0.37), (0.08, 0.72, 0.65)
    # Physical drive heat scale
    pct = drive.used_pct
    if pct >= 92:
        return (0.96, 0.25, 0.37), (0.98, 0.45, 0.09)
    if pct >= 80:
        return (0.96, 0.62, 0.04), (0.98, 0.45, 0.09)
    return (0.02, 0.71, 0.83), (0.39, 0.40, 0.95)


class WheelChart(Gtk.DrawingArea):
    def __init__(self, drive: DriveInfo):
        super().__init__()
        self.drive = drive
        self.set_content_width(116)
        self.set_content_height(116)
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr: cairo.Context, w: int, h: int):
        cx, cy = w / 2.0, h / 2.0
        radius = min(w, h) / 2.0 - 11.0
        thickness = 11.0

        # Background track
        cr.set_line_width(thickness)
        cr.set_source_rgba(0.58, 0.64, 0.72, 0.18)
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.stroke()

        # Value to chart: if cloud drive is syncing with no disk size, show sync %
        if self.drive.category == "cloud" and self.drive.sync_status == "syncing" and self.drive.total_bytes <= 0:
            pct = self.drive.sync_percent
            center_sub = "synced"
        elif not self.drive.mounted:
            pct = 0.0
            center_sub = "offline"
        else:
            pct = self.drive.used_pct
            center_sub = "used"

        if pct > 0.5:
            c1, c2 = gradient_colors(self.drive)
            grad = cairo.LinearGradient(cx - radius, cy - radius, cx + radius, cy + radius)
            grad.add_color_stop_rgb(0.0, *c1)
            grad.add_color_stop_rgb(1.0, *c2)
            cr.set_source(grad)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            start = -math.pi / 2.0
            end = start + (2 * math.pi * (pct / 100.0))
            cr.arc(cx, cy, radius, start, end)
            cr.stroke()

        # Center percentage text
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(20.0)
        label = f"{pct:.0f}%" if self.drive.mounted else "—"
        ext = cr.text_extents(label)
        cr.set_source_rgba(0.97, 0.98, 0.99, 0.96)
        cr.move_to(cx - ext.width / 2.0 - ext.x_bearing, cy + 2.0)
        cr.show_text(label)

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10.5)
        ext2 = cr.text_extents(center_sub)
        cr.set_source_rgba(0.58, 0.64, 0.72, 0.92)
        cr.move_to(cx - ext2.width / 2.0 - ext2.x_bearing, cy + 17.0)
        cr.show_text(center_sub)


class BarChart(Gtk.DrawingArea):
    def __init__(self, drive: DriveInfo):
        super().__init__()
        self.drive = drive
        self.set_content_height(16)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr: cairo.Context, w: int, h: int):
        bar_h = 12.0
        y = (h - bar_h) / 2.0
        r = bar_h / 2.0

        def rounded_rect(x0, y0, rw, rh, rad):
            rad = min(rad, rw / 2.0, rh / 2.0)
            cr.new_sub_path()
            cr.arc(x0 + rw - rad, y0 + rad, rad, -math.pi / 2, 0)
            cr.arc(x0 + rw - rad, y0 + rh - rad, rad, 0, math.pi / 2)
            cr.arc(x0 + rad, y0 + rh - rad, rad, math.pi / 2, math.pi)
            cr.arc(x0 + rad, y0 + rad, rad, math.pi, 3 * math.pi / 2)
            cr.close_path()

        # Track
        rounded_rect(0, y, w, bar_h, r)
        cr.set_source_rgba(0.58, 0.64, 0.72, 0.20)
        cr.fill()

        pct = self.drive.used_pct if self.drive.mounted else 0.0
        if self.drive.category == "cloud" and self.drive.sync_status == "syncing" and self.drive.total_bytes <= 0:
            pct = self.drive.sync_percent

        fill_w = max(bar_h if pct > 0 else 0.0, w * (pct / 100.0))
        if fill_w > 0:
            c1, c2 = gradient_colors(self.drive)
            grad = cairo.LinearGradient(0, 0, w, 0)
            grad.add_color_stop_rgb(0.0, *c1)
            grad.add_color_stop_rgb(1.0, *c2)
            rounded_rect(0, y, fill_w, bar_h, r)
            cr.set_source(grad)
            cr.fill()


class ThisPCWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="This PC — Blissira Drive Dashboard")
        self.set_default_size(980, 720)
        self.add_css_class("blissira-window")
        self.chart_mode = "wheel"  # "wheel" or "bar"

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_content(main_box)

        # Header Bar
        header = Adw.HeaderBar()
        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_lbl = Gtk.Label(label="This PC")
        title_lbl.add_css_class("title")
        title_box.append(title_lbl)
        header.set_title_widget(title_box)

        # Chart Style Switcher (Wheel / Bars)
        switcher = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        switcher.add_css_class("linked")
        switcher.add_css_class("chart-toggle")

        self.btn_wheel = Gtk.ToggleButton(label="Wheel")
        self.btn_wheel.set_active(True)
        self.btn_bar = Gtk.ToggleButton(label="Bars")
        self.btn_bar.set_group(self.btn_wheel)
        self.btn_wheel.connect("toggled", self._on_mode_change)
        switcher.append(self.btn_wheel)
        switcher.append(self.btn_bar)
        header.pack_start(switcher)

        # Refresh + Connect Cloud buttons
        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Refresh drives & sync status")
        refresh_btn.connect("clicked", lambda *_: self.refresh())
        header.pack_end(refresh_btn)

        if AUTH_SCRIPT.exists():
            cloud_btn = Gtk.Button(label="Connect Clouds")
            cloud_btn.set_tooltip_text("Authorize Google Drive & Dropbox via rclone")
            cloud_btn.connect("clicked", self._launch_auth)
            header.pack_end(cloud_btn)

        main_box.append(header)

        # Scrollable Content
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        main_box.append(scrolled)

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.content_box.set_margin_top(20)
        self.content_box.set_margin_bottom(24)
        self.content_box.set_margin_start(24)
        self.content_box.set_margin_end(24)
        scrolled.set_child(self.content_box)

        self.refresh()
        GLib.timeout_add_seconds(3, self._auto_refresh)

    def _on_mode_change(self, btn):
        self.chart_mode = "wheel" if self.btn_wheel.get_active() else "bar"
        self.refresh()

    def _launch_auth(self, _btn):
        # Launch auth-cloud.sh in an available terminal
        for term in ("x-terminal-emulator", "gnome-terminal", "blackbox-terminal", "kgx"):
            if subprocess.run(["which", term], capture_output=True).returncode == 0:
                subprocess.Popen([term, "-e", f"bash -c '{AUTH_SCRIPT}; echo; read -p \"Press Enter to close...\"'"])
                return

    def _open_drive(self, path: str):
        if os.path.exists(path):
            subprocess.Popen(["nautilus", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _auto_refresh(self) -> bool:
        self.refresh()
        return True

    def _clear_box(self, box: Gtk.Box):
        child = box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            box.remove(child)
            child = nxt

    def _make_status_pill(self, d: DriveInfo) -> Gtk.Label:
        if d.category == "cloud":
            if d.sync_status == "synced":
                lbl = Gtk.Label(label="● Synced")
                lbl.add_css_class("pill-synced")
                return lbl
            if d.sync_status == "syncing":
                eta_part = f" · ETA {d.sync_eta}" if d.sync_eta else ""
                lbl = Gtk.Label(label=f"● {d.sync_percent:.0f}% Syncing{eta_part}")
                lbl.add_css_class("pill-syncing")
                return lbl
            lbl = Gtk.Label(label="● Offline / Error")
            lbl.add_css_class("pill-error")
            return lbl
        else:
            lbl = Gtk.Label(label=f"{d.fstype.upper()}")
            lbl.add_css_class("pill-local")
            return lbl

    def _make_card(self, d: DriveInfo) -> Gtk.Button:
        btn = Gtk.Button()
        btn.add_css_class("drive-card")
        btn.set_hexpand(True)
        btn.connect("clicked", lambda *_, p=d.mount_point: self._open_drive(p))

        if self.chart_mode == "wheel":
            outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
            outer.set_valign(Gtk.Align.CENTER)
            outer.append(WheelChart(d))

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            info.set_hexpand(True)
            info.set_valign(Gtk.Align.CENTER)

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            title = Gtk.Label(label=d.name, xalign=0)
            title.add_css_class("drive-title")
            title.set_hexpand(True)
            title.set_ellipsize(3)
            top_row.append(title)
            top_row.append(self._make_status_pill(d))
            info.append(top_row)

            sub = Gtk.Label(label=d.mount_point, xalign=0)
            sub.add_css_class("drive-sub")
            sub.set_ellipsize(3)
            info.append(sub)

            if d.mounted and d.total_bytes > 0:
                stats_txt = f"{fmt_bytes(d.free_bytes)} free of {fmt_bytes(d.total_bytes)}"
            elif d.mounted:
                stats_txt = "Cloud mount active"
            else:
                stats_txt = "Not mounted"
            stats = Gtk.Label(label=stats_txt, xalign=0)
            stats.add_css_class("drive-stats")
            info.append(stats)

            if d.sync_detail:
                speed_txt = f" · {fmt_bytes(d.sync_speed_bps)}/s" if d.sync_speed_bps > 1024 else ""
                det = Gtk.Label(label=f"{d.sync_detail}{speed_txt}", xalign=0)
                det.add_css_class("sync-detail")
                det.set_ellipsize(3)
                info.append(det)

            outer.append(info)
            btn.set_child(outer)
        else:
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            title = Gtk.Label(label=d.name, xalign=0)
            title.add_css_class("drive-title")
            title.set_hexpand(True)
            title.set_ellipsize(3)
            top_row.append(title)
            top_row.append(self._make_status_pill(d))
            vbox.append(top_row)

            vbox.append(BarChart(d))

            bot_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            if d.mounted and d.total_bytes > 0:
                left_txt = f"{fmt_bytes(d.used_bytes)} used ({d.used_pct:.0f}%)"
                right_txt = f"{fmt_bytes(d.free_bytes)} free of {fmt_bytes(d.total_bytes)}"
            else:
                left_txt = d.sync_detail or "Not mounted"
                right_txt = d.mount_point
            l1 = Gtk.Label(label=left_txt, xalign=0)
            l1.add_css_class("drive-stats")
            l1.set_hexpand(True)
            l1.set_ellipsize(3)
            l2 = Gtk.Label(label=right_txt, xalign=1)
            l2.add_css_class("drive-sub")
            l2.set_ellipsize(3)
            bot_row.append(l1)
            bot_row.append(l2)
            vbox.append(bot_row)

            if d.category == "cloud" and d.sync_detail and d.mounted:
                speed_txt = f" · {fmt_bytes(d.sync_speed_bps)}/s" if d.sync_speed_bps > 1024 else ""
                det = Gtk.Label(label=f"{d.sync_detail}{speed_txt}", xalign=0)
                det.add_css_class("sync-detail")
                det.set_ellipsize(3)
                vbox.append(det)

            btn.set_child(vbox)

        return btn

    def _add_grid(self, title: str, drives: list[DriveInfo]):
        lbl = Gtk.Label(label=title.upper(), xalign=0)
        lbl.add_css_class("section-title")
        self.content_box.append(lbl)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(2)
        flow.set_min_children_per_line(1)
        flow.set_column_spacing(14)
        flow.set_row_spacing(14)
        for d in drives:
            flow.append(self._make_card(d))
        self.content_box.append(flow)

    def refresh(self):
        self._clear_box(self.content_box)
        cloud_drives, physical_drives = discover_drives()

        # Summary strip
        total_phys = sum(d.total_bytes for d in physical_drives)
        free_phys = sum(d.free_bytes for d in physical_drives)
        synced_n = sum(1 for d in cloud_drives if d.sync_status == "synced")
        syncing_n = sum(1 for d in cloud_drives if d.sync_status == "syncing")
        err_n = sum(1 for d in cloud_drives if d.sync_status == "error")

        strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        strip.add_css_class("summary-strip")
        for val, desc in [
            (f"{len(physical_drives) + len(cloud_drives)}", "TOTAL DRIVES"),
            (fmt_bytes(free_phys), f"LOCAL FREE OF {fmt_bytes(total_phys)}"),
            (f"🟢 {synced_n}   🟡 {syncing_n}   🔴 {err_n}", "CLOUD & SYNC HEALTH"),
        ]:
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.set_hexpand(True)
            v = Gtk.Label(label=val, xalign=0)
            v.add_css_class("summary-value")
            l = Gtk.Label(label=desc, xalign=0)
            l.add_css_class("summary-label")
            col.append(v)
            col.append(l)
            strip.append(col)
        self.content_box.append(strip)

        self._add_grid("Cloud & Sync Drives", cloud_drives)
        self._add_grid("Local & Encrypted Drives", physical_drives)


class ThisPCApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.blissirahq.ThisPC", flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        win = self.props.active_window
        if not win:
            win = ThisPCWindow(self)
        win.present()


def main():
    Adw.init()
    app = ThisPCApp()
    sys.exit(app.run(sys.argv))


if __name__ == "__main__":
    main()
