# ZMK Config for Charybdis 4x6 — Trackball Acceleration & Caret Mode

ZMK firmware configuration for the **Charybdis 4x6** split ergonomic keyboard with PMW3610 trackball, running on **nice!nano v2** controllers.

**Tested with ZMK main (March 2026) / Zephyr 4.1**

**Layout cheatsheet (in Russian):** https://krapukhin.github.io/zmk-for-charybdis/

**Local layout editor:** run `python3 tools/keymap-editor.py` from this checkout and open
<http://127.0.0.1:8765/>. The first run downloads a pinned copy of
[Custom Keymap](https://github.com/Kit-314/customkeymap) (MIT). The editor loads the current
Charybdis keymap and geometry on startup and opens BASE. The buttons above the keyboard
switch layers, and **Текст .keymap** opens the source. **Сохранить .keymap** writes the displayed
project keymap to `config/charybdis.keymap` on disk, without a commit. If the file changed on
disk after you opened the editor, download your draft before refreshing the page.
Pull the branch before editing. After saving, run `python3 notes/check_keymap.py` and review
`git diff -- config/charybdis.keymap` before committing.

---

## Pointer Acceleration

Pointer curve for the trackball: a barely moving ball is slowed down for precise aiming, normal movement has a stable multiplier, and a fast roll is amplified up to a configurable maximum. The algorithm has these zones:

```
speed < crawl       ->  the slow-zone multiplier is scaled further down, fading out by 2 x crawl
speed < slow        ->  smooth rise from min to mid
slow <= speed <= low ->  multiplier = mid  (stable middle)
low < speed < high  ->  ramp from mid to max, shape selectable
speed >= high       ->  multiplier = max
```

The ramp shape is a Kconfig choice — linear, quadratic (default), or smoothstep. A fourth option, `PMW3610_ACCEL_CURVE_POWER`, replaces the zones with one formula (see below):

| speed, counts/ms | 3 | 5 | 8 | 10 |
|---|---|---|---|---|
| at 600 CPI, mm/s | 127 | 212 | 339 | 423 |
| linear | 2.07 | 3.71 | 6.16 | 7.80 |
| **quadratic** | 1.35 | 2.17 | 4.93 | 7.80 |
| smoothstep | 1.53 | 3.32 | 6.78 | 7.80 |

Quadratic keeps the multiplier near the middle value well past the low threshold, so slow and medium movements stay honest and only a genuinely fast roll gets the big gain. Smoothstep sits close to linear in the middle but has no kink at either threshold. Set `CONFIG_PMW3610_ACCEL_CURVE_LINEAR=y` / `_QUADRATIC=y` / `_SMOOTHSTEP=y` — exactly one.

Sub-pixel accumulation prevents precision loss on small deltas, and speed is calculated as counts/ms (delta / time between polls) for stable behavior regardless of polling rate.

**Power curve.** `CONFIG_PMW3610_ACCEL_CURVE_POWER=y` uses `mult = max * (speed / high) ^ exp`, limited to a floor and `max`. The published builds use `POWER_EXP=85`, `POWER_MIN_MULT=2`, `REST_DT_MS=41`, `HIGH_SPEED=880` and `MAX_MULT=700`. To change only the ceiling, adjust `high` along with `max`. To go back to zones, select `CONFIG_PMW3610_ACCEL_CURVE_QUADRATIC=y` and restore the values of `HIGH_SPEED` and `MAX_MULT` below. [Speed measurements and curve comparison](trackball_speed_research.md).

**Zone curve settings** in [`charybdis_right.conf`](config/boards/shields/charybdis/charybdis_right.conf):

```conf
CONFIG_PMW3610_ACCEL_ENABLED=y
CONFIG_PMW3610_ACCEL_MIN_MULT=30       # 0.3x for a barely moving ball
CONFIG_PMW3610_ACCEL_MID_MULT=125      # 1.25x stable middle
CONFIG_PMW3610_ACCEL_CRAWL_MULT=50     # the very slowest motion is half as fast again (100 = off)
CONFIG_PMW3610_ACCEL_CRAWL_SPEED=14    # 0.14 counts/ms (~6 mm/s) — below this in full, gone by ~12 mm/s
CONFIG_PMW3610_ACCEL_SLOW_SPEED=75     # 0.75 counts/ms (~32 mm/s) — multiplier reaches the middle here
CONFIG_PMW3610_ACCEL_LOW_SPEED=200     # 2.0 counts/ms (~85 mm/s) — acceleration starts above this
CONFIG_PMW3610_ACCEL_HIGH_SPEED=1000   # 10.0 counts/ms (~423 mm/s) — above this, max acceleration
CONFIG_PMW3610_ACCEL_MAX_MULT=780      # 7.8x max multiplier (do not exceed ~15x, see CLAUDE.md)
```

(Values are x100 because Kconfig doesn't support floats.)

**Tuning tips:**
- Cursor accelerates too aggressively -> increase `ACCEL_HIGH_SPEED` or decrease `ACCEL_MAX_MULT`
- Slow movements already feel accelerated -> increase `ACCEL_LOW_SPEED`
- Slow aiming should be slower or faster -> change `ACCEL_MIN_MULT`
- Only the very slowest motion should change -> change `ACCEL_CRAWL_MULT`
- The cursor overall should be a bit faster or slower -> change `ACCEL_MID_MULT` (in the dongle build also rescale the scroll divisor and caret threshold in `charybdis_dongle.overlay`)
- Turn the host's own pointer acceleration off first, otherwise two curves stack
- Not enough difference between slow and fast -> increase `ACCEL_MAX_MULT`

In the direct-BLE build the curve only applies to MOVE mode — Snipe, Scroll, and Caret are unaffected. In the dongle build it shapes them too, because the half that runs the curve doesn't know the active layer.

### How to add acceleration to your own ZMK trackball build

All acceleration code lives in the vendored PMW3610 driver — three files:

| File | What was added |
|------|---------------|
| [`zmk-pmw3610-driver-main/Kconfig`](zmk-pmw3610-driver-main/Kconfig) | `PMW3610_ACCEL_*` config options |
| [`zmk-pmw3610-driver-main/src/pixart.h`](zmk-pmw3610-driver-main/src/pixart.h) | `accel_remainder_x/y`, `last_move_time` fields in `struct pixart_data` |
| [`zmk-pmw3610-driver-main/src/pmw3610.c`](zmk-pmw3610-driver-main/src/pmw3610.c) | `apply_acceleration()` function + call before HID report |

To port to your build:
1. Copy the `#ifdef CONFIG_PMW3610_ACCEL_ENABLED` blocks from those three files
2. Add `CONFIG_PMW3610_ACCEL_ENABLED=y` and tuning parameters to your shield's `.conf`
3. That's it — no overlay or devicetree changes needed

---

## Caret Mode — Trackball as Text Cursor

Caret mode turns the trackball into arrow keys — roll the ball to move the text cursor in any editor, browser input, or terminal. No need to reach for arrow keys or the mouse.

Roll left/right to move character by character, up/down to move line by line. Particularly useful for Vim users or precise text editing.

**How to use:** hold the left thumb key 50 (NAV layer) and roll the ball. On the same layer S/D/F are Alt/Cmd/Shift, so Shift + ball selects text and Alt + ball jumps by words.

**Implementation:** `caret-layers = <4>` in [`charybdis_right.overlay`](config/boards/shields/charybdis/charybdis_right.overlay). Sensitivity is controlled by `CONFIG_PMW3610_CARET_TICK=20` in [`charybdis_right.conf`](config/boards/shields/charybdis/charybdis_right.conf) (lower = more responsive).

### How to add caret mode to your own ZMK trackball build

The caret mode logic is built into the vendored PMW3610 driver. To port:

1. In your shield's `.overlay`, add `caret-layers = <N>;` to the trackball node (where N is your caret layer index)
2. In your shield's `.conf`, set `CONFIG_PMW3610_CARET_TICK=20` (adjust to taste)
3. Add a layer in your `.keymap` at index N — the layer content doesn't matter for arrow key generation, but you can put extra bindings there
4. Bind a key to `&lt N <key>` to activate the caret layer on hold

---

## Auto Mouse Layer

Moving the trackball automatically raises a mouse layer: `H` = right click, `J` = left click, `N` = middle click, **hold `K` = snipe, hold `L` = scroll**, either Space = back to letters right away (no space is typed). There is no timeout: the layer stays up until you press Space or a key outside the list below (any other letter, Shift, Enter, a layer thumb), so you always know which mode you are in. Nothing is held to get there — you roll the ball, click, press Space, and keep typing. While the ball has not moved, `K` and `L` are plain letters with no delay.

Built on ZMK's upstream [`&zip_temp_layer`](https://zmk.dev/docs/keymaps/input-processors/temp-layer) input processor, configured in [`charybdis_right.overlay`](config/boards/shields/charybdis/charybdis_right.overlay) (and identically in the dongle overlay):

```dts
&trackball_listener {
    input-processors = <&zip_temp_layer 1 0>;   // layer 1, 0 = no timeout
};

&zip_temp_layer {
    require-prior-idle-ms = <200>;
    excluded-positions = <24 30 31 32 33 42 48 49 52 53>;
};
```

**Tuning:**
- Prefer a layer that drops by itself -> replace the `0` with a timeout in ms after the ball stops, e.g. `800`
- Layer pops up while touch-typing -> raise `require-prior-idle-ms` to 300

### Traps worth knowing

**1. The layer index is load-bearing.** The auto mouse layer must sit at a *lower* index than the snipe / scroll / NAV (caret) layers. The PMW3610 driver selects the trackball mode from `zmk_keymap_highest_layer_active()` — only the topmost active layer. Put the mouse layer above them and holding `L` for scroll leaves the mouse layer on top, so the driver never leaves cursor mode and scroll / snipe / caret quietly stop working while the ball is moving. Nothing fails at build time. That is why the mouse layer is index 1.

**2. `excluded-positions` is inverted.** Listed positions do **not** dismiss the layer; every other key does. And if the list is *empty*, no key dismisses the layer at all — only the timeout. The list here holds the three click keys (so clicking doesn't dismiss the layer under your own finger), the snipe/scroll holders `K`/`L`, and Ctrl / Cmd / Alt (so those modifier-clicks survive). `K` and `L` *must* be listed — otherwise pressing them dismisses the layer before `&mo` resolves and you get a letter. Space is listed too, so that its `&to 0` on the mouse layer runs instead of a plain space. Shift, Enter and the layer thumbs are deliberately left out: pressing them means you're back to typing. Shift then works as Shift, so a capital right after the mouse comes out right; the price is that shift-click needs Shift held *before* touching the ball.

**3. Clicks are duplicated on the snipe and scroll layers.** The snipe override on the listener has no `process-next`, so while snipe is active `&zip_temp_layer` doesn't run and a timeout, if one is set, isn't refreshed — the mouse layer can disappear during careful aiming. If the snipe layer were all-transparent, `J` under a held `K` would then type `j`. So snipe and scroll carry their own `H`/`J`/`N` clicks; with no timeout they are only a safeguard.

**4. No `require-prior-idle-ms` on the thumb layer-taps.** It is great for layer-taps on letters, but on a thumb it means "if a letter was typed just before, resolve as tap": hold NUM right after a letter and you get an Enter instead of the number layer. (The Backspace/Hyper thumb is the deliberate exception — there, resolving as Backspace right after typing is exactly what you want.)

### How to add this to your own ZMK trackball build

1. Add a mouse layer to your keymap at an index **below** your trackball-mode layers — everything on it `&trans` except the click keys (and `&mo` into your mode layers, if you want them here)
2. Point the processor at it: `input-processors = <&zip_temp_layer N 800>;` on your input listener (`800` = drop 800 ms after the ball stops, `0` = no timeout)
3. Set `excluded-positions` to your click keys, any `&mo` keys on that layer and your modifiers, and `require-prior-idle-ms` to ~200
4. Make sure `#include <input/processors.dtsi>` is in your overlay

If your driver has its own automouse (the PMW3610 one does, via `automouse-layer`), leave it disabled — running both at once conflicts.

---

## Breaking Change: ZMK Board Variant System

ZMK introduced a board variant system that **broke existing builds**. The nice_nano board must now be specified as:

```yaml
# build.yaml — OLD (broken)
board: nice_nano@2.0.0

# build.yaml — NEW (working)
board: nice_nano@2.0.0/nrf52840/zmk
```

The `/nrf52840/zmk` variant loads ZMK-specific defconfig that sets `CONFIG_ZMK_BLE=y`. Without it, the split BLE role detection fails entirely — you get linker errors for keymap/event functions, and the firmware won't compile.

If you see errors about `ZMK_SPLIT_ROLE_CENTRAL` or missing `keymap.c` symbols after updating ZMK, this is likely the cause.

---

## Features

- **7 layers, all on the thumbs** — BASE, auto mouse, snipe, scroll, NAV, NUM, FUN. No layer-taps or mod-taps on letters, so typing never waits on a hold-tap decision
- **Mac-style modifiers** — Cmd under the left thumb, Ctrl/Esc on the left pinky, Shift on both pinkies; double-tap Shift for Caps Word
- **Hyper key** on the right thumb (hold Backspace) for app-launch shortcuts
- **Pointer acceleration** — plateau-style acceleration in the PMW3610 driver
- **4 trackball modes** — normal cursor, scroll wheel, precision snipe, and text caret
- **Auto mouse layer** — moving the ball raises a click layer automatically; hold `K`/`L` on it for snipe/scroll
- **Vendored PMW3610 driver** — works with the 3-wire SDIO hardware wiring found on this keyboard
- **Combos** for `-` `=` `]` `\`, guarded against firing while typing, and a ZMK Studio unlock
- **ZMK Studio** support for live keymap editing over USB
- RGB underglow support (disabled by default)

---

## Keymap

> The keymap is edited both by hand and via the keymap editor (commits from `keymap-editor[bot]`) — `config/charybdis.keymap` is always the source of truth; this section is a snapshot of it. Run `python3 notes/check_keymap.py` after any change: it checks layer numbers across the keymap and both overlays.

### Base Layer

```
┌──────┬──────┬──────┬──────┬──────┬──────┐       ┌──────┬──────┬──────┬──────┬──────┬──────┐
│  `   │  1   │  2   │  3   │  4   │  5   │       │  6   │  7   │  8   │  9   │  0   │ BKSP │
├──────┼──────┼──────┼──────┼──────┼──────┤       ├──────┼──────┼──────┼──────┼──────┼──────┤
│ TAB  │  Q   │  W   │  E   │  R   │  T   │       │  Y   │  U   │  I   │  O   │  P   │  [   │
├──────┼──────┼──────┼──────┼──────┼──────┤       ├──────┼──────┼──────┼──────┼──────┼──────┤
│CTL/ES│  A   │  S   │  D   │  F   │  G   │       │  H   │  J   │  K   │  L   │  ;   │  '   │
├──────┼──────┼──────┼──────┼──────┼──────┤       ├──────┼──────┼──────┼──────┼──────┼──────┤
│SHIFT*│  Z   │  X   │  C   │  V   │  B   │       │  N   │  M   │  ,   │  .   │  /   │SHIFT*│
└──────┴──────┴──────┼──────┼──────┼──────┤       ├──────┼──────┼──────┴──────┴──────┴──────┘
                     │SPACE │ CMD  │ NAV  │       │ BKSP │SPACE │
                     │      │      │ /TAB │       │/HYPR │      │
                     └──────┼──────┼──────┤       ├──────┼──────┘
                            │ ALT  │ FUN  │       │ NUM  │
                            │      │/LANG │       │/ENTR │
                            └──────┴──────┘       └──────┘
```

- `CTL/ES` — hold = Ctrl, tap = Esc. `SHIFT*` — hold = Shift, double tap = Caps Word (`MY_CONST`, a space ends it).
- `NAV/TAB`, `FUN/LANG`, `NUM/ENTR` — hold = layer, tap = the key.
- `BKSP/HYPR` — tap = Backspace, hold = Hyper (Ctrl+Alt+Shift+Super) for app-launch shortcuts such as Hyper+T. Right after typing a letter it is always Backspace, so a fast roll cannot launch an app. `LANG` is `Ctrl+Space`: macOS switches to the previous input source, Ubuntu (through its Ctrl/Win swap) sees Super+Space and switches layout.
- Cmd (left thumb) + Space (right thumb) = Spotlight, as on a Mac.
- The auto mouse layer is not on any key — the trackball raises it.

### Thumb keys and tap/hold tuning

- Layer thumbs (`&lt`): `balanced` flavor, `tapping-term-ms = 200`, `quick-tap-ms = 175` (tap then hold = auto-repeat of Tab/Enter), no `require-prior-idle-ms` (see trap 4 above).
- Backspace/Hyper (`hyper_bspc`): same, plus `require-prior-idle-ms = 150`. To repeat Backspace after a pause: tap, then press and hold.
- Ctrl/Esc (`&mt`): `balanced`, 200, 175. If Ctrl+C sometimes comes out as `Esc c`, switch it to `hold-preferred`.

### Combos (simultaneous keypresses)

| Keys | Output | Notes |
|------|--------|-------|
| `U` + `I` | `-` | |
| `I` + `O` | `=` | |
| `O` + `P` | `]` | gives `ъ` in the Russian layout |
| `[` + `'` | `\` | gives `ё` in the macOS "Russian" layout |
| `` ` `` + `BKSP` | ZMK Studio unlock | Lets ZMK Studio write keymap changes over USB |

The four symbol combos need a short pause before them: they don't fire within 100 ms of another (non-modifier) key, so rolls like `-tion` or `stop` stay letters. All combos work on the base layer only — not while NAV/NUM/FUN or the auto mouse layer is on top.

### Layer Reference

| # | Name | How to activate | Description |
|---|------|----------------|-------------|
| 0 | BASE | — | QWERTY, plain letters |
| 1 | **MOUSE** | **Automatic** — moving the trackball | Clicks on `H`/`J`/`N`, hold `K` = snipe, hold `L` = scroll, Space = back to letters; no timeout, stays up until Space or another letter |
| 2 | SNIPE | Hold `K` while the mouse layer is up | Precision cursor; clicks stay on `H`/`J`/`N` |
| 3 | SCROLL | Hold `L` while the mouse layer is up | Ball → scroll wheel; clicks stay on `H`/`J`/`N` |
| 4 | **NAV** | Hold left thumb 50 (tap = Tab) | Arrows on HJKL, Home/End/PgUp/PgDn, word jumps, tabs, window tiling, VS Code back/forward; **ball moves the text cursor** |
| 5 | NUM | Hold right thumb 55 (tap = Enter) | Numpad on the left hand, modifiers on the right |
| 6 | FUN | Hold left thumb 54 (tap = language) | F1–F12, Bluetooth, media, brightness, Print Screen, bootloader |

### Trackball Modes

| Mode | Activate | Behavior |
|------|----------|----------|
| **Normal** | default | Mouse cursor with a speed-dependent curve (about 60 effective CPI at a crawl, up to 4200 on a hard flick); raises the auto mouse layer |
| **Snipe** | Move the ball, then hold `K` | Low-speed precision (200 CPI halved to 100 effective), no acceleration |
| **Scroll** | Move the ball, then hold `L` | Ball controls the scroll wheel |
| **Caret** | Hold left thumb 50 (NAV), then roll | **Ball moves the text cursor (arrow keys)**. The thumb is a layer-tap, so press it a moment before rolling |

### Mouse Layer (automatic)

```
┌────┬────┬────┬────┬────┬────┐  ┌─────┬─────┬─────┬─────┬────┬────┐
│    │    │    │    │    │    │  │RClk │LClk │SNIPE│SCROL│    │    │   ← H J K L (hold K / L)
├────┼────┼────┼────┼────┼────┤  ├─────┼─────┼─────┼─────┼────┼────┤
│    │    │    │    │    │    │  │MClk │     │     │     │    │    │   ← N
└────┴────┴────┴────┴────┴────┘  └─────┴─────┴─────┴─────┴────┴────┘
                         (home row and bottom row only; everything else types normally)
```

### NAV Layer (hold left thumb 50)

Shortcuts are written for **Ubuntu**, where the keyboard is used most of the time (GNOME has `ctrl:swap_lwin_lctl`, so in the keymap `LG(x)` means Ctrl+x and `LC(x)` means Super+x on Ubuntu).

```
┌────┬────┬────┬────┬────┬────┐  ┌────┬────┬────┬────┬────┬────┐
│    │Win`│Tab←│Tab→│    │    │  │Home│PgDn│PgUp│End │^⌫  │^Del│
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │Back│Alt │Ctrl│Shft│Fwd │  │ ←  │ ↓  │ ↑  │ →  │Del │    │
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │Win←│Max │Win→│Mon←│Mon→│  │^Hom│ ^← │ ^→ │^End│    │    │
└────┴────┴────┴────┴────┴────┘  └────┴────┴────┴────┴────┴────┘
                         ball = text cursor (caret mode)
```

- Right hand: arrows on HJKL; Home / PgDn / PgUp / End above them; below — start of file, word left, word right, end of file. `^⌫` / `^Del` delete a word left / right.
- ``Win` `` — next window of the same app (Super+`` ` ``). `Tab←` / `Tab→` previous / next tab (Ctrl+PgUp / PgDn — Chrome, VS Code, WezTerm). `Back` / `Fwd` — VS Code go back / forward (Ctrl+Alt+- / Ctrl+Shift+-).
- `Alt` / `Ctrl` / `Shft` are held with the ball: Shift + ball selects text, Ctrl + ball jumps by words, Alt + ball in VS Code moves lines up/down.
- `Win←` / `Win→` tile the window to the left / right half, `Max` toggles maximize, `Mon←` / `Mon→` move it to the left / right monitor.

### NUM Layer (hold right thumb 55)

```
┌────┬────┬────┬────┬────┬────┐  ┌────┬────┬────┬────┬────┬────┐
│    │ [  │ 7  │ 8  │ 9  │ ]  │  │    │    │    │    │    │    │
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │ ;  │ 4  │ 5  │ 6  │ =  │  │    │ ⇧  │ ⌘  │ ⌥  │ ⌃  │    │
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │ ~  │ 1  │ 2  │ 3  │ /  │  │    │    │    │    │    │    │
└────┴────┴────┴────┴────┴────┘  └────┴────┴────┴────┴────┴────┘
                 thumbs: 0  -  ·  |  .
```

Thumbs on NUM: `0` (48), `-` (49), `.` (53).

### FUN Layer (hold left thumb 54)

```
┌────┬────┬────┬────┬────┬────┐  ┌────┬────┬────┬────┬────┬────┐
│ F1 │ F2 │ F3 │ F4 │ F5 │ F6 │  │ F7 │ F8 │ F9 │F10 │F11 │F12 │
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │BT0 │BT1 │BT2 │BT3 │BT4 │  │Prev│Play│Next│Vol-│Vol+│PrSc│
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │CLR*│    │CLR │    │BT→ │  │Bri-│Bri+│Mute│    │    │    │
├────┼────┼────┼────┼────┼────┤  ├────┼────┼────┼────┼────┼────┤
│    │Boot│    │    │    │    │  │    │    │    │    │    │Stud│
└────┴────┴────┴────┴────┴────┘  └────┴────┴────┴────┴────┴────┘
```

`BT0`–`BT4` select a Bluetooth profile, `BT→` next profile, `CLR` clears the current profile, **`CLR*` clears all pairings**. `PrSc` is Print Screen (GNOME's screenshot UI). `Boot` puts the *left* half into the bootloader (the key lives on the left half); `Stud` is ZMK Studio unlock.

---

## File Structure

```
config/
├── charybdis.keymap                         # All layers and key bindings
├── charybdis.conf                           # Global settings (BT, debounce, sleep)
├── west.yml                                 # ZMK dependency manifest
└── boards/shields/charybdis/
    ├── charybdis.dtsi                       # Shared: matrix transform, kscan rows
    ├── charybdis_left.overlay               # Left half: columns, RGB
    ├── charybdis_left.conf                  # Left half config
    ├── charybdis_right.overlay              # Right half: SPI pins, trackball, RGB
    ├── charybdis_right.conf                 # Right half: PMW3610 + acceleration settings
    ├── charybdis.zmk.yml                    # Shield metadata
    ├── Kconfig.shield / Kconfig.defconfig   # Kconfig shield definitions
zmk-pmw3610-driver-main/                    # Vendored PMW3610 driver (local copy)
├── Kconfig                                 #   acceleration config options here
├── src/pixart.h                            #   data structures (accel state)
├── src/pmw3610.c                           #   driver + acceleration logic
build.yaml                                  # GitHub Actions build matrix
.github/workflows/build.yml                 # CI workflow
notes/check_keymap.py                       # Static check: layer numbers across keymap + both overlays
notes/LAYOUT_V2_PLAN.md, LAYOUT_V2_CHANGELOG.md  # Layout v2 plan and what moved where
```

---

## Building & Flashing

Builds run on **GitHub Actions** — no local toolchain needed.

1. Push changes to trigger a build, or use **Actions -> Run workflow**
2. Download the artifacts from the completed workflow run
3. **Flash order (important!):**
   - Flash `settings_reset` to **both halves** first
   - Then flash `charybdis_left` to the left half
   - Then flash `charybdis_right` to the right half

To enter bootloader: double-tap the reset button. The controller appears as a USB drive — drag the `.uf2` file onto it.

---

## Dongle Mode — Alternative Build

Both firmware sets are built from every push, but they are **mutually exclusive**. Flash one set or the other; never mix files from the two on the same pair of halves.

| | Direct BLE (default) | Dongle |
|---|---|---|
| Parts | `charybdis_left` + `charybdis_right` | `charybdis_left_dongle` + `charybdis_right_dongle` + `charybdis_dongle` |
| Central | right half | the dongle |
| Connection to host | BLE from the right half | USB from the dongle |
| Works in BIOS | no | **yes** |
| Extra hardware | — | Seeed Studio XIAO nRF52840 (~$10) |

### What you lose in dongle mode

- ~~Caret mode~~ — **recovered.** It is not the driver's caret (that one only runs on a central), but a custom input processor, `zmk,input-processor-caret`, living in the vendored module. Processors run on whichever device holds the keymap, so on the dongle it works. Same logic as the driver's version, including the threshold-subtraction and axis-lock fixes. Threshold is `75` rather than `20`, because events arrive at 600 CPI here instead of the driver's 200 CPI snipe rate, already multiplied by the middle of the acceleration curve (60 × 1.25).
- **Switching between 5 BT devices.** Inherent to a dongle: you are wired to one host. The Bluetooth keys on the FUN layer become pointless.
- **ZMK Studio moves to the dongle**, since that is now the central. The right half no longer exposes it.
- **Snipe becomes software scaling** rather than a hardware CPI change — the sensor's CPI cannot be set from the dongle. Speed has to be re-tuned.
- **Scroll uses ZMK's stock X/Y-to-wheel mapper** instead of the driver's `SCROLL_TICK` accumulator. Also needs re-tuning.

Keys, layers, combos, cursor movement, pointer acceleration, the auto mouse layer and caret mode all work.

One nuance specific to dongle caret: acceleration is applied on the peripheral and cannot be switched off per layer there, so caret movement is accelerated — unlike variant 1, where caret runs in a non-accelerated mode. In practice the multiplier is constant at the speeds caret is usually used at, and the threshold accounts for it, so it is barely noticeable; below ~32 mm/s caret gets less sensitive because of the slow zone.

### Flashing the dongle set

Order matters — the dongle must exist before the halves look for it:

1. Flash `settings_reset` to **all three** devices. Note there are two reset artifacts: the `nice_nano` one for the halves and the `xiao_ble` one for the dongle — they are not interchangeable.
2. Flash `charybdis_dongle` to the XIAO and plug it into USB.
3. Flash `charybdis_left_dongle` and `charybdis_right_dongle` to the halves.
4. The halves find the dongle on their own; connection order does not matter.

To go back to direct BLE: `settings_reset` on both halves, then flash `charybdis_left` and `charybdis_right` as usual.

### How it is wired internally

The trackball stays physically on the right half, but its events are forwarded to the dongle over the split link with ZMK's `zmk,input-split`: the peripheral wraps the sensor in a node with `reg = <0>`, and the dongle declares a matching receiver plus the `input-listener` that carries all the processors.

The dongle shield lives in its own directory, `config/boards/shields/charybdis_dongle/`, deliberately duplicating the matrix and physical layout rather than sharing them. The duplication is the point: a mistake in the dongle variant cannot reach the direct BLE build. **If you change the matrix or the physical layout, change it in both places.**

---

## Customization

### Trackball Sensitivity

Edit [`config/boards/shields/charybdis/charybdis_right.conf`](config/boards/shields/charybdis/charybdis_right.conf):

```conf
CONFIG_PMW3610_CPI=600             # Raw sensor CPI (200-3200, quantised to steps of 200)
CONFIG_PMW3610_CPI_DIVIDOR=1       # Keep at 1 — see the warning below
CONFIG_PMW3610_SNIPE_CPI=200       # Snipe mode CPI (200 = range minimum)
CONFIG_PMW3610_SCROLL_TICK=18      # Scroll sensitivity (higher = slower); ~1.5 mm of ball travel per tick
                                   # note: scroll uses CONFIG_PMW3610_CPI, so rescale this if you change it
CONFIG_PMW3610_CARET_TICK=20       # Caret mode sensitivity (lower = more responsive)
```

### Adding Combos

In [`config/charybdis.keymap`](config/charybdis.keymap), add a block inside `combos { }`:

```dts
combo_name {
    timeout-ms = <50>;
    key-positions = <X Y>;   // key indices from the matrix
    bindings = <&kp KEYCODE>;
};
```

### Enabling RGB Underglow

Uncomment the RGB block in [`config/charybdis.conf`](config/charybdis.conf):

```conf
CONFIG_ZMK_RGB_UNDERGLOW=y
CONFIG_WS2812_STRIP=y
CONFIG_LED_STRIP=y
```

Left half has 29 LEDs, right half has 27 LEDs (set in the respective overlays).

### Debug Logging

USB serial logging is **disabled** by default — the block sits commented out at the bottom of `charybdis_right.conf`. Uncomment it when you need to watch what the sensor is doing:

```conf
CONFIG_ZMK_USB_LOGGING=y
CONFIG_LOG=y
CONFIG_ZMK_LOG_LEVEL_DBG=y
CONFIG_SENSOR_LOG_LEVEL_DBG=y
CONFIG_INPUT_LOG_LEVEL_DBG=y
```

Worth keeping off for daily use: every `LOG_DBG` in the driver lives inside `pmw3610_report_data()`, which runs 125 times a second while the ball is moving. With `ZMK_LOG_LEVEL_DBG` off those calls are removed at compile time rather than checked at runtime.

---

## Hardware Notes

### PMW3610 Wiring

This keyboard uses a **3-wire SDIO SPI bus** — MOSI and MISO share the same pin (`P0.17`). The standard Zephyr `pixart,pmw3610` driver requires separate MOSI/MISO lines and does not work with this wiring.

This config uses a **vendored local driver** (`zmk-pmw3610-driver-main/`) with the compatible string renamed to `pixart,pmw3610-zmk` to avoid conflict with the upstream driver. It is injected via:

```yaml
# build.yaml
cmake-args: -DZMK_EXTRA_MODULES=${GITHUB_WORKSPACE}/zmk-pmw3610-driver-main
```

Do **not** add it to `config/west.yml`.

| Signal | Pin |
|--------|-----|
| SCK | P0.08 |
| MOSI/MISO | P0.17 (shared) |
| CS | P0.20 |
| IRQ/MOTION | P0.06 |

### Compatibility

| Component | Version |
|-----------|---------|
| ZMK | main branch (Mar 2026) |
| Zephyr | 4.1.0 |
| Board | `nice_nano@2.0.0/nrf52840/zmk` |

---

## Development Notes

### Why the vendored driver exists

**Problem:** The keyboard periodically froze over Bluetooth and USB. The trackball would drop connection, and only a reset/reconnect restored it.

**Diagnosis:** The hardware has MOSI and MISO wired together on `P0.17` (3-wire SDIO SPI bus). The standard Zephyr `pixart,pmw3610` driver requires separate MOSI/MISO pins and does not support this topology — causing instability. The original seller's firmware uses a separate driver (`zmk-pmw3610-driver`) with `irq-gpios` instead of `motion-gpios`, which is designed for exactly this wiring.

**Solution:** A hybrid approach — keep the custom keymap but use the seller's driver for trackball stability:

1. Vendored `zmk-pmw3610-driver` as a local module (`zmk-pmw3610-driver-main/`)
2. Renamed the compatible string to avoid conflict with the built-in Zephyr driver:
   - `zmk-pmw3610-driver-main/dts/bindings/pixart,pmw3610.yml` -> `compatible: "pixart,pmw3610-zmk"`
   - `zmk-pmw3610-driver-main/src/pmw3610.c` -> `#define DT_DRV_COMPAT pixart_pmw3610_zmk`
   - `charybdis_right.overlay` -> `compatible = "pixart,pmw3610-zmk"`
3. Removed the external module from `config/west.yml`; injected it via `build.yaml` instead:
   ```yaml
   cmake-args: -DZMK_EXTRA_MODULES=${GITHUB_WORKSPACE}/zmk-pmw3610-driver-main
   ```

### Pitfalls encountered

| Error | Fix |
|-------|-----|
| GH Actions: `${{ github.workspace }}` not expanded in `cmake-args` | Use `${GITHUB_WORKSPACE}` (shell variable, not Actions expression) |
| "No board named nice_nano" during build | Use `ZMK_EXTRA_MODULES`, not `ZEPHYR_EXTRA_MODULES` |
| `CONFIG_PMW3610_SNIPE_CPI=100` rejected by Kconfig | Valid CPI range is 200-3200; set a value within range |
| Build broke after ZMK update — missing `ZMK_SPLIT_ROLE_CENTRAL` | Board must be `nice_nano@2.0.0/nrf52840/zmk` (new variant system requires `/zmk` suffix) |

### CPI tuning notes

Effective cursor speed = `CPI / CPI_DIVIDOR`.

**Prefer changing `CPI` and leaving `CPI_DIVIDOR` at 1.** The divisor is an integer division on the raw delta, applied *before* the acceleration step and its sub-pixel remainder accumulator — so the fraction is thrown away instead of carried over. With `CPI_DIVIDOR=2`, a slow roll that produces `raw=1` per poll becomes `1/2 = 0`: roughly half the motion is lost at low speed and almost none at high speed, so effective sensitivity *falls* the slower you move. Letting the sensor do the scaling avoids this entirely.

Note that CPI is quantised: the driver writes `cpi / 200` to the sensor, so only multiples of 200 are actually reachable. A non-multiple is silently rounded down — `SNIPE_CPI=250` ran at 200, which is why it is now written as 200 outright.

The combinations below yield the same nominal speed but differ in motion character (smoothness vs. noise) — and, per the warning above, in how much slow-speed detail survives:

```
3200/8 = 400  — more filtering, smoother but less responsive
1600/4 = 400  — balanced
 800/2 = 400  — less filtering, more raw
 400/1 = 400  — no filtering
```
