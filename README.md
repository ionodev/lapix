<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/lapix-logo-wide.png">
    <img src="docs/lapix-logo-wide-on-light.png" alt="Lapix" width="464">
  </picture>
</p>

<p align="center"><img src="docs/cairn.webp" alt="A cairn on a plain at dusk" width="560"></p>

Lapix is a 3D engine for PS1-style games in Python. Games run on Linux and in the browser.

```python
from lapix import *

game = Game("Yard", 960, 720, ps1=True)
world = World(game.frame, background=(130, 180, 240))
grass = world.add_material("grass", (70, 104, 72))
floor = world.add_ground("Floor", 400, 400, material=grass)
wood = world.add_material("wood", (150, 105, 60))
world.add_box("Crate", at=(0, 5, 40), material=wood)
world.add_light("Lamp", at=(-30, 60, 0))
world.camera.look((0, 14, 0), (0, 6, 40))
world.first_person(floor)
world.add_python("Rules", """
import lapix

@lapix.every_frame
def update():
    lapix.objects["Crate"].yaw += 1
""")

if __name__ == "__main__":
    game.run()
```

## Install

Debian, Ubuntu and Linux Mint, with [Rust](https://rustup.rs):

```bash
sudo apt install git build-essential pkg-config libasound2-dev libudev-dev python3-pil python3-numpy
git clone https://github.com/ionodev/lapix.git
sudo ln -s "$PWD/lapix/bin/lapix" /usr/local/bin/lapix
```

For browser games:

```bash
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli
lapix get-python
```

## Use

```bash
lapix
```

```bash
lapix new my_game
lapix run my_game/game.py
lapix export my_game/game.py linux web
```

## Guides

- [Example without code](examples/stars)
- [Example with people](examples/people)
- [Events](guides/events.md)
- [Editor and debugger](guides/editor.md)
- [PlayStation look](guides/ps1-look.md)
- [Art and sound](guides/making-ps1-art-and-sound.md)
- [Shaders](guides/shaders.md)
- [Engine](engine/README.md)
- [Roadmap](ROADMAP.md)

## Licence

[Lapix License](LICENSE). Free to use, change and share, not to sell. Games made with it may be sold. [Third-party licences](engine/licences/README.md)
