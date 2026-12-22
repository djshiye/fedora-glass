"""The glass lock screen: settings stay in range, the Shell gets a safe config, and
the lock screen code never touches the session behind the lock."""
from __future__ import annotations

import json
import re

import pytest

from fedoraglass import palette
from fedoraglass.render import glass as rg
from fedoraglass.render import shell
from fedoraglass.settings import LOCK_CHOICES, Settings

EXT = rg.SOURCE


def lock_cfg(**kw):
    s = Settings(**kw)
    return rg.config(s, palette.build(s, dark=True))["lock"]


def test_lock_settings_are_clamped():
    s = Settings(lock_blur=500, lock_dim=0.99, lock_tint=-3, lock_slide_ms=99999, lock_bounce=float("nan"),
                 lock_clock="huge", lock_clock_position="left", lock_slide="teleport").normalized()
    assert (s.lock_blur, s.lock_dim, s.lock_tint, s.lock_slide_ms) == (100, 0.65, 0.0, 1200)
    assert s.lock_bounce == Settings.lock_bounce
    for k in LOCK_CHOICES:
        assert getattr(s, k) == getattr(Settings, k)
    low = Settings(lock_blur=0, lock_slide_ms=1).normalized()
    assert (low.lock_blur, low.lock_slide_ms) == (10, 250)


def test_lock_config_stays_inside_what_the_extension_accepts():
    c = lock_cfg(lock_dim=0.65, lock_tint=1.0)
    # The extension clamps dim to 0.35..1 and tint alpha to 0.6: never black, never opaque colour.
    assert 0.35 <= c["dim"] <= 1 and c["tint"][3] <= 0.6
    assert set(c) == {"enabled", "wanted", "blur", "dim", "tint", "card", "clockStyle", "clockPosition", "slide", "slideMs",
                      "bounce", "corners", "widgets"}
    json.dumps(c)


def test_reduce_transparency_or_switching_it_off_turns_the_lock_glass_off():
    assert lock_cfg()["enabled"] is True
    assert lock_cfg(lock_glass=False)["enabled"] is False
    assert lock_cfg(reduce_transparency=True)["enabled"] is False
    # The switch itself is told too: with High Contrast on (no glass then) the lock screen still gets
    # its plain background, but only for someone who has our lock screen switched on.
    assert lock_cfg(reduce_transparency=True)["wanted"] is True
    assert lock_cfg(lock_glass=False)["wanted"] is False


def test_every_lock_key_is_clamped_in_the_extension():
    js = (EXT / "config.js").read_text()
    body = js[js.index("function cleanLock("):js.index("export function parse(")]
    for key in ("enabled", "wanted", "card", "blur", "dim", "slideMs", "bounce", "tint", "corners"):
        assert re.search(rf"\b{key}\b", body), key
    for key in ("clockStyle", "clockPosition", "slide"):
        assert key in js[js.index("const CHOICES"):js.index("function cleanLock(")], key


def test_the_extension_runs_on_the_lock_screen_only_for_the_lock_glass():
    meta = json.loads((EXT / "metadata.json").read_text())
    assert meta["session-modes"] == ["user", "unlock-dialog"]
    ext = (EXT / "extension.js").read_text()
    assert "Main.sessionMode.connect('updated'" in ext
    sync = ext[ext.index("    _sync() {"):ext.index("    _stopSession() {")]
    assert sync.index("this._stopSession();") < sync.index("new LockGlass(")
    disable = ext[ext.index("    disable() {"):]
    assert "unlock-dialog" in ext[ext.index("    // GNOME keeps"):ext.index("    disable() {")]
    for gone in ("this._lock?.destroy()", "this._leaving?.destroy()", "this._stopSession()"):
        assert gone in disable, gone


@pytest.mark.parametrize("forbidden", [
    "window_group", "get_window_actors", "Main.panel", "messageTray", "Main.uiGroup.get_children",
    "reactive: true", "can_focus", "pushModal", "grab(", "key-press-event", "captured-event",
    "set_cursor", "set_progress_func",
])
def test_lock_glass_never_reaches_the_session_or_takes_input(forbidden):
    js = (EXT / "lock.js").read_text()
    assert forbidden not in js


