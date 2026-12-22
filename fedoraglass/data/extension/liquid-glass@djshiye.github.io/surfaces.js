// Puts glass panes behind Shell surfaces and keeps them in step: the top bar
// or Dash to Panel, every popup menu (quick settings, calendar, ArcMenu, Spawn
// and app menus), notification banners, the volume OSD, Alt+Tab, app windows and
// the overview background.

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {OverviewBackdrop} from './backdrop.js';
import {moving, stopMoving, releaseAllPanes} from './glass.js';
import {WindowWatch, windowWatch, motion, wallpaper, Signals} from './common.js';
import {GrabMove} from './grabmove.js';
import {WindowAnimationHold} from './hold.js';
import {Motion} from './motion.js';
import {Panels} from './panels.js';
import {Popups} from './popups.js';
import {StackClip} from './stackclip.js';
import {TileGlass} from './tile.js';
import {Wallpaper} from './wallpaper.js';
import {WeatherHold} from './weatherhold.js';
import {Windows} from './windows.js';

export class GlassManager {
    constructor(cfg) {
        this.cfg = cfg;
        this._parts = [];
        this._hold = null;
        this._signals = new Signals();
        // A start that fails halfway takes down what it built: nothing is left
        // running that no one would ever turn off.
        try {
            windowWatch.current = new WindowWatch();
            wallpaper.current = new Wallpaper();
            motion.current = new Motion();
            this._motion = motion.current;   // reachable from Looking Glass, for testing
            for (const Part of [Panels, Popups, StackClip, WeatherHold, TileGlass, Windows, OverviewBackdrop])
                this._parts.push(new Part(cfg));
            // While a window animates, the glass keeps its picture (see glass.js holdPanes).
            this._hold = new WindowAnimationHold();
            // Behind the panel and menus is the overview while it is open, the windows otherwise.
            for (const s of ['showing', 'shown', 'hiding', 'hidden'])
                this._signals.on(Main.overview, s, () => this._parts.forEach(p => p.sync?.()));
            // A window dragged or resized behind the glass re-renders it every frame.
            // Only once it really moves: a press on the taskbar holds a maximized
            // window without moving it (see grabmove.js).
            this._grabMove = new GrabMove(global.display, on => moving(on));
        } catch (e) {
            try {
                this.destroy();
            } catch (e2) {
                logError(e2, 'Fedora Glass: taking down a glass that failed to start');
            }
            throw e;
        }
    }

    update(cfg) {
        this.cfg = cfg;
        this._parts.forEach(p => p.update(cfg));
    }

    destroy() {
        this._signals.clear();
        this._grabMove?.destroy();
        this._grabMove = null;
        this._hold?.destroy();
        this._hold = null;
        releaseAllPanes(true);
        stopMoving();
        // Each part goes even if another one fails to.
        const parts = [motion.current, ...this._parts, windowWatch.current, wallpaper.current];
        motion.current = null;
        this._parts = [];
        windowWatch.current = null;
        wallpaper.current = null;
        let error = null;
        for (const p of parts) {
            try {
                p?.destroy();
            } catch (e) {
                error ??= e;
            }
        }
        if (error)
            throw error;
    }
}
