/* Below this sheet lies the GTK 3 theme the user kept. adw-gtk3 takes every colour from the names
   above, but GTK's own theme (what a new Fedora user has) writes many of them out: #f6f5f4 for a tool
   bar, black for the days of a calendar. And it can be the light one below a dark sheet, or the other
   way round: a theme's name says dark while only its light half is installed, or an app asks for dark
   by itself. So every part that shows text or a line gets its colours here, or it is dark on dark. */

/* ---- windows ---------------------------------------------------------------- */
window.background { background-color: @window_bg_color; color: @lg_fg; }
label:disabled { color: @lg_fg_faint; }
button label:disabled { color: inherit; }
label.error { color: @error_color; }
/* A dialog is a window by another name in GTK 3: dialog, messagedialog or assistant. It is solid,
   and so is its title bar. GTK tells GNOME that all of such a window but its corners is solid, so
   a see-through bar showed a square patch in each upper corner. */
dialog.background, messagedialog.background, assistant.background,
dialog.background > .titlebar, messagedialog.background > .titlebar, assistant.background > .titlebar {
  background-color: @dialog_bg_color; color: @dialog_fg_color;
}
/* GTK 3 draws a window's background below its title bar only. So the bar has the two upper corners
   and the window the two lower ones: with all four, the glass showed through a notch under each
   end of the bar. libhandy's windows (.unified) draw it under everything, menus (.popup) have no bar. */
.background.csd { border-radius: $r_l; }
.background.csd:not(.popup) { border-radius: 0 0 $r_l $r_l; }
.background.csd.unified { border-radius: $r_l; }
.background.csd > decoration, decoration {
  border-radius: $r_l;
  box-shadow:
    0 0 0 1px rgba(0, 0, 0, 0.30),
    0 18px 44px 2px @lg_deep_shadow,
    0 4px 12px 0 @lg_shadow;
  margin: 24px;
}
/* Same reach as the focused shadow (only colours change), or the window grows when a
   click focuses it and that click is lost. */
.background.csd:backdrop > decoration {
  box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.22), 0 18px 44px 2px transparent, 0 8px 24px 2px @lg_shadow;
}
.background.csd.maximized > decoration, .background.csd.fullscreen > decoration, .background.csd.tiled > decoration {
  box-shadow: none; margin: 0;
}

/* ---- header bars -------------------------------------------------------------- */
/* GTK 3 draws the window background below the title bar only, so the bar paints the same glass itself. */
headerbar, .titlebar, headerbar:backdrop, .titlebar:backdrop {
  background-color: @window_bg_color;
  background-image: none;
  color: @headerbar_fg_color;
  border: none;
  box-shadow: inset 0 -1px 0 @lg_divider;
  border-radius: 0;
}
.background.csd > .titlebar { border-radius: $r_l $r_l 0 0; box-shadow: inset 0 -1px 0 @lg_divider; }
/* Maximized, or snapped to an edge of the screen, a window is square, as its glass is. (Its shadow
   stays while it is snapped: GTK 3 takes the room to resize it from there.) */
.background.csd.maximized, .background.csd.fullscreen, .background.csd.tiled,
.background.csd.tiled-top, .background.csd.tiled-right, .background.csd.tiled-bottom, .background.csd.tiled-left,
.background.csd.maximized > .titlebar, .background.csd.fullscreen > .titlebar, .background.csd.tiled > .titlebar,
.background.csd.tiled-top > .titlebar, .background.csd.tiled-right > .titlebar, .background.csd.tiled-bottom > .titlebar, .background.csd.tiled-left > .titlebar,
.background.csd.maximized > decoration, .background.csd.fullscreen > decoration, .background.csd.tiled > decoration,
.background.csd.tiled-top > decoration, .background.csd.tiled-right > decoration, .background.csd.tiled-bottom > decoration, .background.csd.tiled-left > decoration {
  border-radius: 0;
}
/* A title bar made of several header bars (gedit: side panel and document): the outer one paints
   the glass with the rounded corners, so the inner ones stay clear instead of painting square
   corners over it and a second, darker layer. */