def test_lock_glass_only_copies_the_wallpaper_and_falls_back_on_errors():
    js = (EXT / "lock.js").read_text()
    assert re.findall(r"setSources\(\[([^\]]*)\]\)", js) == ["this._wall.actor", "this._wall.actor"]
    assert "console.error" in js[js.index("    _safe(fn) {"):js.index("    _attach() {")]
    assert "this._detach();" in js[js.index("    _safe(fn) {"):js.index("    _attach() {")]


def test_spring_curve_dips_more_with_more_bounce():
    js = (EXT / "lock.js").read_text()
    assert "return [[0.3, -0.5 * b], [0.2, 1]];" in js


def test_lock_glass_keeps_white_text_readable_on_any_wallpaper():
    # The look lives in locklook.js, shared with the login screen add-on.
    js = (EXT / "locklook.js").read_text()
    sheet = float(re.search(r"const SHEET_CEILING = ([\d.]+);", js).group(1))
    card = float(re.search(r"const CARD_CEILING = ([\d.]+);", js).group(1))
    # White on the brightest the glass may get: at least 4.5:1.
    for y in (sheet, card):
        assert 1.05 / (y + 0.05) >= 4.5
    assert "ceiling: SHEET_CEILING" in js and "ceiling: CARD_CEILING" in js
    assert "from './locklook.js'" in (EXT / "lock.js").read_text()


def test_gnomes_question_is_as_wide_on_the_desktop_as_on_the_lock_and_login_screen():
    # Narrower, and the last word of "... will automatically restart and install updates in 60
    # seconds" stood alone on a line of its own (34em: its longest sentence in the app's languages).
    s = Settings()
    desktop = shell.render_css(palette.build(s, dark=True))
    widths = [re.findall(r"\.end-session-dialog \{\s*width: ([^;]+);", css)
              for css in (desktop, (EXT / "lock.css").read_text(), (EXT / "locklook.js").read_text())]
    assert widths == [["34em"]] * 3


def test_password_field_keeps_a_focus_edge_and_caret():
    # GNOME's own theme is in use while locked, so the lock brings its own small stylesheet.
    css = (EXT / "lock.css").read_text()

    def edge(state):
        rule = css[css.index(f"\n.unlock-dialog .login-dialog-prompt-entry{state} {{"):]
        return float(re.search(r"border(?:-color)?: (?:1px solid )?rgba\(255, 255, 255, ([\d.]+)\)", rule[:rule.index("}")])[1])
    # The keyboard shows as a bright edge (7 to 1 on the card), more than twice the one at rest.
    assert edge(":focus") >= 0.7 and edge(":focus") > 2 * edge(":insensitive") and edge(":focus") > edge(":hover")
    assert "caret-color:" in css
    assert "lock.css" in rg.FILES
    js = (EXT / "lock.js").read_text()
    detach = js[js.index("    _detach() {"):js.index("    destroy() {")]
    assert "this._unloadStyle();" in detach


def test_unlock_defaults_are_quick():
    assert (Settings.lock_slide_ms, Settings.lock_bounce) == (450, 0.2)
    js = (EXT / "config.js").read_text()
    assert "slideMs: 450, bounce: 0.2," in js


def test_loading_the_lock_stylesheet_cannot_call_itself():
    # load_stylesheet makes the theme context emit 'changed', which calls _loadStyle again.
    js = (EXT / "lock.js").read_text()
    body = js[js.index("    _loadStyle() {"):js.index("    _unloadStyle() {")]
    assert "theme === this._theme" in body and "this._loading" in body
    assert body.index("theme === this._theme") < body.index("load_stylesheet(")


