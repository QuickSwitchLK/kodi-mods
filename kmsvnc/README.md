# kmsvnc for VNC Server

The `kmsvnc-x86_64` program inside `addons/service.quickswitch.vnc/bin/` is
[Eugeniusz-Gienek's kmsvnc](https://github.com/Eugeniusz-Gienek/kmsvnc) (a fork of
[signal-slot/kmsvnc](https://github.com/signal-slot/kmsvnc), MIT licence) at the commit in
`KMSVNC_REF`, with `intel-y-tiling.patch` applied (Y tiling, 4K, the full keyboard and smaller pictures; the name is from its first change).

## What the Patch Does

Kodi on newer Intel graphics (Gen9 and later) draws its picture **Y-tiled**: 128-byte x 32-row
tiles made of 16-byte columns. kmsvnc only understood linear and X-tiled pictures and stopped with
`GET_FB failed`. The patch adds `detile_intel_y`, which puts the tiles back into plain rows, with a
round-trip test and a 4K test. It also names `INTEL_DEBUG=noccs` when the picture is compressed
(CCS), which no CPU can read.

It also raises kmsvnc's limit on changed-area tiles from 512 to 8192. At 64-pixel tiles a 4K screen is 60x34 = 2040 tiles, so the original stopped straight away with `Too many tiles (60x34), max 512`.

## Added in 1.0.2

- **Keyboard:** the virtual keyboard only told Linux it had the keys up to F12, so the kernel
  dropped the arrows, Home, End, Page Up and Down, Insert, Delete and the right-hand modifiers.
  One table (`KEYMAP`) now drives both the key lookup and the keys registered, with tests that
  every mapped key is registered. Added Shift+Tab, Pause, the Menu key, keypad arrows and media
  keys. Held keys are passed on as repeats; keys and buttons still held when a viewer
  disconnects are let go.
- **Smaller pictures:** `--max-width` (the add-on's Picture Size) shrinks the picture by a
  whole-number factor (4K to 1920x1080 or 1280x720) by averaging blocks of pixels. Only changed
  areas are shrunk, and pointer positions are scaled back up to the real screen.
- **Picture quality:** `--quality 0-9` fixes the JPEG level for viewers that use Tight.
- **Quicker to respond:** a key press or click takes a new picture straight away instead of
  waiting for the next timed capture (which slows down to a quarter rate when nothing changes).

## Added in 1.0.4

- **Buffer references handed back:** `GET_FB2` returns a new GEM handle on every call. kmsvnc never closed them and looked its mapping cache up by handle number, so it never hit, re-mapped the buffer every frame and left a reference on Kodi's GUI and VAAPI buffers each time. Kodi froze when it stopped a video and freed them. Now the cache (`kms/buffer_cache.rs`) is keyed by the dma-buf inode, every extra handle is closed at once, entries idle for 2 s are released, and at most 4 are kept.

## Building

```
git clone https://github.com/Eugeniusz-Gienek/kmsvnc.git && cd kmsvnc
git checkout "$(cat ../KMSVNC_REF)" && git apply ../intel-y-tiling.patch
cargo test --release
RUSTFLAGS="-C target-feature=+crt-static" CARGO_PROFILE_RELEASE_STRIP=true \
  cargo build --release --target x86_64-unknown-linux-gnu
```

Copy `target/x86_64-unknown-linux-gnu/release/kmsvnc` to
`addons/service.quickswitch.vnc/bin/kmsvnc-x86_64`, raise the add-on's version and run
`python3 build.py`. The build is static, so it runs on LibreELEC whatever its C library version.
