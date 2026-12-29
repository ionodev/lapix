//! What is in a straight line from a place, or under the mouse. Models are only read for that when a ray first comes near them.
use crate::figure::Figure;
use crate::model::{read_ply, Corner};
use crate::project::Files;
use crate::world::{Value, World, CAMERA};
use glam::{Mat4, Vec3};
use std::collections::HashMap;

/// A file of the game, wherever it is kept. In a browser models stay in the page
pub fn file(files: &Files, name: &str) -> Option<Vec<u8>> {
    let found = World::read_file(files, name);
    #[cfg(target_arch = "wasm32")]
    return found.or_else(|| crate::web::model(name));
    #[cfg(not(target_arch = "wasm32"))]
    found
}

/// Triangles in boxes in boxes, so that a ray looks at few of them
pub struct Mesh {
    pub triangles: Vec<[Vec3; 3]>,
    /// (low, high, first triangle or where its two parts are, how many triangles or 0)
    boxes: Vec<(Vec3, Vec3, u32, u32)>,
}

fn into_box(low: Vec3, high: Vec3, start: Vec3, over: Vec3, far: f32) -> bool {
    let (a, b) = ((low - start) * over, (high - start) * over);
    let (near, end) = (a.min(b), a.max(b));
    near.max_element().max(0.0) <= end.min_element().min(far)
}

impl Mesh {
    pub fn new(mut triangles: Vec<[Vec3; 3]>) -> Mesh {
        triangles.retain(|t| t.iter().all(|p| p.is_finite()));
        let mut mesh = Mesh { boxes: vec![(Vec3::ZERO, Vec3::ZERO, 0, 0)], triangles };
        let mut open = vec![(0, 0, mesh.triangles.len())];
        while let Some((me, first, end)) = open.pop() {
            let part = &mut mesh.triangles[first..end];
            let low = part.iter().flatten().fold(Vec3::splat(f32::MAX), |a, p| a.min(*p));
            let high = part.iter().flatten().fold(Vec3::splat(f32::MIN), |a, p| a.max(*p));
            if part.len() <= 6 {
                mesh.boxes[me] = (low, high, first as u32, part.len() as u32);
                continue;
            }
            let long = high - low;
            let axis = if long.x >= long.y && long.x >= long.z { 0 } else if long.y >= long.z { 1 } else { 2 };
            let half = part.len() / 2;
            part.select_nth_unstable_by(half, |a, b| (a[0][axis] + a[1][axis] + a[2][axis]).total_cmp(&(b[0][axis] + b[1][axis] + b[2][axis])));
            let next = mesh.boxes.len();
            mesh.boxes[me] = (low, high, next as u32, 0);
            mesh.boxes.extend([(low, high, 0, 0); 2]);
            open.extend([(next, first, first + half), (next + 1, first + half, end)]);
        }
        mesh
    }

    pub fn bounds(&self) -> (Vec3, Vec3) { (self.boxes[0].0, self.boxes[0].1) }

    /// How far it is, in lengths of the way, and which triangle is there
    pub fn hit(&self, start: Vec3, way: Vec3, mut far: f32) -> Option<(f32, usize)> {
        if self.triangles.is_empty() { return None }
        let (over, mut found, mut open) = (way.recip(), None, vec![0usize]);
        while let Some(n) = open.pop() {
            let (low, high, first, count) = self.boxes[n];
            // A flat box and a ray along it
            let (low, high) = (low - Vec3::splat(1e-4), high + Vec3::splat(1e-4));
            if !into_box(low, high, start, over, far) { continue }
            if count == 0 { open.extend([first as usize, first as usize + 1]); continue }
            for k in first as usize..(first + count) as usize {
                if let Some(t) = through(&self.triangles[k], start, way).filter(|t| *t < far) { (far, found) = (t, Some((t, k))) }
            }
        }
        found
    }
}

/// From both sides
fn through([a, b, c]: &[Vec3; 3], start: Vec3, way: Vec3) -> Option<f32> {
    let (e, f) = (b - a, c - a);
    let p = way.cross(f);
    let turn = e.dot(p);
    if turn.abs() < 1e-12 { return None }
    let s = start - a;
    let u = s.dot(p) / turn;
    let q = s.cross(e);
    let v = way.dot(q) / turn;
    let t = f.dot(q) / turn;
    (u >= -1e-5 && v >= -1e-5 && u + v <= 1.00001 && t >= 0.0).then_some(t)
}