def test_lock_stylesheet_never_stays_after_unlock():
    js = (EXT / "lock.js").read_text()
    body = js[js.index("    _loadStyle() {"):js.index("    _unloadStyle() {")]
    # Wanted only as long as GNOME's lock screen is there, also while it slides away.
    assert "const want = this._dialog && this.cfg.enabled" in body
    # A copy GNOME made into the user's theme is never loaded a second time ...
    copy = body.index("if (want && ours && theme.get_custom_stylesheets().some(f => f?.equal(ours))) {")
    assert copy < body.index("this._unloadStyle();") < body.index("theme.load_stylesheet(this._sheetFile)")
    assert "return;" in body[copy:body.index("this._unloadStyle();")]
    # ... and is taken out with the rest, from the theme in use too.
    unload = js[js.index("    _unloadStyle() {"):js.index("    // Anything that goes wrong")]
    assert "new Set([this._theme, St.ThemeContext.get_for_stage(global.stage).get_theme()])" in unload
    assert "for (const sheet of [STYLESHEET, OWN_SHEET])" in unload and "theme.unload_stylesheet(sheet)" in unload
    # It goes with the lock screen, and a timer ends the unlock if GNOME's slide never does.
    unlocking = js[js.index("    unlocking() {"):js.index("    _shapeSlide() {")]
    assert "SLIDE_MAX_MS + HOLD_MAX_MS" in unlocking and "this.destroy();" in unlocking
    detach = js[js.index("    _detach() {"):js.index("    destroy() {")]
    assert "this._dialog = null;" in detach and "this._unloadStyle();" in detach
    assert "this._detach();" in js[js.index("    destroy() {"):]


def test_lock_card_waits_for_gnomes_layout_of_the_prompt():
    """1.7.1 placed the password card just before a frame from what the prompt said before GNOME had
    laid it out: on a slow machine the card came out 18 px too tall, or stayed hidden behind a new
    prompt (lock-card.test.mjs has the rule; the lock release check stages both on a real desktop)."""
    js = (EXT / "lock.js").read_text()
    sync = js[js.index("    _sync() {"):js.index("    _followPrompt(prompt) {")]
    assert "const step = cardStep(box, prompt);" in sync
    assert "prompt.width" not in sync, "the prompt's size is only read once GNOME has laid it out"
    wait = sync[sync.index("if (step === 'wait') {"):sync.index("const frame = step === 'place' ? frameOf(prompt) : null;")]
    # Waiting leaves the card alone and looks again on the next frame, a limited number of times.
    assert "if (this._looks++ < CARD_LOOKS)" in wait and "this._queue(true);" in wait
    assert "card.hide()" not in wait and "card.place(" not in wait
    assert "return;" in wait and sync.index("const step = cardStep(box, prompt);") < sync.index("promptContent(prompt)")
    queue = js[js.index("    _queue(again = false) {"):js.index("    _sync() {")]
    assert "if (!again)\n            this._looks = 0;" in queue, "a real change starts the count again"
    common = (EXT / "common.js").read_text()
    step = common[common.index("export function cardStep(box, prompt) {"):]
    assert step.index("prompt.get_allocation_box();") < step.index("prompt.has_allocation()") < step.index("prompt.width < 2")


def test_lock_card_follows_the_prompt_itself():
    # The box around the prompt can stay as it is while the prompt changes size or is made anew.
    js = (EXT / "lock.js").read_text()
    sync = js[js.index("    _sync() {"):js.index("    _followPrompt(prompt) {")]
    assert sync.index("this._followPrompt(prompt);") < sync.index("const step = cardStep(box, prompt);")
    follow = js[js.index("    _followPrompt(prompt) {"):js.index("    _styleClock() {")]
    allocation = follow[follow.index("this._promptSignals.on(prompt, 'notify::allocation', () => {"):follow.index("watchPrompt(")]
    assert "this._queue();" in allocation and "watchPrompt(this._promptSignals, prompt, () => this._queue());" in follow
    # A prompt GNOME destroys is never touched again, and the hooks go with the glass.
    assert "this._promptSignals.on(prompt, 'destroy'" in follow and "this._promptSignals.forget(prompt);" in follow
    detach = js[js.index("    _detach() {"):js.index("    destroy() {")]
    assert "this._promptSignals.clear();" in detach and "this._prompt = null;" in detach
