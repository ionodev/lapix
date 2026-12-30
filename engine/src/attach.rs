//! Things that are fixed to others, also to a bone of a figure or to the camera. Costs nothing while nothing is.
use crate::figure::Figure;
use crate::world::{Thing, Value, World, CAMERA};
use glam::{EulerRot, Mat4, Quat, Vec3};
use std::collections::HashMap;

struct Link {
    what: i64,
    to: i64,
    bone: Option<usize>,
    /// In units of the world, however large the other one is made
    at: Vec3,
    turned: Quat,
}

#[derive(Default)]
pub struct Links {
    /// Those that others hang on come first
    all: Vec<Link>,
    /// The bones of figures that something hangs on, by their kind
    pub(crate) figures: HashMap<usize, Figure>,
}

impl Links {
    /// This one is away, and what hung on it is free
    pub fn gone(&mut self, thing: i64) { self.all.retain(|l| l.what != thing && l.to != thing) }
    pub fn of(&self, thing: i64) -> Option<i64> { self.all.iter().find(|l| l.what == thing).map(|l| l.to) }
}

pub fn turn_of(turned: Vec3) -> Quat {
    let t = turned * (std::f32::consts::PI / 180.0);
    Quat::from_euler(EulerRot::ZYX, t.z, t.y, t.x)
}

pub fn angles_of(turn: Quat) -> Vec3 {
    let (z, y, x) = turn.to_euler(EulerRot::ZYX);
    let one = Vec3::new(x, y, z).map(f32::to_degrees);
    // The same turn can be said in two ways. What stands upright shall only be turned around y
    if one.x.abs() + one.z.abs() <= 180.0 { return one }
    let round = |v: f32| (v + 180.0).rem_euclid(360.0) - 180.0;
    Vec3::new(round(one.x + 180.0), round(180.0 - one.y), round(one.z + 180.0))
}

/// The way the camera looks as a turn: z ahead, y up
fn looking(ahead: Vec3) -> Quat {
    let right = Vec3::Y.cross(ahead).try_normalize().unwrap_or(Vec3::X);
    Quat::from_mat3(&glam::Mat3::from_cols(right, ahead.cross(right), ahead)).normalize()
}

/// Where a thing is, how it is turned and its size, between the last tick and this one
fn place_of(world: &World, id: i64, part: f32) -> Option<(Vec3, Quat, Vec3)> {
    let thing = world.things.get(&id)?;
    if id == CAMERA {
        let (at, ahead) = if part < 1.0 { world.seen_from() } else { (thing.at, (world.target - thing.at).try_normalize().unwrap_or(Vec3::Z)) };
        return Some((at, looking(ahead), Vec3::ONE));
    }
    if part < 1.0 {
        let (_, turn, at) = thing.matrix_between(part).to_scale_rotation_translation();
        return Some((at, turn, thing.scale));
    }
    Some((thing.at, turn_of(thing.turned), thing.scale))
}

fn hang(world: &World, link: &Link, part: f32) -> Option<(Vec3, Quat)> {
    let (at, turn, scale) = place_of(world, link.to, part)?;
    let (mut from, mut own) = (Vec3::ZERO, Quat::IDENTITY);
    if let Some(bone) = link.bone {
        let other = &world.things[&link.to];
        (from, own) = world.links.figures.get(&other.kind?)?.bone_at(bone, other.frame);
    }
    Some((at + turn * (from * scale + own * link.at), (turn * own * link.turned).normalize()))
}

/// After a tick: the rules read these places
pub fn follow(world: &mut World) {
    if world.links.all.is_empty() { return }
    let links = std::mem::take(&mut world.links.all);
    let mut kept = Vec::with_capacity(links.len());
    for link in links {
        if world.is_asleep(link.what) { kept.push(link); continue }
        if !world.things.contains_key(&link.what) { continue }
        match hang(world, &link, 1.0) {
            Some((at, turn)) => {
                let thing = world.things.get_mut(&link.what).unwrap();
                (thing.at, thing.turned, thing.fixed) = (at, angles_of(turn), None);
                kept.push(link);
            }
            // What it hung on is gone: it stays where it is
            None => world.things.get_mut(&link.what).unwrap().fixed = None,
        }
    }
    world.links.all = kept;
}

/// Before a picture: exactly where they are at the moment that is drawn, so that nothing trembles in a hand
pub fn settle(world: &mut World) {
    #[cfg(feature = "bodies")]
    crate::bodies::settle(world);
    for n in 0..world.links.all.len() {
        let link = &world.links.all[n];
        let Some((at, turn)) = hang(world, link, world.part) else { continue };
        let what = link.what;
        if let Some(thing) = world.things.get_mut(&what) { thing.fixed = Some(Mat4::from_scale_rotation_translation(thing.scale, turn, at)) }
    }
}

