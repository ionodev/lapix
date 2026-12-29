# The engine

How Lapix works inside. To make games, read the [guides](../README.md#guides).

A built game is a folder: `game.json` says what is in it, `rules.py` has its rules, and models, pictures and sounds lie beside them. The engine is compiled once and reads any of them. Lapix compiles it when its own code changed. That needs [Rust](https://rustup.rs), and for browsers `rustup target add wasm32-unknown-unknown` and `cargo install wasm-bindgen-cli`.

| File | What it does |
|---|---|
| `src/project.rs` | Reads `game.json`. The names in it are explained there |
| `src/world.rs` | Everything in the game. `access()` answers what the rules ask |
| `src/render.rs` | Draws with wgpu. Only this file and its two shaders know the graphics card: `src/ps1.wgsl` is 320 x 240 dots in the look of the first PlayStation, `src/modern.wgsl` the plain look, with light on every dot and smooth edges |
| `src/own.rs` | A game's own shaders: puts them into ours, and says in plain words what is wrong with them. [How to write one](../guides/shaders.md) |
| `src/attach.rs` | Things that hang on others, on a bone, or on the camera |
| `src/rays.rs` | What is in a straight line, or under the mouse |
| `src/bodies.rs` | Things that fall and push each other, with rapier3d. The cargo feature `bodies` |
| `src/reporter.rs` | The bug reporter: a key keeps a picture with marks, a note and the objects in view as files. [How to use it](../guides/reports.md) |
| `src/particles.rs` | Fire, smoke, sparks, rain: where they come from and how they fly |
| `src/model.rs`, `src/figure.rs` | Models from `.ply`, and people that move from `.b3d` |
| `src/voices.rs`, `src/sound.rs` | What can be heard, from where and how loud, and playing it |
| `src/live.rs`, `python/live.py` | Changes while the game runs, only under `lapix run` |
| `src/debugger.rs` | For `lapix run --debug` and the editor. Only the program `lapix-debug` has it, never a finished game |
| `src/app.rs` | The window, keys, mouse and time |
| `python/moments.py`, `python/levels.py` | Keys that go down, timers, and several levels |
| `python/fast.py` | What every tick does, with as few questions to the engine as possible: that is what browsers are slow at |
| `src/pads.rs`, `python/pads.py` | Gamepads, with gilrs on the desktop and the browser's own way elsewhere |
| `python/saves.py` | Saved games |
| `python/rules.py`, `python/host.py` | The `lapix` module that the rules use |
| `src/rules.rs` | Runs them, with this computer's Python |
| `src/web.rs`, `web/` | The same in a browser, where Python is Pyodide |
| `src/desktop.rs` | The program and its words |
| `tests/` | `web_test.py` plays in a hidden Firefox, `window_test.sh` in a window on a hidden screen, `debug_test.py` with the debugger. `effects/` has particles, water, words, lamps and sounds in one game, `bodies/` attaching, rays and bodies, `reporter/` the bug reporter, `saves/` saved games and gamepads |

```bash
lapix FOLDER                               # The program engine/target/release/lapix plays a built game
lapix FOLDER --speed                       # how long rules and pictures take
lapix FOLDER --pictures OUT 60 200         # pictures after so many ticks, without a window
lapix FOLDER --shaders                     # looks for mistakes in its own shaders
cargo test --lib
```
