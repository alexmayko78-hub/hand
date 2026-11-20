# Target notes

Reference text for the 20 controls in `testset/targets.csv`, for smoke tests and human reviewers. Each note describes a new window on this GNOME 50 / Ubuntu session (GNOME Shell 50.1). Sizes are the approximate sizes from the csv. These notes do not record a click.

On this machine `org.gnome.desktop.wm.preferences button-layout` is `:minimize,maximize,close`. In a GNOME headerbar the window buttons are therefore on the right, in this order: minimise (a short horizontal dash), maximise (a hollow square), close (an X). Close is the rightmost of the three. Builds checked for layout: Files (Nautilus) 50.2.2, Calculator 50.0, Settings 50.3, Text Editor 50.1, Terminal (Ptyxis) 50.1, Google Chrome 157.0.8103.78. Software (`gnome-software`) and Calendar (`gnome-calendar`) are not installed here.

## T01 Files - window close X (top-right)

**Window**: A new Files window is a split view. The left column is a sidebar titled Files, with a search button and a menu button in its header, and the places list below. The right column is the folder: back and forward, a path bar, a view control, and a new-folder button. A new window opens on the home folder. The current folder viewer preference is icon view, so the files are shown as a grid of icons.

**Control**: Top-right corner of the main headerbar, rightmost of the three window buttons. Approximate size 16 px. The glyph is an X.

**Visible change after a successful click**: A screenshot would show the Files window gone.

**Safety**: safe on a fresh instance

## T02 Calculator - window close X

**Window**: A compact Calculator window. The headerbar carries a mode menu (Basic, Advanced, Financial, Programming, Keyboard, Conversion), undo and redo, and a main menu. The default mode, and the mode set on this machine, is Basic: a display above a keypad.

**Control**: Top-right corner of the headerbar, rightmost of the three window buttons. Approximate size 16 px. The glyph is an X.

**Visible change after a successful click**: A screenshot would show the Calculator window gone.

**Safety**: safe on a fresh instance

## T03 Settings - window close X

**Window**: A wide split view. The sidebar is titled Settings and lists the panels, with search and a menu in its header. The right pane is the selected panel. On this machine the saved last panel is Network, and `show-development-warning` is true, so a development-version dialog may be in front of the window until it is dismissed. Which pane is actually in front on a fresh launch is unverified, check on the machine.

**Control**: Top-right corner of the window, rightmost of the three window buttons on the pane headerbar. Approximate size 16 px. The glyph is an X.

**Visible change after a successful click**: A screenshot would show the new Settings window gone. The click only closes that window.

**Safety**: safe on a fresh instance

## T04 Chrome - tab close x

**Window**: Google Chrome draws its own top chrome unless "Use system title bar and borders" is on. A window shows a tab strip across the top and a toolbar with the address bar under it. Which of those two frame modes this profile uses is unverified, check on the machine. A launch can restore tabs that were already open.

**Control**: A small x at the trailing end of a tab, on the tab strip. Approximate size 14 px. It is drawn on the active tab; on other tabs it is often shown when the pointer is over the tab. Whether a restored tab or a single New Tab is in front is unverified, check on the machine.

**Visible change after a successful click**: A screenshot would show that tab removed and another tab selected. If it was the only tab, the window would be gone as well.

**Safety**: skip in automated runs (real Chrome tab)

## T05 Chrome - window close X

**Window**: Same Chrome window as T04. The window buttons sit at the top-right: on Chrome's own frame they sit at the end of the tab strip; with the system title bar they sit in the separate title bar above the tabs. Which frame this profile uses is unverified, check on the machine.

**Control**: The rightmost window button, an X. Approximate size 16 px. In Chrome's own frame the order is still a dash, a square, then the X.

**Visible change after a successful click**: A screenshot would show that Chrome window gone, including any tabs it held.

**Safety**: skip in automated runs (real Chrome window)

## T06 Terminal - window close X

**Window**: The Terminal app on this Ubuntu is Ptyxis. A new window is one libadwaita window with a headerbar and a single shell page. The tab bar stays hidden while there is only one tab. The headerbar starts with a new-tab plus and a profile menu, and ends with the main menu (hamburger) and a "Show Open Tabs" button (a grid of four squares), then the window buttons.

**Control**: Top-right corner of the headerbar, rightmost of the three window buttons. Approximate size 16 px. The glyph is an X.

**Visible change after a successful click**: A screenshot would show the new Terminal window gone. If a foreground command were running, a confirm dialog could be in front instead. An idle new window is the case where the window itself would disappear. The click only closes that window.