.titlebar headerbar:not(.selection-mode), .titlebar .titlebar:not(.selection-mode) { background-color: transparent; box-shadow: none; }
headerbar.selection-mode { background-color: @accent_bg_color; color: @accent_fg_color; }
/* GIMP gives every upright box a grey fill, the one around a window's title too. */
headerbar box.vertical, .titlebar box.vertical { background-color: transparent; }
searchbar, .search-bar, actionbar { background-color: @lg_bar; border: none; box-shadow: inset 0 -1px 0 @lg_divider; }
actionbar { box-shadow: inset 0 1px 0 @lg_divider; }
searchbar > revealer > box, actionbar > revealer > box { background-color: transparent; border-color: transparent; }
toolbar { background-color: transparent; }
.inline-toolbar, .location-bar { background-color: @lg_bar; border-color: @lg_divider; }

/* ---- sidebars --------------------------------------------------------------------- */
.sidebar, placessidebar, stacksidebar, placessidebar.sidebar {
  background-color: @sidebar_bg_color;
  color: @sidebar_fg_color;
  border-color: @lg_divider;
}
placessidebar list, stacksidebar list, .sidebar list { background-color: transparent; border-color: @lg_divider; }
placessidebar row, stacksidebar row, .sidebar row {
  border-radius: $r_xs;
  margin: 1px 6px;
}
placessidebar row:hover, stacksidebar row:hover { background-color: @lg_hover; }
placessidebar row:selected, stacksidebar row:selected, .sidebar row:selected {
  background-color: @lg_glass_hi;
  color: @sidebar_fg_color;
  box-shadow: $tile_shadow;
}
placessidebar row.sidebar-new-bookmark-row { color: @accent_color; }
assistant .sidebar label.highlight { background-color: @lg_glass_hi; }

/* ---- views, lists -------------------------------------------------------------------- */
.view, iconview, textview text, treeview.view, list, .content-view { background-color: @view_bg_color; color: @lg_fg; }
list row, .content-view .view { background-color: transparent; }
/* libhandy apps (Disks) put a tree view in the side pane of a leaflet: it is their
   sidebar, so it gets the same glass as Files' sidebar instead of the solid view fill.
   (Never "> treeview": GTK paints the rows of a tree as if they lay one step deeper in it.) */
leaflet > box:first-child treeview.view,
leaflet > box:first-child > scrolledwindow > viewport { background-color: @sidebar_bg_color; color: @sidebar_fg_color; }
leaflet > box:first-child treeview.view:not(:selected) { background-color: transparent; }
leaflet > box:first-child > scrolledwindow { background-color: @sidebar_bg_color; }
leaflet > box:first-child treeview.view:selected { background-color: @lg_glass_hi; color: @sidebar_fg_color; }
/* Text editors (gedit): the line-number gutter shows the same glass as the text beside it.
   The editor's colour scheme paints it otherwise (teal in Solarized, white in Tango) while
   the text area takes the glass, which split the window into two colours. */
textview border { background-color: transparent; color: @lg_fg_dim; }
.view:selected, iconview:selected, textview text:selected, treeview.view:selected, row:selected,
flowbox flowboxchild:selected, .view:selected:focus, treeview.view:selected:focus {
  background-color: @lg_selection;
  color: @lg_fg;
  border-radius: $r_xs;
}
/* A tree paints its selected row column by column: round, each column was a pill of its own. */
treeview.view:selected, treeview.view:selected:focus { border-radius: 0; }
row:hover:not(:selected) { background-color: @lg_hover; }
.view:disabled, iconview:disabled, textview text:disabled, treeview.view:disabled { color: @lg_fg_faint; }
rubberband, .rubberband { border-color: @accent_color; background-color: alpha(@accent_color, 0.2); }
/* A tree draws its lines in border colours: its branches in the left one, its grid in the top one. */
treeview.view { border-left-color: @lg_fg_faint; border-top-color: @lg_divider; }
treeview.view:drop(active) { border-color: @accent_color; }
treeview.view.separator { color: @lg_divider; }
treeview.view.trough, treeview.view.trough:selected, treeview.view.trough:selected:focus { background-color: @lg_glass_hi; }
treeview.view.progressbar, treeview.view.progressbar:selected, treeview.view.progressbar:selected:focus {
  background-color: @accent_bg_color; background-image: none; color: @accent_fg_color;
}
treeview.view header button { background-color: transparent; background-image: none; border-radius: 0; box-shadow: inset 0 -1px 0 @lg_divider; }
scrolledwindow { border-color: @lg_divider; }
/* The glow at the end of a list that is pulled further. */
scrolledwindow overshoot { background-size: 100% 100%; }
scrolledwindow overshoot.top { background-image: -gtk-gradient(radial, center top, 0, center top, 0.6, from(@lg_active), to(transparent)); }
scrolledwindow overshoot.bottom { background-image: -gtk-gradient(radial, center bottom, 0, center bottom, 0.6, from(@lg_active), to(transparent)); }
scrolledwindow overshoot.left { background-image: -gtk-gradient(radial, left center, 0, left center, 0.6, from(@lg_active), to(transparent)); }
scrolledwindow overshoot.right { background-image: -gtk-gradient(radial, right center, 0, right center, 0.6, from(@lg_active), to(transparent)); }
separator { background-color: @lg_divider; }
/* The line between two panes is 1 px of a handle that lies 8 px over the second pane: filled, it was
   a grey strip beside every sidebar. */
