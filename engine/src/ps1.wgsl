// The look of the first PlayStation. lapix/ps1.py explains it: whole pixels, pictures that bend, 5 bits with a dither pattern,
// 16 steps of fog for a whole surface, and see-through in fixed ways only
struct World {
    view: mat4x4f, projection: mat4x4f,
    fog_colour: vec4f,                  // In 31 steps
    size: vec2f, near: f32, deep: f32,
    most: f32, haze: f32, bright: f32, time: f32,
    ambient: vec4f,                     // And how many lamps there are
    lamps: array<vec4f, 32>,            // For each: its place and reach, its colour and strength, where it shines and what it is (1 cone, 2 sun), then its cone and 1 if it lights scenery
    eye: vec4f,
    fade: vec4f,
}
struct Material { tone: vec4f, kind: vec4f, glow: vec4f, flow: vec4f, own: array<vec4f, 2> }    // kind: cut below this alpha, 1 with a picture, 1 for added light, 1 with fog
struct Thing { place: mat4x4f, kind: vec4f }    // kind: 1 for scenery, steps back, 1 if it doesn't bend, 1 if the lamps light it, and 2 more for each sixteenth that is see-through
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

struct Out { @builtin(position) position: vec4f, @location(0) uv: vec3f, @location(1) light: vec4f, @location(2) screen: vec3f, @location(3) seen: vec4f, @location(4) hidden: f32 }     // seen: where it really is, without whole pixels, and how much it is sorted back
struct Dot { @location(0) colour: vec4f, @builtin(frag_depth) deep: f32 }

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

const MARK = 1000.0;
const STEP = 0.0005;

// How much light of this lamp gets here (without the angle), and where it comes from
fn from_lamp(k: i32, at: vec3f) -> vec4f {
    let there = world.lamps[k * 4];
    let looks = world.lamps[k * 4 + 2];
    if (looks.w > 1.5) { return vec4f(-looks.xyz, 1.0); }
    let away = there.xyz - at;
    let far = max(length(away), 0.001);
    let edge = world.lamps[k * 4 + 3];
    let cone = select(1.0, smoothstep(edge.y, edge.x, dot(-away / far, looks.xyz)), looks.w > 0.5);
    return vec4f(away / far, saturate(1.0 - far / there.w) * cone);
}

// Light for things that move, as the geometry chip did it: three lights from one direction each, and a colour all around.
// The three strongest lamps for each thing are turned into directions; a part of all lamps lights all sides
fn lamps_on(n: vec3f) -> vec3f {
    let at = (thing.place * vec4f(0.0, 8.0, 0.0, 1.0)).xyz;
    var sum = world.ambient.rgb;
    let count = i32(world.ambient.w);
    var strength: array<f32, 8>;
    for (var k = 0; k < count; k++) { strength[k] = world.lamps[k * 4 + 1].w * from_lamp(k, at).w; }
    for (var k = 0; k < count; k++) {
        var stronger = 0;
        for (var j = 0; j < count; j++) { if (j != k && strength[j] >= strength[k] + 0.0001) { stronger++; } }
        let way = from_lamp(k, at).xyz;
        sum += world.lamps[k * 4 + 1].rgb * strength[k] * (0.3 + select(0.0, 0.7, stronger < 3) * saturate(dot(n, way)));
    }
    return sum;
}