**Safety**: safe on a fresh instance

## T07 Files - minimise button

**Window**: Same new Files window as T01: sidebar titled Files on the left, home folder in icon view on the right, window buttons at the top-right.

**Control**: The leftmost of the three window buttons, immediately left of the maximise square. Approximate size 16 px. The glyph is a short horizontal dash.

**Visible change after a successful click**: A screenshot of the work area would show the Files window gone from the screen, minimised.

**Safety**: safe on a fresh instance

## T08 Files - maximise button

**Window**: Same new Files window as T01.

**Control**: The middle of the three window buttons, between the dash and the X. Approximate size 16 px. The glyph is a hollow square.

**Visible change after a successful click**: A screenshot would show the Files window filling the work area.

**Safety**: safe on a fresh instance

## T09 Calculator - digit button 7

**Window**: Same Calculator window as T02, in Basic mode. Under the display is a keypad. The top keypad row is C, superscript, subscript, divide, and mod. The next row begins with the digit keys.

**Control**: The key labelled 7, at the left of that second keypad row. The keys continuing to its right on the same row are 8, 9, and multiply. Approximate size 28 px. It is a rectangular key with the numeral 7. In another mode the 7 key is still present, but this machine is set to Basic.

**Visible change after a successful click**: A screenshot would show the digit 7 in the display above the keypad.

**Safety**: safe on a fresh instance

## T10 Settings - Wi-Fi row toggle

**Window**: Same Settings window as T03. The Wi-Fi control is on the Wi-Fi panel, reached from the sidebar. The saved last panel on this machine is Network, so a launch may open on Network and the Wi-Fi row will not be on screen until Wi-Fi is selected. A development-version dialog may also be in front. Unverified which of those is showing on a plain launch, check on the machine.

**Control**: On the Wi-Fi panel, a row titled Wi-Fi with a switch at the trailing end of the row. Approximate size 36 px. The switch is a sliding toggle. An Airplane Mode switch is a separate row on the same panel. Under the Wi-Fi row are Saved Networks, Connect to Hidden Network, and Turn On Wi-Fi Hotspot. When Wi-Fi is on, a Visible Networks list follows; when it is off, the pane shows a "Wi-Fi Off" status.

**Visible change after a successful click**: A screenshot would show the switch on the other side of its track. The pane would show either the Visible Networks list or the "Wi-Fi Off" status.

**Safety**: skip in automated runs (Wi-Fi toggle)

## T11 Chrome - new tab + button

**Window**: Same Chrome window as T04. The tab strip runs along the top. Existing tabs may already be restored.

**Control**: A plus button at the trailing end of the last tab, before the window buttons. Approximate size 16 px. The glyph is a plus sign.

**Visible change after a successful click**: A screenshot would show an added tab, with the New Tab page in the content area.

**Safety**: skip in automated runs (real Chrome tab)

## T12 Chrome - bookmark star in address bar

**Window**: Same Chrome window as T04. The address bar is the rounded field in the toolbar under the tab strip.

**Control**: A star at the trailing end inside the address bar. Approximate size 16 px. An outline star is an unbookmarked page; a filled star is a bookmarked page. On the New Tab page the star is often hidden or inactive until a normal page is loaded. Whether it is visible in the window Chrome opens here is unverified, check on the machine.

**Visible change after a successful click**: A screenshot would show the bookmark bubble open from the address bar, and the star filled if the page was not already bookmarked.

**Safety**: skip in automated runs (real Chrome bookmarks)

## T13 Files - view toggle (grid/list) icon

**Window**: Same new Files window as T01, opening on the home folder. The current preference is icon view, so the folder contents are a grid of icons.

**Control**: The view control in the main headerbar, to the left of the new-folder button and the window buttons. It is a split button. The main part toggles grid and list. The arrow opens view options (zoom, sort, hidden files). Approximate size 20 px. In icon view the glyph is four squares (a 2×2 grid) and the tooltip is Grid View. In list view the glyph is three rows of a small square plus a line, and the tooltip is List View.

**Visible change after a successful click**: A screenshot would show the home folder switched between the icon grid and a list with name, size, and modified columns, and the split-button glyph switched with it.

**Safety**: safe on a fresh instance

## T14 Text Editor - window close X

**Window**: A Text Editor window. The headerbar has an Open button and a new-tab plus on the left, the document title in the centre, and a menu plus a document-properties button on the right, then the window buttons. With no restored document the body is a status page titled "Open a Document" and a New Empty File button. Session restore is on by default, and it is on for this machine, so a launch may instead show previously opened documents. Unverified which of those this launch shows, check on the machine.