paned > separator { background-color: transparent; background-image: image(@lg_divider); }
frame > border, .frame { border-color: @lg_edge; }
.card, list.content { border-radius: $r_m; box-shadow: $card_shadow; }

/* ---- buttons ---------------------------------------------------------------------------- */
/* The fills and shadows come from the table that every toolkit uses (render/buttons.py), in the
   button style picked in the app. */
button {
  border-radius: $r_s;
  min-height: 24px;
  padding: 4px 14px;
  border: none;
  background-color: transparent;
  background-image: $btn;
  color: @lg_fg;
  box-shadow: $btn_shadow;
  text-shadow: none; -gtk-icon-shadow: none;
}
button:hover { background-color: transparent; background-image: $btn_hover; box-shadow: $btn_hover_shadow; }
button:active, button:checked { background-color: transparent; background-image: $btn_press; box-shadow: $btn_press_shadow; }
/* The "off" fill says it already: the theme's fading on top would make the text unreadable. */
button:disabled {
  background-color: transparent; background-image: $btn_off; box-shadow: $btn_off_shadow;
  color: @lg_fg_faint; opacity: 1;
}
button:focus { outline-color: $ring; }
button.flat, headerbar button.flat, .titlebar button.flat, toolbar button.flat, .path-bar button {
  background-color: transparent; background-image: none; box-shadow: none;
}
button.flat:hover, button.flat:checked, .path-bar button:hover { background-color: @lg_hover; }
button.flat:active { background-color: @lg_active; }
button.image-button { padding: 4px 8px; min-width: 24px; }
button.suggested-action, button.destructive-action { background-image: $on; box-shadow: $on_shadow; }
button.suggested-action:hover, button.destructive-action:hover { background-image: $on_hover; box-shadow: $on_hover_shadow; }
button.suggested-action:active, button.destructive-action:active,
button.suggested-action:checked, button.destructive-action:checked { background-image: $on_press; box-shadow: $on_press_shadow; }
button.suggested-action { background-color: @accent_bg_color; color: @accent_fg_color; }
button.destructive-action { background-color: @destructive_bg_color; color: @destructive_fg_color; }
button.suggested-action:disabled, button.destructive-action:disabled { background-image: none; box-shadow: none; color: $on_off_fg; }
button.suggested-action:disabled { background-color: alpha(@accent_bg_color, $off_alpha); }
button.destructive-action:disabled { background-color: alpha(@destructive_bg_color, $off_alpha); }
button.suggested-action:focus { outline-color: $on_ring; }
button.destructive-action:focus { outline-color: rgba(255, 255, 255, 0.92); }
/* Parts that are joined are one shape: side by side, and round at its two ends only. (Orchis lays the
   arrow of a field into the field, which fits its own fields only.) */
