import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import Clutter from 'gi://Clutter';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

const STATUS_PATH = GLib.build_filenamev([
    GLib.get_home_dir(), '.cache', 'blissira-drive-bay', 'status.json',
]);

const DOT_COLORS = {
    synced: '#22c55e',
    syncing: '#facc15',
    error: '#ef4444',
};

export default class BlissiraDriveHubExtension extends Extension {
    enable() {
        this._indicator = new PanelMenu.Button(0.0, 'Blissira Drive Hub', false);

        const box = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        this._dot = new St.Label({
            text: '●',
            y_align: Clutter.ActorAlign.CENTER,
            style: 'color: #22c55e; font-size: 11px; margin-right: 5px;',
        });
        this._label = new St.Label({
            text: 'Drives',
            y_align: Clutter.ActorAlign.CENTER,
        });
        box.add_child(this._dot);
        box.add_child(this._label);
        this._indicator.add_child(box);

        Main.panel.addToStatusArea(this.uuid, this._indicator);

        this._refresh();
        this._timerId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 4, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _spawn(argv) {
        try {
            Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
        } catch (e) {
            logError(e, 'Blissira Drive Hub spawn failed');
        }
    }

    _readStatus() {
        try {
            const file = Gio.File.new_for_path(STATUS_PATH);
            const [ok, contents] = file.load_contents(null);
            if (!ok)
                return {};
            const text = new TextDecoder().decode(contents);
            return JSON.parse(text).drives || {};
        } catch {
            return {};
        }
    }

    _refresh() {
        const drives = this._readStatus();
        const entries = Object.values(drives);

        // Compute aggregate dot color: red > yellow > green
        let agg = 'synced';
        if (entries.some(d => d.status === 'error'))
            agg = 'error';
        else if (entries.some(d => d.status === 'syncing'))
            agg = 'syncing';

        this._dot.set_style(`color: ${DOT_COLORS[agg]}; font-size: 11px; margin-right: 5px;`);

        this._indicator.menu.removeAll();

        // Top action: Open "This PC" Dashboard
        const dashItem = new PopupMenu.PopupMenuItem('Open This PC Dashboard');
        dashItem.connect('activate', () => this._spawn(['blissira-this-pc']));
        this._indicator.menu.addMenuItem(dashItem);
        this._indicator.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        if (entries.length === 0) {
            const empty = new PopupMenu.PopupMenuItem('No Blissira Drive Bay status yet');
            empty.setSensitive(false);
            this._indicator.menu.addMenuItem(empty);
            return;
        }

        for (const d of entries) {
            const item = new PopupMenu.PopupBaseMenuItem();
            const dot = new St.Label({
                text: '●',
                y_align: Clutter.ActorAlign.CENTER,
                style: `color: ${DOT_COLORS[d.status] || '#94a3b8'}; margin-right: 8px;`,
            });
            let suffix = d.status === 'synced' ? 'Synced' : (d.status === 'syncing' ? `${Math.round(d.percent || 0)}%` : 'Offline');
            if (d.status === 'syncing' && d.eta_text)
                suffix += ` · ETA ${d.eta_text}`;
            const text = new St.Label({
                text: `${d.name}  —  ${suffix}`,
                y_align: Clutter.ActorAlign.CENTER,
            });
            item.add_child(dot);
            item.add_child(text);
            item.connect('activate', () => {
                if (d.mount_point)
                    this._spawn(['nautilus', d.mount_point]);
            });
            this._indicator.menu.addMenuItem(item);
        }
    }

    disable() {
        if (this._timerId) {
            GLib.Source.remove(this._timerId);
            this._timerId = null;
        }
        if (this._indicator) {
            this._indicator.destroy();
            this._indicator = null;
        }
    }
}
