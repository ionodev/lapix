// The plain look: every dot is lit by itself. The panels, the sky and the lines are in ps1.wgsl
struct World {
    view: mat4x4f, projection: mat4x4f,
    fog_colour: vec4f,                  // In 31 steps, as ps1.wgsl wants it
    size: vec2f, near: f32, deep: f32,
    most: f32, haze: f32, bright: f32, time: f32,
    ambient: vec4f,                     // And how many lamps there are
    lamps: array<vec4f, 32>,            // For each: its place and reach, its colour and strength, where it shines and what it is (1 cone, 2 sun), then its cone and 1 if it lights scenery
    eye: vec4f,
    fade: vec4f,
}
struct Material { tone: vec4f, kind: vec4f, glow: vec4f, flow: vec4f, own: array<vec4f, 2> }       // kind: cut below this alpha, 1 with a picture, 1 for added light, 1 with fog. glow: and how shiny
struct Thing { place: mat4x4f, kind: vec4f }                    // kind.w: 1 if the lamps light it, and 2 more for each sixteenth that is see-through
@group(0) @binding(0) var<uniform> world: World;
@group(1) @binding(0) var<uniform> material: Material;
@group(1) @binding(1) var picture: texture_2d<f32>;
@group(1) @binding(2) var dots: sampler;
// One of many copies of a model. They are in a picture, six dots each and 64 in a row: a browser can look something up there by its number,
// but would have to be told anew for every single thing where its numbers begin
struct Placed { x: vec4f, y: vec4f, z: vec4f, at: vec4f, kind: vec4f, wind: vec4f }
@group(0) @binding(1) var all_places: texture_2d<f32>;
fn placed(n: u32) -> Placed {
    let at = vec2u(n % 64u * 6u, n / 64u);
    return Placed(textureLoad(all_places, at, 0), textureLoad(all_places, at + vec2u(1u, 0u), 0), textureLoad(all_places, at + vec2u(2u, 0u), 0),
        textureLoad(all_places, at + vec2u(3u, 0u), 0), textureLoad(all_places, at + vec2u(4u, 0u), 0), textureLoad(all_places, at + vec2u(5u, 0u), 0));
}
var<private> thing: Thing;
fn sit(p: Placed) { thing = Thing(mat4x4f(p.x, p.y, p.z, p.at), p.kind); }

struct Out { @builtin(position) position: vec4f, @location(0) uv: vec2f, @location(1) colour: vec4f, @location(2) normal: vec3f, @location(3) at: vec3f, @location(4) deep: f32, @location(5) lit: f32 }

// The wind comes and goes. Whole things swing around the place where they hang: copy.wind has two angles, how fast, and when it begins.
// In a model, corners with an alpha below 1 are soft: crowns of trees, cloth, flags. The lower the alpha, the further they go
fn gust() -> f32 { return 0.55 + 0.45 * sin(world.time * 0.37) * sin(world.time * 0.23 + 1.0); }
fn swung(p: vec3f, wind: vec4f) -> vec3f {
    if (wind.z <= 0.0) { return p; }
    let a = wind.x * gust() * sin(world.time * wind.z + wind.w);
    let b = wind.y * gust() * sin(world.time * wind.z * 0.74 + wind.w * 2.1);
    let q = vec3f(p.x, p.y * cos(a) - p.z * sin(a), p.y * sin(a) + p.z * cos(a));
    return vec3f(q.x * cos(b) - q.y * sin(b), q.x * sin(b) + q.y * cos(b), q.z);
}
fn blown(at: vec3f, soft: f32) -> vec3f {
    let t = world.time * 1.7 - at.x * 0.045 - at.z * 0.03;
    return vec3f(sin(t) + 0.4 * sin(t * 2.3 + at.y * 0.1), 0.3 * sin(t * 1.4 + at.x * 0.09), 0.6 * cos(t * 0.8 + 1.0)) * soft * 6.0 * gust();
}