.linked > entry, .linked > spinbutton, .linked > button { margin: 0; }
.linked > entry:not(:first-child):not(:last-child), .linked > spinbutton:not(:first-child):not(:last-child),
.linked > button:not(:first-child):not(:last-child), .linked > combobox:not(:first-child):not(:last-child) > box > button { border-radius: 0; }
.linked:not(.vertical) > entry:first-child:not(:last-child), .linked:not(.vertical) > spinbutton:first-child:not(:last-child),
.linked:not(.vertical) > button:first-child:not(:last-child), .linked:not(.vertical) > combobox:first-child:not(:last-child) > box > button { border-radius: $r_s 0 0 $r_s; }
.linked:not(.vertical) > entry:last-child:not(:first-child), .linked:not(.vertical) > spinbutton:last-child:not(:first-child),
.linked:not(.vertical) > button:last-child:not(:first-child), .linked:not(.vertical) > combobox:last-child:not(:first-child) > box > button { border-radius: 0 $r_s $r_s 0; }
.linked.vertical > entry:first-child:not(:last-child), .linked.vertical > spinbutton:first-child:not(:last-child),
.linked.vertical > button:first-child:not(:last-child), .linked.vertical > combobox:first-child:not(:last-child) > box > button { border-radius: $r_s $r_s 0 0; }
.linked.vertical > entry:last-child:not(:first-child), .linked.vertical > spinbutton:last-child:not(:first-child),
.linked.vertical > button:last-child:not(:first-child), .linked.vertical > combobox:last-child:not(:first-child) > box > button { border-radius: 0 0 $r_s $r_s; }

/* ---- links --------------------------------------------------------------------------------- */
/* The accent made for text. Its fill is too dark to be read on a dark window. */
*:link, button:link > label { color: @accent_color; }
*:visited, button:visited > label { color: mix(@accent_color, @lg_fg, 0.35); }
*:link:hover, *:visited:hover, button:link:hover > label, button:visited:hover > label { color: mix(@accent_color, @lg_fg, 0.2); }
*:link:disabled, *:visited:disabled, button:link:disabled > label, button:visited:disabled > label { color: @lg_fg_faint; }
/* On a coloured fill a link has the colour of the text around it. The line below it says what it is. */
infobar *:link, infobar *:visited, *:selected *:link, *:selected *:visited,
headerbar.selection-mode *:link, headerbar.selection-mode *:visited { color: inherit; }

/* ---- header bar buttons: flat icons on one glass bar (same look as GTK 4) ---------------------- */
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton),
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton),
headerbar .linked:not(.vertical) > button:not(.suggested-action):not(.destructive-action),
.titlebar .linked:not(.vertical) > button:not(.suggested-action):not(.destructive-action) {
  border-radius: $r_xs;
  border: none;
  background-color: transparent;
  background-image: none;
  box-shadow: none;
  text-shadow: none;
  -gtk-icon-shadow: none;
  color: alpha(@headerbar_fg_color, 0.9);
  transition: background-color 200ms ease-out, box-shadow 200ms ease-out;
}
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):backdrop,
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):backdrop { color: alpha(@headerbar_fg_color, 0.65); }
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):hover,
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):hover,
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):checked,
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):checked {
  background-color: @lg_tile;
  box-shadow: $tile_shadow;
  color: @headerbar_fg_color;
  transition-duration: 120ms;
}
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):disabled,
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):disabled { color: @lg_fg_faint; }
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):active,
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):active {
  background-color: @lg_tile_press;
  box-shadow: inset 0 1px 2px 0 @lg_shadow;
}
headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):active image,
.titlebar button:not(.suggested-action):not(.destructive-action):not(.titlebutton):active image { -gtk-icon-transform: scale(0.94); }

/* Window controls: flat glyphs, the same tile on hover, Close turns soft red. */
.titlebutton, headerbar .titlebutton, .titlebar .titlebutton {
  border-radius: $r_xs; padding: 4px; min-height: 16px; min-width: 16px;
  /* Other GTK 3 themes (Orchis, for one) paint window buttons with coloured dots,
     image assets and a transparent glyph: reset all of it so only our look shows. */
  border: none; animation: none;
  background-color: transparent; background-image: none; box-shadow: none;
  text-shadow: none; -gtk-icon-shadow: none;
  color: alpha(@headerbar_fg_color, 0.9);
}
headerbar .titlebutton:backdrop, .titlebar .titlebutton:backdrop { color: alpha(@headerbar_fg_color, 0.65); }
headerbar .titlebutton:hover, .titlebar .titlebutton:hover {
  background-color: @lg_tile;
  box-shadow: $tile_shadow;
  color: @headerbar_fg_color;
}
headerbar .titlebutton:active, .titlebar .titlebutton:active { background-color: @lg_tile_press; }
headerbar .titlebutton.close:hover, .titlebar .titlebutton.close:hover,
headerbar .titlebutton.close:active, .titlebar .titlebutton.close:active { background-color: @lg_close; box-shadow: none; color: white; }