/// "attach": to whom, which bone or "", a place beside it and angles. "detach". "attached to"
pub fn act(world: &mut World, what: &str, id: i64, to: i64, bone: &str, at: Vec3, turned: Vec3) -> Value {
    if what == "attached to" { return Value::Int(world.links.of(id).unwrap_or(0)) }
    let before = world.links.all.len();
    world.links.all.retain(|l| l.what != id);
    if let Some(thing) = world.things.get_mut(&id) { thing.fixed = None }
    if what == "detach" { return Value::Int((world.links.all.len() < before) as i64) }
    // Nobody can hang on something that hangs on them
    let mut above = Some(to);
    while let Some(one) = above {
        if one == id { return Value::Text("they would hang on each other".into()) }
        above = world.links.of(one);
    }
    let Some(kind) = world.things.get(&to).map(|t: &Thing| t.kind) else { return Value::Nothing };
    let mut number = None;
    if !bone.is_empty() {
        let Some(kind) = kind.filter(|n| world.project.things[*n].shape == "figure") else { return Value::Text("only animated models have bones".into()) };
        if let std::collections::hash_map::Entry::Vacant(free) = world.links.figures.entry(kind) {
            let read = world.project.things[kind].file.as_deref().and_then(|name| crate::rays::file(&world.files, name)).and_then(|data| Figure::read(&data).ok());
            let Some(figure) = read else { return Value::Nothing };
            free.insert(figure.only_bones());
        }
        let figure = &world.links.figures[&kind];
        number = figure.find(bone);
        if number.is_none() { return Value::Text(format!("it has no bone {bone:?}, only: {}", figure.names().join(", "))) }
    }
    world.links.all.push(Link { what: id, to, bone: number, at, turned: turn_of(turned) });
    // A thing that already carried others now comes before them
    let depth = |links: &Links, id: i64| std::iter::successors(links.of(id), |&up| links.of(up)).count();
    let deep: HashMap<i64, usize> = world.links.all.iter().map(|l| (l.what, depth(&world.links, l.what))).collect();
    world.links.all.sort_by_key(|l| deep[&l.what]);
    follow(world);
    Value::Int(1)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project::Project;

    fn world() -> World {
        let project = Project::read(br#"{"format": 1, "name": "Test", "size": [320, 240], "background": [0, 0, 0], "camera": {"at": [0, 10, 0], "target": [5, 10, 0], "far": 100},
            "materials": [{"name": "a"}], "things": [{"name": "Box", "shape": "model", "material": "a", "places": [{"at": [10, 0, 0]}, {"at": [0, 0, 0]}, {"at": [0, 0, 0]}]}]}"#).unwrap();
        World::new(project, Default::default()).unwrap()
    }
    fn near(a: Vec3, b: Vec3) { assert!(a.distance(b) < 1e-3, "{a} is not {b}") }

    #[test]
    fn they_follow_turned_and_in_a_chain() {
        let w = &mut world();
        // 4 hangs on 3 before 3 hangs on 2
        assert_eq!(act(w, "attach", 4, 3, "", Vec3::Y, Vec3::ZERO), Value::Int(1));
        assert_eq!(act(w, "attach", 3, 2, "", Vec3::Z * 5.0, Vec3::new(0.0, 90.0, 0.0)), Value::Int(1));
        assert!(matches!(act(w, "attach", 2, 4, "", Vec3::Y, Vec3::ZERO), Value::Text(_)));
        w.remember();
        w.things.get_mut(&2).unwrap().turned = Vec3::new(0.0, 90.0, 0.0);
        w.tick();
        near(w.things[&3].at, Vec3::new(15.0, 0.0, 0.0));
        near(w.things[&4].at, Vec3::new(15.0, 1.0, 0.0));
        assert!((w.things[&3].turned.y.abs() - 180.0).abs() < 0.01);
        w.remember();
        w.things.get_mut(&2).unwrap().at = Vec3::new(12.0, 0.0, 0.0);
        w.tick();
        w.part = 0.5;
        settle(w);
        near(w.things[&3].matrix_between(0.5).w_axis.truncate(), Vec3::new(16.0, 0.0, 0.0));
        assert_eq!(act(w, "detach", 3, 0, "", Vec3::ZERO, Vec3::ZERO), Value::Int(1));
        w.things.get_mut(&2).unwrap().at = Vec3::ZERO;
        w.tick();
        near(w.things[&3].at, Vec3::new(17.0, 0.0, 0.0));
        w.things.remove(&3);
        w.tick();
        near(w.things[&4].at, Vec3::new(17.0, 1.0, 0.0));
        assert!(w.links.all.is_empty());
    }

    #[test]
    fn in_the_hand_of_the_camera() {
        let w = &mut world();
        act(w, "attach", 3, CAMERA, "", Vec3::new(1.0, -1.0, 3.0), Vec3::ZERO);
        w.tick();
        near(w.things[&3].at, Vec3::new(3.0, 9.0, -1.0));             // It looks along x, so its right side is towards -z
        for t in [Vec3::new(20.0, -70.0, 130.0), Vec3::new(-80.0, 10.0, 5.0)] { near(turn_of(angles_of(turn_of(t))) * Vec3::ONE, turn_of(t) * Vec3::ONE) }
    }
}