pub enum Body {
    /// The floors and walls of a level, from a .solid file or a landscape
    Solid(Mesh),
    Mesh(Mesh),
    Figure(Box<Figure>, Vec3, Vec3),
    /// Only how large it is
    Box(Vec3, Vec3),
    Billboard(f32, f32),
    Nothing,
}

#[derive(Default)]
pub struct Rays {
    pub bodies: HashMap<usize, Body>,
    /// All kinds of things that were numbered below this are known
    seen: i64,
    /// By the kind of thing: how far its middle is from its place, how far it reaches from there, and whether it is a part of the level. None: no ray meets it
    round: Vec<Option<(Vec3, f32, bool)>>,
}

impl Rays {
    /// Other things are there now
    pub fn forget(&mut self) { self.seen = 0 }
}

impl Body {
    fn round(&self) -> Option<(Vec3, f32, bool)> {
        let (low, high) = match self {
            Body::Solid(m) | Body::Mesh(m) if !m.triangles.is_empty() => m.bounds(),
            Body::Figure(_, low, high) | Body::Box(low, high) => (*low, *high),
            Body::Billboard(w, h) => return Some((Vec3::ZERO, w.hypot(*h) / 2.0, false)),
            _ => return None,
        };
        Some(((low + high) / 2.0, (high - low).length() / 2.0, matches!(self, Body::Solid(_))))
    }
}

fn threes(corners: &[Corner], triangles: &[u32]) -> Vec<[Vec3; 3]> { triangles.chunks_exact(3).map(|t| [0, 1, 2].map(|k| corners[t[k] as usize].place.into())).collect() }

/// The numbers of a .solid file: floor, wall or ceiling, and three corners. Or the first line of a landscape, see landscape() in lapix/assets.py
pub fn solid(name: &str, data: &[u8]) -> Option<Vec<[Vec3; 3]>> {
    if name.ends_with(".solid") {
        let numbers: Vec<f32> = data.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        return Some(numbers.chunks_exact(10).map(|n| [Vec3::new(n[1], n[2], n[3]), Vec3::new(n[4], n[5], n[6]), Vec3::new(n[7], n[8], n[9])]).collect());
    }
    let line = std::str::from_utf8(data.split(|b| *b == b'\n').next()?).ok()?;
    let words: Vec<&str> = line.split_whitespace().collect();
    let [_, _, width, depth, height, last, heights] = words[..] else { return None };
    let (width, depth, height, last): (f32, f32, f32, usize) = (width.parse().ok()?, depth.parse().ok()?, height.parse().ok()?, last.parse().ok()?);
    let rise: Vec<f32> = heights.as_bytes().chunks_exact(4).filter_map(|h| u32::from_str_radix(std::str::from_utf8(h).ok()?, 16).ok()).map(|h| h as f32 / 65535.0 * height).collect();
    if last == 0 || rise.len() != (last + 1) * (last + 1) { return None }
    let at = |c: usize, r: usize| Vec3::new((c as f32 / last as f32 - 0.5) * width, rise[r * (last + 1) + c], (r as f32 / last as f32 - 0.5) * depth);
    Some((0..last).flat_map(|r| (0..last).map(move |c| (c, r))).flat_map(|(c, r)| [[at(c, r), at(c + 1, r + 1), at(c + 1, r)], [at(c, r), at(c, r + 1), at(c + 1, r + 1)]]).collect())
}

/// Larger models are only met by their solid file: they are parts of a level to look at, and a browser gave them away. The same number is in web/play.js
const LARGE: usize = 300_000;