/* ---- entries ----------------------------------------------------------------------------------- */
entry, spinbutton {
  border-radius: $r_s;
  min-height: 28px;
  padding: 2px 12px;
  border: none;
  background-color: @lg_glass;
  background-image: none;
  color: @lg_fg;
  box-shadow: inset 0 1px 2px 0 @lg_shadow, inset 0 0 0 1px @lg_edge, 0 1px 0 0 @lg_rim;
}
entry:focus, spinbutton:focus {
  background-color: @lg_glass_hi;
  box-shadow: inset 0 0 0 2px $ring;
}
entry selection, spinbutton selection, textview text selection, label selection { background-color: @lg_selection; color: @lg_fg; }
entry image, spinbutton image { color: @lg_fg_dim; }
entry image:hover, spinbutton image:hover { color: @lg_fg; }
entry progress, spinbutton progress { border-color: @accent_color; }
entry.error, entry.error:focus, spinbutton.error, spinbutton.error:focus { box-shadow: inset 0 0 0 2px @error_color; }
entry.warning, entry.warning:focus, spinbutton.warning, spinbutton.warning:focus { box-shadow: inset 0 0 0 2px @warning_color; }
/* The field inside a spin button is a part of it, not a second box. */
spinbutton entry, spinbutton entry:focus { background-color: transparent; box-shadow: none; padding: 0; }
spinbutton button, spinbutton button:hover, spinbutton button:active, spinbutton button:disabled {
  border-radius: $r_s; box-shadow: none; background-image: none;
}
spinbutton button:hover { background-color: @lg_hover; }
spinbutton button:active { background-color: @lg_active; }
treeview entry { border-radius: 0; box-shadow: none; }
/* Search fields are capsules, every other field is a rounded rectangle. */
entry.search, searchentry { border-radius: 999px; }

