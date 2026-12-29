# A game's own shaders in Lapix

A shader is a small program that the graphics card runs for every dot of a surface. Lapix has its own for each look. A material can add a piece to it: for running water, a broken television, something that burns away. It is written in [WGSL](https://www.w3.org/TR/WGSL/), and only for what is special about the material. Light, fog and the PlayStation's dots, colours and shaking stay as they are.

```python
world.add_material("screen", picture="tv.png", shader="shaders/television.wgsl", values=dict(broken=0))
```
```wgsl
// shaders/television.wgsl
fn own(here: Here) -> Here {
    var h = here;
    let line = 0.8 + 0.2 * step(0.5, fract(here.uv.y * 24.0));
    h.colour = vec4f(mix(here.colour.rgb, vec3f(fract(here.time * 9.0)), value.broken) * line, 1.0);
    h.light = vec3f(1.0);           // It shines by itself: lamps don't matter
    return h;
}
```
The rules change a value while the game runs. The graphics card is only told when it is a new one:
```python
lapix.materials["screen"].broken = 0.7
```

## The two functions

Write one of them, or both. `var h = here;` makes a copy that can be changed.

| `fn own(here: Here) -> Here` | For each dot. What it gives back counts |
|---|---|
| `colour: vec4f` | The dot of the picture with the material's colour. In the PlayStation look a dot with an alpha below 0.5 is left out, with `blend="picture"` below 0.25. In the plain look `blend="picture"` mixes by it. `discard;` always leaves a dot out |
| `light: vec3f` | The light that falls here. `vec3f(1.0)` shows the colour as it is |
| `uv: vec2f` | Where in the picture: across and down, 0 to 1 |
| `at: vec3f` | Where in the world |
| `away: f32` | How far from the camera |
| `time: f32` | Seconds since the game began |

Changes of `uv`, `at`, `away` and `time` have no effect. To read another place of the picture, use `picture_at(uv)`.

| `fn own_corner(corner: Corner) -> vec3f` | For each corner of the model. Gives its new place in the world |
|---|---|
| `at: vec3f` | Its place in the world |
| `inside: vec3f` | Its place in the model |
| `normal: vec3f` | Away from the surface. In scenery of the PlayStation look always up |
| `uv: vec2f`, `time: f32` | As above |

- `value.NAME` is a value of the material: a number, or 2 to 4 numbers as `vec2f`, `vec3f`, `vec4f`. All values of a material together have at most eight numbers.
- Only corners can move. A ground needs `tiles=` for waves, a box has just eight corners.
- Far beyond its model a surface may vanish at the edge of the picture: the engine reckons with half its size more.
- Particles, billboards, water and words in the world can have a shader too, panels and text boxes not.
- Shadows of people keep the shape without the shader.

## Mistakes

`lapix check` and building the game say them with the file and its line:
```
shaders/television.wgsl, line 5: write value.broken for the material's broken
```
The check also makes sure that browsers without WebGPU can show it. If a mistake reaches a finished game all the same, the material is drawn as if it had no shader, and the terminal or the browser's console says why.

## What it costs

A game without shaders of its own is as fast as before. Each different shader is one more thing to change for the graphics card in every picture, so use one with values instead of three that are nearly the same. In `own()`, every `picture_at()` and every `sin()` counts, because it runs for each dot. What can be the same for a whole triangle belongs into `own_corner()`, or into the rules.

Three examples to take from: [water](../engine/tests/shaders/shaders/water.wgsl), [television](../engine/tests/shaders/shaders/television.wgsl) and [something that burns away](../engine/tests/shaders/shaders/dissolve.wgsl), used in [this small game](../engine/tests/shaders/game.py).