@vertex fn corner(@location(0) place: vec3f, @location(1) normal_: vec3f, @location(2) uv: vec2f, @location(3) colour: vec4f, @builtin(instance_index) which: u32) -> Out {
    let copy = placed(which);
    sit(copy);
    var there = (thing.place * vec4f(swung(place, copy.wind), 1.0)).xyz;
    if (colour.a < 0.99) { there += blown(there, 1.0 - colour.a); }
    //own corner: there = own_corner(Corner(there, place, select(normalize((thing.place * vec4f(normal_, 0.0)).xyz), vec3f(0.0, 1.0, 0.0), thing.kind.x > 0.5), uv, world.time));
    let seen = world.view * vec4f(there, 1.0);
    var p = world.projection * seen;
    let half = world.size * 0.5;
    if (p.w > 1.0) { p = vec4f(floor(p.xy / p.w * half + 0.5) / half * p.w, p.zw); }
    var back = thing.kind.y;
    var middle = seen.z;
    var light = colour.rgb * world.bright;
    if (thing.kind.x > 0.5) {
        let steps = floor(normal_.y / MARK + 0.5);
        let way = vec3f(normal_.x, normal_.y - steps * MARK, normal_.z);
        back = steps * STEP;
        middle = (world.view * thing.place * vec4f(swung(place + way, copy.wind), 1.0)).z;
        let at = (thing.place * vec4f(place, 1.0)).xyz;
        for (var k = 0; k < i32(world.ambient.w); k++) {
            if (world.lamps[k * 4 + 3].z > 0.5) { light += world.lamps[k * 4 + 1].rgb * from_lamp(k, at).w * world.bright; }
        }
    } else {
        light = colour.rgb;
        if (thing.kind.w - floor(thing.kind.w * 0.5) * 2.0 > 0.5) { light = light * min(lamps_on(normalize((thing.place * vec4f(normal_, 0.0)).xyz)), vec3f(0.86)) * world.bright; }
    }
    let bend = select(saturate((middle - 9.0) / 18.0), 0.0, thing.kind.z > 0.5);
    let k = mix(1.0, p.w / max(middle, 1.0), bend);
    let fog = min(floor(saturate((middle * world.haze - world.near) / world.deep) * 16.0), world.most) / 16.0 * material.kind.w;
    let deep = world.projection * vec4f(0.0, 0.0, 1.0 / min(1.0 / max(seen.z, 1.01) - back, 0.99), 1.0);       // Only to leave out what is too near or too far. exact() has the last word
    if (p.w > 1.0) { p.z = deep.z / deep.w * p.w; }
    var out: Out;
    out.position = p;
    out.uv = vec3f((uv + fract(material.flow.xy * world.time)) * k, k);
    out.light = vec4f(mix(light, vec3f(1.0 - material.kind.z), fog) * k, fog);
    out.screen = p.xyw;
    out.seen = vec4f(seen.xyz, back);
    out.hidden = floor(thing.kind.w * 0.5);
    return out;
}

fn half_step(a: vec2f) -> f32 {
    let b = floor(a);
    return fract(b.x / 2.0 + b.y * b.y * 0.75);
}

// How deep the surface really is in this pixel. Corners stand on whole pixels, so a drawn surface is never quite where it should be, and
// two that lie close together would take turns in front. All corners are in one plane, and that plane is not rounded.
// slant: across the plane; it comes from differences between pixels, so it is asked for before anything is left out
fn exact(in: Out, slant: vec3f) -> f32 {
    let half = world.size * 0.5;
    let scale = vec2f(world.projection[0][0], world.projection[1][1]);
    let ray = vec3f(in.screen.xy / in.screen.z / scale, 1.0);
    let away = dot(slant, in.seen.xyz);
    var part = dot(slant, ray) / away;                                  // 1 / depth
    let step = dot(abs(slant.xy), 1.0 / (scale * half)) / abs(away);   // How much it changes from pixel to pixel
    let drawn = 1.0 / in.screen.z;
    if (!(part > 0.0) || !(step < 0.5 * drawn)) { part = drawn; }       // Seen along its edge: there is no better place than the drawn one
    return clamp(world.projection[2][2] + world.projection[3][2] * (part - in.seen.w), 0.0, 1.0);
}

@fragment fn surface_dot(in: Out) -> Dot {
    let slant = cross(dpdx(in.seen.xyz), dpdy(in.seen.xyz));
    return Dot(tone(in), exact(in, slant));
}

