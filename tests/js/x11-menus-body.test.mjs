// A GTK 4 app forced through X11 can't ask GNOME for blur, so its see-through menus showed a sharp page
// under them. The extension finds the menu in its picture and puts the lens there (x11menus.js).
import assert from 'node:assert/strict';
import {test} from 'node:test';

const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {bodyIn, spanOf, isX11Popup} = await import(`${EXT}/x11menus.js`);

// One line of the X11 Files menu's picture, as it was measured (every second point): shadow, the dark
// ring, then the 62 % fill (158) with letters on it, and the same out the other side.
const LINE = [0, 0, 1, 1, 1, 1, 2, 2, 3, 4, 5, 7, 9, 11, 13, 16, 19, 22, 28, 34, 44, 58, 129, 158, 158, 158, 158, 158,
    191, 158, 158, 182, 190, 204, 169, 158, 190, 205, 171, 207, 207, 178, 162, 204, 189, 158, 158, 158, 158, 158, 158,
    158, 158, 158, 158, 158, 129, 58, 44, 34, 28, 22, 19, 16, 13, 11, 9, 7, 5, 4, 3, 2, 2, 1, 1, 0, 0];

test('the menu is the 62 % fill: letters on it count, the dark ring and the shadow do not', () => {
    assert.deepEqual(spanOf(LINE, 158 * 0.88), [23, 56]);
    // A gap of one point (between two letters) does not end it, two do.
    assert.deepEqual(spanOf([0, 200, 200, 0, 200, 200, 200, 0, 0, 200], 100), [1, 7]);
    assert.deepEqual(spanOf([200, 200, 0, 200, 200, 200, 200, 0, 0, 200], 100), [0, 7]);
});

test('a picture of a menu: its rect; a solid one or an empty one: none', () => {
    const w = 120, h = 90;
    // A menu of 80 by 50 points at (20, 16) in a picture of 120 by 90, a soft shadow round it.
    const see = (x, y) => (x >= 20 && x < 100 && y >= 16 && y < 66 ? 158 : 30);
    assert.deepEqual(bodyIn(see, w, h), {x: 20, y: 16, width: 80, height: 50});
    assert.equal(bodyIn(() => 255, w, h), null, 'solid (High Contrast): no glass needed');
    assert.equal(bodyIn(() => 0, w, h), null, 'not drawn yet');
    assert.equal(bodyIn(see, 6, 6), null, 'too small to be a menu');
});

test('a pop-up with a text field across its middle and an arrow: the fill, without the arrow', () => {
    const w = 160, h = 120;
    // A pop-up of 120 by 70 points at (20, 30); its arrow, 16 wide, sticks out 10 points above it in
    // the middle; a text field (alpha 250) fills most of its middle line.
    const see = (x, y) => {
        if (x >= 34 && x < 126 && y >= 58 && y < 72)
            return 250;
        if (x >= 20 && x < 140 && y >= 30 && y < 100)
            return 158;
        if (x >= 72 && x < 88 && y >= 20 && y < 30)
            return 158;
        return 20;
    };
    assert.deepEqual(bodyIn(see, w, h), {x: 20, y: 30, width: 120, height: 70});
    // The arrow on the left side, by the middle line.
    const left = (x, y) => (x >= 10 && x < 20 && y >= 56 && y < 72 ? 158 : see(x, y));
    assert.deepEqual(bodyIn(left, w, h), {x: 20, y: 30, width: 120, height: 70});
});

test('only an X11 app\'s pop-ups without a frame are looked at', () => {
    const win = (client, type, decorated = false) => ({get_client_type: () => client, get_window_type: () => type, decorated});
    assert.equal(isX11Popup(win(1, 6)), true);
    assert.equal(isX11Popup(win(0, 6)), false, 'Wayland menus ask for themselves');
    assert.equal(isX11Popup(win(1, 0)), false, 'a normal window');
    assert.equal(isX11Popup(win(1, 6, true)), false);
    assert.equal(isX11Popup({get_window_type: () => 6}), false, 'a window that says nothing of itself');
});