/* ---- switches, checks, scales, progress ------------------------------------------------------------ */
switch {
  border-radius: 999px;
  background-color: @lg_glass_hi;
  background-image: none;
  border: none;
  box-shadow: inset 0 1px 2px 0 @lg_shadow, inset 0 0 0 1px @lg_edge;
}
switch:checked { background-color: @accent_bg_color; box-shadow: inset 0 0 0 1px $on_edge; }
switch slider {
  border-radius: 999px;
  border: none;
  background-color: #ffffff;
  background-image: linear-gradient(to bottom, #ffffff, #e9ebf2);
  box-shadow: inset 0 1px 0 #ffffff, 0 2px 6px 0 rgba(0, 0, 0, 0.45);
}
/* Check and radio buttons: one small glass box with our own mark, whatever the GTK 3 theme.
   Orchis makes them 40 px (24 px + 8 px padding, -8 px margin) and draws its own ring
   glyph, so our fill used to paint a big blue circle around it: reset the box and the mark.
   The marks are GTK 3's own built-in symbolic icons, recoloured to the text colour. */
check, radio {
  min-width: 14px; min-height: 14px; padding: 1px; margin: 0;
  border-radius: $r_check;
  background-color: @lg_glass_hi; background-image: none; border: none; outline-offset: 2px;
  /* A clear 1 px ring, so an empty box reads on any backdrop (the same as GTK 4). */
  box-shadow: inset 0 1px 2px 0 @lg_shadow, inset 0 0 0 1px alpha(@lg_fg, $check_line);
  color: @lg_fg;
  -gtk-icon-source: none; -gtk-icon-shadow: none; -gtk-icon-transform: none;
  transition: background-color 150ms ease-out, box-shadow 150ms ease-out;
  animation: none;
}
radio { border-radius: 999px; }
check:hover:not(:checked):not(:indeterminate), radio:hover:not(:checked):not(:indeterminate) {
  box-shadow: inset 0 1px 2px 0 @lg_shadow, inset 0 0 0 1px alpha(@lg_fg, $check_line_hover), inset 0 0 0 9px @lg_hover;
}
check:checked, radio:checked, check:indeterminate, radio:indeterminate {
  background-color: @accent_bg_color; color: @accent_fg_color;
  background-image: $on;
  box-shadow: $on_shadow;
}
check:checked { -gtk-icon-source: -gtk-recolor(url("resource:///org/gtk/libgtk/theme/Adwaita/assets/check-symbolic.svg")); }
radio:checked { -gtk-icon-source: -gtk-recolor(url("resource:///org/gtk/libgtk/theme/Adwaita/assets/bullet-symbolic.svg")); }
check:indeterminate, radio:indeterminate { -gtk-icon-source: -gtk-recolor(url("resource:///org/gtk/libgtk/theme/Adwaita/assets/dash-symbolic.svg")); }
/* Switched off. GTK 3 fades whole widgets only, never a box inside one, so its parts are fainter. */
check:disabled, radio:disabled {
  background-color: alpha(@lg_glass_hi, 0.5);
  box-shadow: inset 0 0 0 1px alpha(@lg_fg, $check_line_off);
}
check:checked:disabled, radio:checked:disabled, check:indeterminate:disabled, radio:indeterminate:disabled {
  background-color: alpha(@accent_bg_color, 0.5); background-image: none; box-shadow: none;
  color: alpha(@accent_fg_color, 0.75);
}
/* Room between the box and its label, and in menus, where themes pull the box sideways. */
checkbutton.text-button > check, radiobutton.text-button > radio { margin: 0 6px 0 2px; }
checkbutton.text-button, radiobutton.text-button { padding: 2px 0; }
popover modelbutton check.left, popover modelbutton radio.left,
menu menuitem check, menu menuitem radio { margin: 0 8px 0 0; }
popover modelbutton check.right, popover modelbutton radio.right { margin: 0 0 0 8px; }
treeview.view check, treeview.view radio { margin: 0; }
treeview.view check:selected:not(:checked):not(:indeterminate), treeview.view radio:selected:not(:checked):not(:indeterminate) { color: @lg_fg; }
scale trough, progressbar trough, levelbar trough {
  border-radius: 999px; border: none; background-image: none;
  background-color: @lg_glass_hi;
  box-shadow: inset 0 1px 2px 0 @lg_shadow, inset 0 0 0 1px @lg_edge;
}
scale trough { min-height: 6px; min-width: 6px; }
scale.horizontal trough, scale.horizontal highlight { min-height: 6px; }
scale.vertical trough, scale.vertical highlight { min-width: 6px; }
progressbar trough, progressbar progress { min-height: 6px; }
scale highlight, progressbar progress, levelbar block.filled {
  border-radius: 999px; border: none;
  background-color: @accent_bg_color;
  background-image: none;
  box-shadow: none;
}
scale fill { border: none; background-color: @lg_glass_hi; background-image: none; }
progressbar { color: @lg_fg_dim; }
levelbar block { border-color: transparent; }
levelbar block.empty { border-color: @lg_edge; }
scale slider {
  min-width: 18px; min-height: 18px; margin: -7px;
  border-radius: 999px; border: none;
  background-color: #ffffff;
  background-image: linear-gradient(to bottom, #ffffff, #e9ebf2);
  box-shadow: inset 0 1px 0 #ffffff, 0 2px 6px 0 rgba(0, 0, 0, 0.45);
}

/* Switched off: these fade as a whole, as they do in GTK 4. */
switch:disabled, scale:disabled, progressbar:disabled, levelbar:disabled, entry:disabled, spinbutton:disabled { opacity: 0.5; }
spinbutton:disabled button:disabled { color: inherit; }

/* ---- popovers and menus ----------------------------------------------------------------------------------- */
/* A popover has 12 px of room around it, for its arrow. A longer shadow ended in a straight line there:
   a grey box around every menu. */
popover.background, popover {
  border-radius: $pop_m;
  border: none;
  background-color: @popover_bg_color;
  color: @popover_fg_color;
  box-shadow: inset 0 1px 0 @lg_rim, inset 0 0 0 1px @lg_edge, 0 0 0 1px rgba(0, 0, 0, 0.30), 0 3px 8px 0 @lg_deep_shadow;
}
popover.background > box, popover > box { background-color: transparent; }
popover modelbutton { border-radius: $pop_xs; }
popover modelbutton:hover { background-color: @lg_glass_hi; }
menu, .menu, .context-menu {
  border-radius: $pop_m;
  border: none;
  padding: 6px;
  background-color: @popover_bg_color;
  color: @popover_fg_color;
  box-shadow: inset 0 1px 0 @lg_rim, inset 0 0 0 1px @lg_edge;
}
/* A menu and a tooltip lie in a window of their own, which draws their shadow: around their corners, not
   those of an app's window, and all of it, for a shadow of the menu itself ends at the edge of that
   window and left a darker square in each corner. (GTK gives everything in a tooltip some room, the
   shadow too, which then lay around it like a second, larger box.) */
.background.csd.popup > decoration, .background.csd.popup:backdrop > decoration {
  border-radius: $pop_m; margin: 0; padding: 0;
  box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.30), 0 12px 32px 0 @lg_deep_shadow;
}
tooltip.background.csd:not(.popup) { border-radius: $r_xs; }
tooltip.background.csd > decoration, tooltip.background.csd:backdrop > decoration {
  border-radius: $r_xs; margin: 0; padding: 0;
  box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.30), 0 6px 18px 0 @lg_deep_shadow;
}
/* gedit lays its search bar over the text, in the colour of a window: the text showed through. */
.gedit-search-slider {
  background-color: @popover_bg_color; background-image: none; color: @popover_fg_color;
  border: 1px solid @lg_divider; border-top: none; border-radius: 0 0 $r_m $r_m; padding: 6px; box-shadow: none;
}
/* What a field offers while you type, and the search in a list: small windows over the app that GTK
   gives no name, only a frame. It is solid, or the app's own text shows through the words in it. */