/// What a ray can meet of this kind of thing
fn read(world: &World, kind: usize) -> Body {
    let known = &world.project.things[kind];
    let flat = known.material.as_ref().and_then(|m| world.project.materials.iter().find(|n| n.name == *m)).is_some_and(|m| m.flat.is_some());
    if flat { return Body::Nothing }
    if let Some(name) = &known.solid {
        if let Some(all) = file(&world.files, name).and_then(|data| solid(name, &data)) { return Body::Solid(Mesh::new(all)) }
    }
    let half = Vec3::from(known.extent) / 2.0;
    let by_size = || if half.min_element() > 0.0 { Body::Box(-half, half) } else { Body::Nothing };
    let data = || known.file.as_deref().and_then(|name| file(&world.files, name)).filter(|d| known.shape == "figure" || d.len() <= LARGE);
    match known.shape.as_str() {
        "model" => data().and_then(|d| read_ply(&d).ok()).map_or_else(by_size, |m| Body::Mesh(Mesh::new(threes(&m.corners, &m.triangles)))),
        "figure" => data().and_then(|d| Figure::read(&d).ok()).map_or_else(by_size, |f| {
            let mut now = vec![];
            f.pose(0.0, &mut now);
            let (low, high) = now.iter().fold((Vec3::splat(f32::MAX), Vec3::splat(f32::MIN)), |(a, b), c| (a.min(c.place.into()), b.max(c.place.into())));
            let more = (high - low) * 0.5;                       // Arms and legs reach out
            Body::Figure(Box::new(f), low - more, high + more)
        }),
        "billboard" => known.size.map_or(Body::Nothing, |[w, h]| Body::Billboard(w, h)),
        "water" => { let [w, d] = known.size.unwrap_or([100.0; 2]); Body::Box(Vec3::new(-w / 2.0, -0.05, -d / 2.0), Vec3::new(w / 2.0, 0.05, d / 2.0)) }
        _ => Body::Nothing,
    }
}

pub fn look_up(world: &mut World, kind: usize) -> &Body {
    if !world.rays.bodies.contains_key(&kind) {
        let made = read(world, kind);
        world.rays.bodies.insert(kind, made);
    }
    &world.rays.bodies[&kind]
}

pub struct Hit { pub id: i64, pub scenery: bool, pub place: Vec3, pub facing: Vec3, pub far: f32 }

pub fn cast(world: &mut World, start: Vec3, way: Vec3, far: f32, without: &[i64]) -> Option<Hit> {
    let way = way.try_normalize()?;
    if world.rays.seen != world.next_number() {               // Something was created since the last ray
        let new: std::collections::BTreeSet<usize> = world.things.range(world.rays.seen..).filter_map(|(_, t)| t.kind).collect();
        world.rays.round.resize(world.project.things.len(), None);
        for kind in new { world.rays.round[kind] = look_up(world, kind).round() }
        world.rays.seen = world.next_number();
    }
    let ahead = world.seen_from().1;
    let right = Vec3::Y.cross(ahead).try_normalize().unwrap_or(Vec3::X);
    let (up, mut far, mut best) = (ahead.cross(right), far, None);
    for (&id, thing) in &world.things {
        let Some((kind, (middle, reach, scenery))) = thing.kind.and_then(|k| world.rays.round[k].map(|r| (k, r))) else { continue };
        if (!thing.visible || thing.material.is_none()) && !scenery || without.contains(&id) { continue }
        // Too far beside the line, whatever its shape is. Most of a city is
        let place = thing.matrix();
        let (middle, reach) = (place.transform_point3(middle), reach * thing.scale.abs().max_element().max(1.0));
        let along = (middle - start).dot(way);
        if along < -reach || along > far + reach || (middle - start - way * along).length_squared() > reach * reach * 1.0001 + 1e-6 { continue }
        let body = &world.rays.bodies[&kind];
        if let Body::Billboard(w, h) = body {
            let across = way.dot(ahead);
            if across.abs() < 1e-6 { continue }
            let t = (thing.at - start).dot(ahead) / across;
            let off = start + way * t - thing.at;
            if t >= 0.0 && t < far && off.dot(right).abs() <= w / 2.0 && off.dot(up).abs() <= h / 2.0 { (far, best) = (t, Some((id, scenery, -ahead * across.signum()))) }
            continue;
        }
        if thing.scale.abs().min_element() < 1e-6 { continue }
        let back = place.inverse();
        // The way isn't made one long again: so far along it is as far in the world
        let (from, own) = (back.transform_point3(start), back.transform_vector3(way));
        let posed;
        let found = match body {
            Body::Solid(m) | Body::Mesh(m) => m.hit(from, own, far).map(|(t, n)| (t, m.triangles[n])),
            Body::Figure(figure, low, high) if into_box(*low, *high, from, own.recip(), far) => {
                let mut now = vec![];
                figure.pose(thing.frame, &mut now);
                posed = threes(&now, &figure.triangles);
                posed.iter().filter_map(|c| through(c, from, own).map(|t| (t, *c))).filter(|h| h.0 < far).min_by(|a, b| a.0.total_cmp(&b.0))
            }
            Body::Box(low, high) => block(*low, *high).into_iter().filter_map(|c| through(&c, from, own).map(|t| (t, c))).filter(|h| h.0 < far).min_by(|a, b| a.0.total_cmp(&b.0)),
            _ => None,
        };
        if let Some((t, [a, b, c])) = found {
            let [a, b, c] = [a, b, c].map(|p| place.transform_point3(p));
            let facing = (b - a).cross(c - a).try_normalize().unwrap_or(-way);
            (far, best) = (t, Some((id, scenery, if facing.dot(way) > 0.0 { -facing } else { facing })));
        }
    }
    best.map(|(id, scenery, facing)| Hit { id, scenery, place: start + way * far, facing, far })
}