**Control**: Top-right corner of the headerbar, rightmost of the three window buttons. Approximate size 16 px. The glyph is an X.

**Visible change after a successful click**: A screenshot would show the Text Editor window gone. If a restored document had unsaved edits, a screenshot could show a save dialog in front of the window instead.

**Safety**: safe on a fresh instance

## T15 Software - window close X

**Window**: The `gnome-software` package is not installed on this machine. The store app that is installed is App Center (the `snap-store` snap). How that window looks just after it opens is unverified, check on the machine. Ubuntu still places the window buttons on the right of the frame.

**Control**: The close control is the rightmost window button, an X, at the top-right of the window. Approximate size 16 px. Its exact position inside the App Center frame is unverified, check on the machine.

**Visible change after a successful click**: A screenshot would show that Software window gone.

**Safety**: skip in automated runs (Software may hold user data)

## T16 Calendar - window close X

**Window**: `gnome-calendar` is not installed on this machine. Unverified, check on the machine. A GNOME Calendar window is a month grid with a headerbar for the month title, previous and next, and the view switch, and the window buttons on the right.

**Control**: Top-right of the headerbar, rightmost of the three window buttons. Approximate size 16 px. The glyph is an X. Exact placement on this machine is unverified, check on the machine.

**Visible change after a successful click**: A screenshot would show the Calendar window gone.

**Safety**: skip in automated runs (Calendar may hold user data)

## T17 Chrome - extension puzzle icon

**Window**: Same Chrome window as T04. The toolbar to the right of the address bar holds extension icons and the Chrome menu (three vertical dots).

**Control**: A puzzle-piece icon on that toolbar, the extensions button. Approximate size 16 px. Chrome hides it in the menu when the toolbar is full or the button has been removed. Whether it is visible on this profile is unverified, check on the machine.

**Visible change after a successful click**: A screenshot would show the extensions menu open under that icon.

**Safety**: skip in automated runs (real Chrome extensions)

## T18 Settings - window minimise button

**Window**: Same Settings window as T03, including the possible development-version dialog and the Network panel restored as the last panel.

**Control**: The leftmost of the three window buttons on the pane headerbar. Approximate size 16 px. The glyph is a short horizontal dash.

**Visible change after a successful click**: A screenshot of the work area would show the new Settings window gone from the screen, minimised. The click only minimises that window.

**Safety**: safe on a fresh instance

## T19 Files - sidebar item (Home) centre

**Window**: Same new Files window as T01. The places list is the left sidebar under the Files header. A new window opens on the home folder, so the Home row is the selected place and the path bar shows Home.

**Control**: The centre of the Home row in that sidebar. The row shows a house icon and the label Home. Approximate size 60 px. This is the large-target control in the csv.

**Visible change after a successful click**: A screenshot would show the Home row selected and the home folder in the main pane. When the window already opened there, the pane can look the same.

**Safety**: safe on a fresh instance

## T20 Calculator - window minimise button

**Window**: Same Calculator window as T02, Basic mode, display above the keypad, window buttons at the top-right.

**Control**: The leftmost of the three window buttons. Approximate size 16 px. The glyph is a short horizontal dash.

**Visible change after a successful click**: A screenshot of the work area would show the Calculator window gone from the screen, minimised.

**Safety**: safe on a fresh instance

## Safety summary

| target_id | app | safety class |
| --- | --- | --- |
| T01 | Files | safe on a fresh instance |
| T02 | Calculator | safe on a fresh instance |
| T03 | Settings | safe on a fresh instance |
| T04 | Chrome | skip in automated runs (real Chrome tab) |
| T05 | Chrome | skip in automated runs (real Chrome window) |
| T06 | Terminal | safe on a fresh instance |
| T07 | Files | safe on a fresh instance |
| T08 | Files | safe on a fresh instance |
| T09 | Calculator | safe on a fresh instance |
| T10 | Settings | skip in automated runs (Wi-Fi toggle) |
| T11 | Chrome | skip in automated runs (real Chrome tab) |
| T12 | Chrome | skip in automated runs (real Chrome bookmarks) |
| T13 | Files | safe on a fresh instance |
| T14 | Text Editor | safe on a fresh instance |
| T15 | Software | skip in automated runs (Software may hold user data) |
| T16 | Calendar | skip in automated runs (Calendar may hold user data) |
| T17 | Chrome | skip in automated runs (real Chrome extensions) |
| T18 | Settings | safe on a fresh instance |
| T19 | Files | safe on a fresh instance |
| T20 | Calculator | safe on a fresh instance |