window.background:not(.csd) > frame {
  border-radius: $r_xs;
  background-color: @popover_bg_color;
  color: @popover_fg_color;
}
window.background:not(.csd) > frame > border { border: 1px solid @lg_divider; border-radius: $r_xs; }
window.background:not(.csd) > frame > box.vertical > scrolledwindow { border: none; background-color: transparent; }
window.background:not(.csd) > frame > box.vertical treeview.view:not(:selected) { background-color: transparent; color: @popover_fg_color; }
window.background:not(.csd) > frame > box.vertical treeview.view:selected { border-radius: $r_xs; }
/* No fill of their own: GIMP gives each one a grey tile, and round tiles close together look like beads. */
menu menuitem, .menu menuitem { background-color: transparent; border-radius: $pop_xs; padding: 6px 10px; }
menu menuitem:hover, .menu menuitem:hover { background-color: @lg_glass_hi; color: @popover_fg_color; }
menu separator, .menu separator { background-color: @lg_divider; }
/* The strips to scroll a menu that is taller than the screen. */
menu > arrow, .menu > arrow { background-color: @popover_bg_color; border-color: @lg_divider; color: @popover_fg_color; }
/* GTK fills the menu bar of a window behind others. */
menubar, .menubar { background-color: transparent; }
menubar > menuitem:hover, .menubar > menuitem:hover { background-color: @lg_hover; color: @lg_fg; border-radius: $pop_xs; box-shadow: none; }
.csd menu, .csd .menu { border-radius: $pop_m; }

/* ---- dialogs, tooltips, notifications ------------------------------------------------------------------------- */
/* The answers of a question are buttons of their own, as in GTK 4. GTK 3 themes join them into one
   bar along the lower edge, which the round corners would cut. */
messagedialog.csd .dialog-action-area { padding: 0 8px; }
messagedialog.csd .dialog-action-area.linked:not(.vertical) > button { border-radius: $r_s; margin: 0 4px 12px; padding: 5px 14px; }
/* GTK 3 never cuts what lies in a window to its round corners. The extension does it (corners.js),
   but the file dialog is right without it too: its panes paint nothing, the solid dialog shows. */
dialog filechooser, dialog filechooser placessidebar, dialog filechooser scrolledwindow, dialog filechooser .view { background-color: transparent; }
filechooser #pathbarbox, filechooser .dialog-action-box { border-color: @lg_divider; }
tooltip, tooltip.background {
  border-radius: $r_xs;
  border: none;
  background-color: @lg_tooltip;
  color: @lg_tooltip_fg;
  box-shadow: inset 0 1px 0 @lg_rim, inset 0 0 0 1px @lg_edge;
}
tooltip * { color: @lg_tooltip_fg; }
.app-notification, .osd {
  background-color: @lg_tooltip; color: @lg_tooltip_fg; text-shadow: none; -gtk-icon-shadow: none;
  box-shadow: inset 0 1px 0 @lg_rim, inset 0 0 0 1px @lg_edge, 0 10px 28px 0 @lg_deep_shadow; border: none;
}
.app-notification { border-radius: $r_s; }
.osd { background-color: @lg_osd; }
/* One fill, on the inner box: laid on twice, it was too strong for its text. */
infobar { background-color: transparent; border: none; }
infobar > revealer > box { background-color: alpha(@accent_bg_color, 0.55); border: none; }
infobar.warning > revealer > box { background-color: alpha(@lg_amber, 0.55); }
infobar.error > revealer > box { background-color: alpha(@destructive_bg_color, 0.55); }
infobar label { color: @lg_fg; }
infobar button label { color: inherit; }