/// The twelve triangles of a box
pub fn block(low: Vec3, high: Vec3) -> Vec<[Vec3; 3]> {
    let p = |n: usize| Vec3::new(if n & 1 == 0 { low.x } else { high.x }, if n & 2 == 0 { low.y } else { high.y }, if n & 4 == 0 { low.z } else { high.z });
    [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]].iter().flat_map(|&[a, b, c, d]| [[p(a), p(b), p(c)], [p(a), p(c), p(d)]]).collect()
}

/// The line that the mouse points along, or the middle of the picture while the mouse is caught
fn from_mouse(world: &World) -> (Vec3, Vec3) {
    let camera = world.things[&CAMERA].at;
    let ahead = (world.target - camera).try_normalize().unwrap_or(Vec3::Z);
    if world.caught { return (camera, ahead) }
    through_picture(world, world.input.pointer)
}

/// The line that goes through a dot of the picture
pub fn through_picture(world: &World, [x, y]: [f32; 2]) -> (Vec3, Vec3) {
    let camera = world.things[&CAMERA].at;
    let ahead = (world.target - camera).try_normalize().unwrap_or(Vec3::Z);
    let right = Vec3::Y.cross(ahead).try_normalize().unwrap_or(Vec3::X);
    let [w, h] = world.project.size.map(|v| v as f32);
    let half = (world.view.to_radians() / 2.0).tan();
    (camera, ahead + right * ((2.0 * x - w) / h * half) + ahead.cross(right) * ((1.0 - 2.0 * y / h) * half))
}

/// "ray": a start, a way, how far, and the numbers of things it goes through. "under": how far, and the same
pub fn ask(world: &mut World, what: &str, numbers: &[f32], without: &str) -> Value {
    let without: Vec<i64> = without.split_whitespace().filter_map(|w| w.parse().ok()).collect();
    let (start, way, far) = match (what, numbers) {
        ("ray", &[x, y, z, a, b, c, far]) => (Vec3::new(x, y, z), Vec3::new(a, b, c), far),
        ("under", &[far]) => { let (start, way) = from_mouse(world); (start, way, far) }
        _ => return Value::Nothing,
    };
    let Some(hit) = cast(world, start, way, far, &without) else { return Value::Text(String::new()) };
    let (p, f) = (hit.place, hit.facing);
    Value::Text(format!("{}|{}|{}|{}|{}|{}|{}|{}|{}", hit.id, hit.scenery as u8, p.x, p.y, p.z, f.x, f.y, f.z, hit.far))
}

