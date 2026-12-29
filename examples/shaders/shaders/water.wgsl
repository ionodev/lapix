// Water: its corners go up and down, its picture runs in two directions at once, and the crests are lighter.
// Values: high (how high the waves are), fast, deep (the colour where it is lowest)
fn wave(at: vec3f, time: f32) -> f32 {
    return sin(at.x * 0.11 + time * 1.7) * 0.6 + sin(at.z * 0.17 - time * 1.1 + at.x * 0.05) * 0.4;
}

fn own_corner(corner: Corner) -> vec3f {
    return corner.at + vec3f(0.0, wave(corner.at, corner.time * value.fast) * value.high, 0.0);
}

fn own(here: Here) -> Here {
    var h = here;
    let t = here.time * value.fast * 0.04;
    let ripples = picture_at(here.uv + vec2f(t, 0.6 * t)).r * picture_at(here.uv * 1.7 - vec2f(0.7 * t, t)).r;
    let up = wave(here.at, here.time * value.fast) * 0.5 + 0.5;
    h.colour = vec4f(mix(value.deep, vec3f(0.45, 0.72, 0.78), up * 0.45) + ripples * 0.55, here.colour.a);
    return h;
}