// A thing that is partly see-through leaves out some dots, in an even pattern: hidden of 16
fn leaves_out(at: vec2f, hidden: f32) -> bool {
    var order = array<f32, 16>(0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
    let spot = vec2u(at) % vec2u(4u, 4u);
    return order[spot.y * 4u + spot.x] < hidden;
}

fn tone(in: Out) -> vec4f {
    let read = textureSample(picture, dots, in.uv.xy / in.uv.z);
    if (in.hidden > 0.5 && leaves_out(in.position.xy, in.hidden)) { discard; }
    var c = select(vec4f(1.0), read, material.kind.y > 0.5) * vec4f(material.tone.rgb, 1.0);
    var lit = in.light.rgb / in.uv.z;
    //own dot: let made = own(Here(c, lit, in.uv.xy / in.uv.z, transpose(mat3x3f(world.view[0].xyz, world.view[1].xyz, world.view[2].xyz)) * in.seen.xyz + world.eye.xyz, length(in.seen.xyz), world.time)); c = made.colour; lit = made.light;
    if (material.kind.z > 0.5) {
        return vec4f(floor(saturate(c.rgb * c.a * lit) * 31.0) / 31.0, 1.0);
    }
    if (c.a < material.kind.x) { discard; }
    let texel = floor(mix(c.rgb * 31.0, world.fog_colour.rgb, in.light.w) + 0.5) * 8.0;
    let shade = min(lit, vec3f(1.99));
    let at = vec2f(in.screen.x / in.screen.z * 0.5 + 0.5, 0.5 - in.screen.y / in.screen.z * 0.5) * world.size;
    let pattern = floor(half_step(at) * 8.0 + half_step(at * 0.5) * 2.0) - 4.0;
    return vec4f(floor(clamp(min(texel * shade, vec3f(255.0)) + pattern, vec3f(0.0), vec3f(255.0)) / 8.0) / 31.0, material.tone.w);
}

// Somebody's own shadow: the figure as it stands now, laid flat on the ground away from a lamp, as games of the time did it.
// copy.wind has the lamp's place and the height of the ground. All of it lies in one plane, so each dot is only darkened once
struct ShadeOut { @builtin(position) position: vec4f, @location(0) @interpolate(flat) plane: vec4f, @location(1) dark: f32 }
@vertex fn shade_corner(@location(0) place: vec3f, @location(1) normal_: vec3f, @location(2) uv: vec2f, @location(3) colour: vec4f, @builtin(instance_index) which: u32) -> ShadeOut {
    let copy = placed(which);
    sit(copy);
    let p = (thing.place * vec4f(place, 1.0)).xyz;
    let ground = copy.wind.w;
    let up = max(p.y - ground, 0.0);
    var off = (p.xz - copy.wind.xz) * up / max(copy.wind.y - p.y, 4.0);
    off *= min(1.0, 1.25 * up / max(length(off), 0.001));               // Never longer than this, however low the lamp hangs
    let seen = world.view * vec4f(p.x + off.x, ground, p.z + off.y, 1.0);
    let clip = world.projection * seen;
    let up_there = (world.view * vec4f(0.0, 1.0, 0.0, 0.0)).xyz;
    let foot = (world.view * vec4f(thing.place[3].x, ground + 0.8, thing.place[3].z, 1.0)).xyz;      // Streets are uneven: it lies over their bumps
    let far = saturate((length(foot) * world.haze - world.near) / world.deep);
    return ShadeOut(clip, vec4f(up_there, dot(up_there, foot)), copy.kind.x * (1.0 - far));
}
@fragment fn shade_dot(in: ShadeOut) -> Dot {
    // From the dot itself, not from the corners: every triangle of a shadow then has exactly the same depth here, and only the first one darkens
    let on = vec2f(in.position.x / world.size.x * 2.0 - 1.0, 1.0 - in.position.y / world.size.y * 2.0);
    let ray = vec3f(on / vec2f(world.projection[0][0], world.projection[1][1]), 1.0);
    let part = dot(in.plane.xyz, ray) / in.plane.w + 0.0004;
    return Dot(vec4f(0.0, 0.0, 0.02, in.dark), clamp(world.projection[2][2] + world.projection[3][2] * part, 0.0, 1.0));
}

// The sky: a picture all around, its middle row is the horizon
struct SkyOut { @builtin(position) position: vec4f, @location(0) at: vec2f }
fn whole(n: u32) -> vec2f { return vec2f(f32(n & 1u) * 4.0 - 1.0, f32(n >> 1u) * 4.0 - 1.0); }
@vertex fn sky_corner(@builtin(vertex_index) n: u32) -> SkyOut { let p = whole(n); return SkyOut(vec4f(p, 1.0, 1.0), p); }
@fragment fn sky_dot(in: SkyOut) -> @location(0) vec4f {
    let seen = vec3f(in.at.x / world.projection[0][0], in.at.y / world.projection[1][1], 1.0);
    let way = normalize(transpose(mat3x3f(world.view[0].xyz, world.view[1].xyz, world.view[2].xyz)) * seen);
    let around = atan2(way.x, way.z) / 6.2831853;
    return vec4f(textureSampleLevel(picture, dots, vec2f(fract(around + 0.5), 0.5 - asin(clamp(way.y, -1.0, 1.0)) / 3.1415927), 0.0).rgb, 1.0);
}

// A colour over everything
@vertex fn fade_corner(@builtin(vertex_index) n: u32) -> @builtin(position) vec4f { return vec4f(whole(n), 0.0, 1.0); }
@fragment fn fade_dot() -> @location(0) vec4f { return world.fade; }

// The finished picture, enlarged in whole pixels
@group(0) @binding(0) var made: texture_2d<f32>;
@group(0) @binding(1) var sharp: sampler;
@vertex fn show_corner(@builtin(vertex_index) n: u32) -> SkyOut { let p = whole(n); return SkyOut(vec4f(p, 0.0, 1.0), vec2f(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5)); }
// how: how much of an old television it is, from 0 to 1, then the width and height that the picture has in the window
@group(0) @binding(2) var<uniform> how: vec4f;
@fragment fn show_dot(in: SkyOut) -> @location(0) vec4f {
    if how.x <= 0.0 { return vec4f(textureSampleLevel(made, sharp, in.at, 0.0).rgb, 1.0); }     // Solid: a browser would mix it with the page
    // The glass bulges. World::on_glass() does the same with the mouse
    let c = in.at * 2.0 - 1.0;
    let bent = c * (1.0 + how.x * vec2f(0.028, 0.04) * c.yx * c.yx);
    let at = bent * 0.5 + 0.5;
    let edge = min(min(at.x, 1.0 - at.x) * how.y, min(at.y, 1.0 - at.y) * how.z);               // In dots of the window
    if edge <= 0.0 { return vec4f(0.0, 0.0, 0.0, 1.0); }
    // The beam: soft from side to side, sharp from line to line
    let lines = min(f32(textureDimensions(made).y), 240.0);
    let line = at.y * lines;
    let y = (floor(line) + 0.5) / lines;
    let x = 1.0 / (lines * how.y / how.z);
    let a = textureSampleLevel(made, sharp, vec2f(at.x - 0.45 * x, y), 0.0).rgb;
    let b = textureSampleLevel(made, sharp, vec2f(at.x, y), 0.0).rgb;
    let d = textureSampleLevel(made, sharp, vec2f(at.x + 0.45 * x, y), 0.0).rgb;
    var colour = mix(b, a * 0.25 + b * 0.5 + d * 0.25, how.x);
    // What is bright shines into its surroundings
    var glow = vec3f(0.0);
    for (var n = 0; n < 8; n++) {
        let turn = f32(n) * 0.7853982;
        glow += textureSampleLevel(made, sharp, vec2f(at.x, y) + vec2f(cos(turn), sin(turn)) * vec2f(x, 1.0 / lines) * (2.0 + 2.5 * f32(n & 1)), 0.0).rgb;
    }
    colour += how.x * 0.22 * max(glow / 8.0 - 0.18, vec3f(0.0));
    // Dark gaps between the lines, narrower where it is bright, and stripes of red, green and blue. Only where the window has enough dots for them
    let room = how.z / lines;
    let light = dot(colour, vec3f(0.299, 0.587, 0.114));
    let off = abs(fract(line) - 0.5) * 2.0;
    let gap = how.x * smoothstep(1.9, 3.0, room) * mix(0.5, 0.2, clamp(light, 0.0, 1.0));
    colour *= 1.0 - gap * off * off;
    let stripe = u32(in.position.x) % 3u;
    let mask = how.x * 0.2 * smoothstep(1.9, 3.0, room);
    colour *= 1.0 - mask * vec3f(f32(stripe != 0u), f32(stripe != 1u), f32(stripe != 2u));
    colour *= 1.0 + gap * 0.36 + mask * 0.7;                                                     // As bright as before, all in all
    colour *= 1.0 - how.x * 0.2 * dot(bent, bent) * 0.5;                                         // Darker towards the corners
    return vec4f(colour * clamp(edge / 2.0, 0.0, 1.0), 1.0);
}

// Panels: pictures in front of the world. In words, the transparency tells when a letter comes and the panel's depth how many are there
struct FlatOut { @builtin(position) position: vec4f, @location(0) uv: vec2f, @location(1) shown: f32 }
@vertex fn flat_corner(@location(0) place: vec3f, @location(1) normal_: vec3f, @location(2) uv: vec2f, @location(3) colour: vec4f, @builtin(instance_index) which: u32) -> FlatOut {
    let copy = placed(which);
    sit(copy);
    return FlatOut(world.projection * world.view * thing.place * vec4f(place, 1.0), uv, length(thing.place[2].xyz) - 1.0);
}
@fragment fn panel_dot(in: FlatOut) -> @location(0) vec4f { return textureSampleLevel(picture, dots, in.uv, 0.0) * vec4f(material.tone.rgb, 1.0); }
@fragment fn words_dot(in: FlatOut) -> @location(0) vec4f {
    let c = textureSampleLevel(picture, dots, in.uv, 0.0);
    if (c.a < 0.002 || in.shown + 0.002 < c.a) { discard; }
    return vec4f(c.rgb, 1.0);
}

// Lines for finding faults
struct LineOut { @builtin(position) position: vec4f, @location(0) colour: vec4f }
@vertex fn line_corner(@location(0) place: vec3f, @location(1) colour: vec4f) -> LineOut { return LineOut(world.projection * world.view * vec4f(place, 1.0), colour); }
@fragment fn line_dot(in: LineOut) -> @location(0) vec4f { return in.colour; }