#[allow(dead_code)]
pub fn moved(triangles: &[[Vec3; 3]], place: Mat4) -> Vec<[Vec3; 3]> { triangles.iter().map(|t| t.map(|p| place.transform_point3(p))).collect() }

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project::Project;

    #[test]
    fn boxes_in_boxes_find_the_same() {
        let mut seed = 7u32;
        let mut dice = || { seed = seed.wrapping_mul(1664525).wrapping_add(1013904223); (seed >> 8) as f32 / 16777216.0 };
        let mut at = || Vec3::new(dice(), dice(), dice()) * 100.0;
        let all: Vec<[Vec3; 3]> = (0..3000).map(|_| { let p = at(); [p, p + at() * 0.05, p - at() * 0.05] }).collect();
        let mesh = Mesh::new(all.clone());
        let mut hits = 0;
        for n in 0..400 {
            let (start, end) = (at(), at());
            let mut way = (end - start).normalize();
            if n % 9 == 0 { way = Vec3::Y }
            let slow = all.iter().filter_map(|t| through(t, start, way)).filter(|t| *t < 60.0).min_by(f32::total_cmp);
            assert_eq!(slow, mesh.hit(start, way, 60.0).map(|h| h.0));
            hits += slow.is_some() as usize;
        }
        assert!(hits > 50);
        assert!(Mesh::new(vec![]).hit(Vec3::ZERO, Vec3::Z, 9.0).is_none());
    }

    #[test]
    fn meets_things_scenery_and_billboards() {
        let project = Project::read(br#"{"format": 1, "name": "Test", "size": [320, 240], "background": [0, 0, 0], "camera": {"at": [0, 5, 0], "target": [0, 5, 5], "far": 500},
            "materials": [{"name": "a"}, {"name": "p", "flat": "panel"}],
            "things": [{"name": "Floor", "shape": "model", "file": "none.ply", "solid": "f.solid", "material": "a", "hidden": true, "places": [{"at": [0, 1, 0]}]},
                       {"name": "Crate", "shape": "model", "file": "none.ply", "material": "a", "box": [2, 2, 2], "places": [{"at": [0, 5, 40], "scale": [2, 2, 2]}, {"at": [30, 5, 40], "turned": [0, 45, 0]}]},
                       {"name": "Sign", "shape": "billboard", "size": [4, 2], "material": "a", "places": [{"at": [0, 5, 20]}]}, {"name": "Panel", "shape": "model", "box": [9, 9, 9], "material": "p", "places": [{"at": [0, 5, 10]}]}]}"#).unwrap();
        let floor: Vec<u8> = [0.0f32, -99.0, 0.0, -99.0, 99.0, 0.0, -99.0, 0.0, 0.0, 99.0].iter().flat_map(|v| v.to_le_bytes()).collect();
        let w = &mut World::new(project, [("f.solid".to_string(), floor)].into()).unwrap();
        let hit = cast(w, Vec3::new(0.0, 5.0, 0.0), Vec3::Z * 3.0, 100.0, &[]).unwrap();
        assert_eq!((hit.id, hit.far, hit.facing), (5, 20.0, -Vec3::Z));
        let hit = cast(w, Vec3::new(0.0, 5.0, 0.0), Vec3::Z, 100.0, &[5]).unwrap();
        assert!(hit.id == 3 && (hit.far - 38.0).abs() < 1e-3 && !hit.scenery && hit.facing.distance(-Vec3::Z) < 1e-4);
        let hit = cast(w, Vec3::new(30.0, 5.0, 0.0), Vec3::Z, 100.0, &[]).unwrap();
        assert!(hit.id == 4 && (hit.far - (40.0 - 2f32.sqrt())).abs() < 1e-3);                 // Its edge
        let hit = cast(w, Vec3::new(0.0, 5.0, 0.0), -Vec3::Y, 100.0, &[]).unwrap();
        assert!(hit.id == 2 && hit.scenery && (hit.far - 4.0).abs() < 1e-4 && hit.facing == Vec3::Y);
        assert!(cast(w, Vec3::new(0.0, 5.0, 0.0), -Vec3::Y, 3.0, &[]).is_none() && cast(w, Vec3::ZERO, Vec3::ZERO, 9.0, &[]).is_none());
        // The mouse: in the middle, and a little to the right of the sign
        w.input.pointer = [160.0, 120.0];
        assert!(matches!(ask(w, "under", &[500.0], ""), Value::Text(t) if t.starts_with("5|0|")));
        let x = 160.0 + 2.5 / 20.0 / 36f32.to_radians().tan() * 120.0;
        w.input.pointer = [x, 120.0];
        assert!(matches!(ask(w, "under", &[500.0], ""), Value::Text(t) if !t.starts_with("5|")));
        w.things.get_mut(&5).unwrap().visible = false;
        w.caught = true;
        assert!(matches!(ask(w, "under", &[500.0], ""), Value::Text(t) if t.starts_with("3|0|")));
    }

    #[test]
    fn a_landscape() {
        let all = solid("hill.obj", b"# land 10 20 4 1 0000ffff00000000\nv 0 0 0\n").unwrap();
        assert_eq!(all.len(), 2);
        assert_eq!(all[0][2], Vec3::new(5.0, 4.0, -10.0));
    }
}
