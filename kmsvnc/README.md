# kmsvnc for VNC Server

The `kmsvnc-x86_64` program inside `addons/service.quickswitch.vnc/bin/` is
[Eugeniusz-Gienek's kmsvnc](https://github.com/Eugeniusz-Gienek/kmsvnc) (a fork of
[signal-slot/kmsvnc](https://github.com/signal-slot/kmsvnc), MIT licence) at the commit in
`KMSVNC_REF`, with `intel-y-tiling.patch` applied (Y tiling and 4K).

## What the Patch Does

Kodi on newer Intel graphics (Gen9 and later) draws its picture **Y-tiled**: 128-byte x 32-row
tiles made of 16-byte columns. kmsvnc only understood linear and X-tiled pictures and stopped with
`GET_FB failed`. The patch adds `detile_intel_y`, which puts the tiles back into plain rows, with a
round-trip test and a 4K test. It also names `INTEL_DEBUG=noccs` when the picture is compressed
(CCS), which no CPU can read.

It also raises kmsvnc's limit on changed-area tiles from 512 to 8192. At 64-pixel tiles a 4K screen is 60x34 = 2040 tiles, so the original stopped straight away with `Too many tiles (60x34), max 512`.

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
