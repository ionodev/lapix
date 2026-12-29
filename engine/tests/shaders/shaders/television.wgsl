// An old television: lines, noise, a picture that rolls and sometimes jumps. It gives its own light.
// Values: broken (0 is a good picture, 1 only snow)
fn noise(p: vec2f) -> f32 {
    return fract(sin(dot(p, vec2f(12.9898, 78.233))) * 43758.547);
}

fn own(here: Here) -> Here {
    var h = here;
    let beat = floor(here.time * 12.0);                                     // Twelve pictures a second
    let jump = step(1.0 - 0.25 * value.broken, noise(vec2f(beat, 3.0)));
    var uv = here.uv;
    uv.y = fract(uv.y + jump * noise(vec2f(beat, 7.0)) + value.broken * here.time * 0.13);
    uv.x += (noise(vec2f(floor(uv.y * 40.0), beat)) - 0.5) * 0.12 * value.broken;
    let snow = noise(floor(here.uv * vec2f(64.0, 48.0)) + beat % 61.0);
    let line = 0.8 + 0.2 * step(0.5, fract(here.uv.y * 24.0));
    h.colour = vec4f(mix(picture_at(uv).rgb, vec3f(snow), value.broken * 0.75) * line, 1.0);
    h.light = vec3f(1.0 + 0.15 * noise(vec2f(beat, 1.0)));                  // Not the lamps around it
    return h;
}