// How much light of this lamp gets here (without the angle), and where it comes from
fn from_lamp(k: i32, at: vec3f) -> vec4f {
    let there = world.lamps[k * 4];
    let looks = world.lamps[k * 4 + 2];
    if (looks.w > 1.5) { return vec4f(-looks.xyz, 1.0); }
    let away = there.xyz - at;
    let far = max(length(away), 0.001);
    let edge = world.lamps[k * 4 + 3];
    let cone = select(1.0, smoothstep(edge.y, edge.x, dot(-away / far, looks.xyz)), looks.w > 0.5);
    return vec4f(away / far, min(there.w * 0.8 / far, 1.5) * saturate((1.0 - far / (there.w * 0.8)) * 4.0) * cone);
}

@vertex fn corner(@location(0) place: vec3f, @location(1) normal: vec3f, @location(2) uv: vec2f, @location(3) colour: vec4f, @builtin(instance_index) which: u32) -> Out {
    let copy = placed(which);
    sit(copy);
    var there = (thing.place * vec4f(swung(place, copy.wind), 1.0)).xyz;
    if (colour.a < 0.99) { there += blown(there, 1.0 - colour.a); }
    //own corner: there = own_corner(Corner(there, place, normalize((thing.place * vec4f(normal, 0.0)).xyz), uv, world.time));
    let at = vec4f(there, 1.0);
    let seen = world.view * at;
    // A normal stays upright on a surface that is stretched
    let turned = mat3x3f(thing.place[0].xyz / max(dot(thing.place[0].xyz, thing.place[0].xyz), 1e-9), thing.place[1].xyz / max(dot(thing.place[1].xyz, thing.place[1].xyz), 1e-9), thing.place[2].xyz / max(dot(thing.place[2].xyz, thing.place[2].xyz), 1e-9));
    return Out(world.projection * seen, uv + fract(material.flow.xy * world.time), vec4f(colour.rgb, 1.0), turned * swung(normal, copy.wind), at.xyz, seen.z, thing.kind.w);
}

// A thing that is partly see-through leaves out some dots, in an even pattern: hidden of 16
fn leaves_out(at: vec2f, hidden: f32) -> bool {
    var order = array<f32, 16>(0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
    let spot = vec2u(at) % vec2u(4u, 4u);
    return order[spot.y * 4u + spot.x] < hidden;
}

@fragment fn surface_dot(in: Out) -> @location(0) vec4f {
    let read = textureSample(picture, dots, in.uv);
    let hidden = floor(in.lit * 0.5 + 0.1);
    if (hidden > 0.5 && leaves_out(in.position.xy, hidden)) { discard; }
    var c = select(vec4f(1.0), read, material.kind.y > 0.5) * vec4f(material.tone.rgb, 1.0) * in.colour;
    if (c.a < material.kind.x) { discard; }
    var light = vec3f(1.0);
    var shine = vec3f(0.0);
    if (in.lit - hidden * 2.0 > 0.5) {
        let n = normalize(in.normal);
        let back = normalize(world.eye.xyz - in.at);
        light = world.ambient.rgb;
        for (var k = 0; k < i32(world.ambient.w); k++) {
            let lamp = from_lamp(k, in.at);
            let facing = max(dot(n, lamp.xyz), 0.0);
            light += world.lamps[k * 4 + 1].rgb * facing * lamp.w;
            if (material.glow.w > 0.0 && facing > 0.0) { shine += world.lamps[k * 4 + 1].rgb * pow(max(dot(n, normalize(lamp.xyz + back)), 0.0), material.glow.w) * min(lamp.w, 1.0); }
        }
        light = min(light, vec3f(1.0));
    }
    //own dot: let made = own(Here(c, light, in.uv, in.at, distance(in.at, world.eye.xyz), world.time)); c = made.colour; light = made.light; if (c.a < material.kind.x) { discard; }
    var colour = c.rgb * light + shine + material.glow.rgb;
    let fog = saturate((in.deep * world.haze - world.near) / world.deep) * select(0.0, 1.0, world.most > 0.0) * material.kind.w;
    if (material.kind.z > 0.5) { return vec4f(colour * c.a * (1.0 - fog), 1.0); }
    colour = mix(colour, world.fog_colour.rgb / 31.0, fog);
    return vec4f(colour, c.a);
}
