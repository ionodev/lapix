// Something burns away: holes that grow, with a glowing edge.
// Values: gone (0 is all there, 1 is nothing left), ember (the colour of the edge)
fn own(here: Here) -> Here {
    var h = here;
    let left = picture_at(here.uv).r * 0.98 + 0.01 - value.gone;            // The picture says where it burns first
    if (left < 0.0) { discard; }
    if (left < 0.07 && value.gone > 0.0) {
        h.colour = vec4f(value.ember, 1.0);
        h.light = vec3f(1.0);
    }
    return h;
}