/* ---- tabs ------------------------------------------------------------------------------------------------------------ */
notebook > header { background-color: transparent; box-shadow: inset 0 -1px 0 @lg_divider; border: none; }
notebook > header > tabs > tab { border-radius: $r_s $r_s 0 0; border: none; background-image: none; }
notebook > header > tabs > tab { color: @lg_fg; }
notebook > header > tabs > tab:hover { background-color: @lg_hover; }
notebook > header > tabs > arrow { background-color: transparent; background-image: none; border-color: transparent; box-shadow: none; color: @lg_fg_dim; }
notebook > header > tabs > arrow:hover { color: @lg_fg; }
notebook > header > tabs > arrow:disabled { color: @lg_fg_faint; }
/* The open tab: full-strength text and an accent line, so it reads in light and dark alike. */
notebook > header > tabs > tab:checked { color: @lg_fg; background-color: @lg_glass_hi; box-shadow: ${tile_lead}inset 0 -2px 0 @lg_accent; }
/* Tabs on the other sides round toward the page they open, with the accent line on that side. */
notebook > header.bottom { box-shadow: inset 0 1px 0 @lg_divider; }
notebook > header.left { box-shadow: inset -1px 0 0 @lg_divider; }
notebook > header.right { box-shadow: inset 1px 0 0 @lg_divider; }
notebook > header.bottom > tabs > tab { border-radius: 0 0 $r_s $r_s; }
notebook > header.left > tabs > tab { border-radius: $r_s 0 0 $r_s; }
notebook > header.right > tabs > tab { border-radius: 0 $r_s $r_s 0; }
notebook > header.bottom > tabs > tab:checked { box-shadow: ${tile_lead}inset 0 2px 0 @lg_accent; }
notebook > header.left > tabs > tab:checked { box-shadow: ${tile_lead}inset -2px 0 0 @lg_accent; }
notebook > header.right > tabs > tab:checked { box-shadow: ${tile_lead}inset 2px 0 0 @lg_accent; }
notebook > stack { background-color: @view_bg_color; }
/* The pages of an assistant are a notebook without tabs. */
assistant notebook > stack { background-color: transparent; }
stackswitcher button { border-radius: $r_s; }

/* ---- Nautilus-like file managers, path bars, scrollbars ----------------------------------------------------------------------- */
.path-bar button, pathbar button { border-radius: $r_s; }
/* The strip a scroll bar runs in stays clear, or there is a light one beside every dark list. */
scrollbar, scrolledwindow junction { background-color: transparent; border-color: transparent; border-image: none; }
scrollbar slider { border-radius: 999px; background-color: @lg_fg_faint; border: none; min-width: 6px; min-height: 6px; }
scrollbar.overlay-indicator:not(.hovering) slider { background-color: @lg_fg_dim; }
scrollbar trough { background-color: transparent; border: none; }

/* ---- calendars, keys, colours ------------------------------------------------------------------------------------------------- */
calendar { color: @lg_fg; border-color: @lg_edge; border-radius: $r_s; }
calendar.header { border-color: @lg_divider; }
calendar.button, calendar.highlight { color: @lg_fg_dim; }
calendar.button:hover { color: @lg_fg; }
calendar:indeterminate, calendar.button:disabled { color: @lg_fg_faint; }
calendar:selected { background-color: @accent_bg_color; color: @accent_fg_color; border-radius: $r_xs; }
.keycap { background-color: @lg_glass_hi; color: @lg_fg; border-color: @lg_edge; box-shadow: inset 0 -2px 0 @lg_divider; }
colorswatch overlay { border-color: rgba(0, 0, 0, 0.3); }
button.color colorswatch:only-child { box-shadow: none; }
colorswatch#add-color-button overlay {
  background-color: @lg_glass_hi; background-image: none; border-color: transparent; box-shadow: none;
  color: @lg_fg; text-shadow: none; -gtk-icon-shadow: none;
}
