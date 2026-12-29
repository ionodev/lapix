//! Things that fall, roll and push each other, by the crate rapier3d. Only games that have bodies start it, and only then a browser gets it.
use crate::project::{BodyKind, Physics};
use crate::world::{Value, World, CAMERA, TICK};
use glam::{Mat4, Quat, Vec3};
use rapier3d::prelude as r;
use std::collections::HashMap;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Kind { Still, Moved, Falls, Touch, Player }

struct One {
    body: r::RigidBodyHandle,
    collider: r::ColliderHandle,
    kind: Kind,
    /// What its place and angles were set to here. If they are others now, the rules or the wind moved it
    known: (Vec3, Vec3),
    scale: Vec3,
    on: bool,
    /// It is a part of the level
    level: bool,
    /// It hangs on something, and goes where that goes
    held: bool,
}

pub struct Bodies {
    how: Physics,
    /// Which of them belongs to a kind of thing
    kinds: HashMap<usize, usize>,
    /// Kinds with floors and walls
    solids: Vec<usize>,
    all: HashMap<i64, One>,
    world: r::PhysicsWorld,
    /// How many things there were, and the number of the next one
    seen: (usize, i64),
    /// What moved in the last tick: where it was and where it is
    moving: Vec<(i64, (Vec3, Quat), (Vec3, Quat))>,
    /// What the rules joined, by the numbers they know
    joints: HashMap<i64, r::ImpulseJointHandle>,
    made: i64,
    /// Stands still, for joints with the world itself
    anchor: Option<r::RigidBodyHandle>,
}

/// Units in a metre: a person is about 14 high. It only says how exact it has to be
const METRE: f32 = 8.0;

fn to(p: Vec3) -> r::Vector { r::Vector::new(p.x, p.y, p.z) }
fn from(p: r::Vector) -> Vec3 { Vec3::new(p.x, p.y, p.z) }
fn pose(at: Vec3, turn: Quat) -> r::Pose { r::Pose::from_parts(to(at), r::Rotation::from_xyzw(turn.x, turn.y, turn.z, turn.w)) }
fn of(pose: &r::Pose) -> (Vec3, Quat) { let q = pose.rotation; (from(pose.translation), Quat::from_xyzw(q.x, q.y, q.z, q.w)) }

/// None if the game has no bodies
pub fn new(world: &World) -> Result<Option<Box<Bodies>>, String> {
    let Some(how) = &world.project.physics else { return Ok(None) };
    let mut kinds = HashMap::new();
    for (n, body) in how.bodies.iter().enumerate() {
        let kind = world.project.things.iter().position(|t| t.name == body.things && (t.level == world.level || t.everywhere)).ok_or_else(|| format!("a body for the unknown thing {}", body.things))?;
        kinds.insert(kind, n);
    }
    let solids = (0..world.project.things.len()).filter(|n| world.project.things[*n].solid.is_some() && world.project.things[*n].level == world.level && !kinds.contains_key(n)).collect();
    let mut inner = r::PhysicsWorld::new();
    inner.gravity = to(how.gravity.into());
    inner.integration_parameters.dt = TICK;
    inner.integration_parameters.length_unit = METRE;
    Ok(Some(Box::new(Bodies { how: how.clone(), kinds, solids, all: HashMap::new(), world: inner, seen: (0, 0), moving: vec![], joints: HashMap::new(), made: 0, anchor: None })))
}

/// The shape of a body, and where its middle is beside the thing's place
fn shape(world: &mut World, kind: usize, how: &BodyKind, scale: Vec3) -> Option<(r::ColliderBuilder, Vec3)> {
    let extent = Vec3::from(world.project.things[kind].extent);
    let (mut low, mut high, mut points) = (extent / -2.0, extent / 2.0, vec![]);
    match crate::rays::look_up(world, kind) {
        crate::rays::Body::Mesh(m) | crate::rays::Body::Solid(m) if !m.triangles.is_empty() => {
            (low, high) = m.bounds();
            if how.shape == "hull" || how.shape == "mesh" { points = m.triangles.clone() }
        }
        crate::rays::Body::Figure(_, a, b) if extent == Vec3::ZERO => {          // Without the room for its arms
            let more = (*b - *a) / 4.0;
            (low, high) = (*a + more, *b - more);
        }
        _ => {}
    }
    let (mut middle, mut half) = ((low + high) / 2.0 * scale, (high - low) / 2.0 * scale.abs());
    let size = |n: usize| how.size.get(n).copied();
    let round = |half: Vec3| half.x.max(half.z);
    let made = match how.shape.as_str() {
        "ball" => r::ColliderBuilder::ball(size(0).unwrap_or(half.max_element()).max(0.01)),
        "cylinder" | "capsule" => {
            let (wide, high) = (size(0).map_or(round(half), |w| w / 2.0).max(0.01), size(1).map_or(half.y, |h| h / 2.0).max(0.01));
            if how.shape == "cylinder" { r::ColliderBuilder::cylinder(high, wide) } else { r::ColliderBuilder::capsule_y((high - wide).max(0.01), wide) }
        }
        "hull" => {
            let all: Vec<r::Vector> = points.iter().flatten().map(|p| to(*p * scale)).collect();
            middle = Vec3::ZERO;
            r::ColliderBuilder::convex_hull(&all)?
        }
        "mesh" => {
            middle = Vec3::ZERO;
            triangles(&points.iter().map(|t| t.map(|p| p * scale)).collect::<Vec<_>>())?
        }
        _ => {
            if how.size.len() == 3 { half = Vec3::new(how.size[0], how.size[1], how.size[2]) / 2.0 }
            let half = half.max(Vec3::splat(0.05));
            r::ColliderBuilder::cuboid(half.x, half.y, half.z)
        }
    };
    Some((made, middle))
}

fn triangles(all: &[[Vec3; 3]]) -> Option<r::ColliderBuilder> {
    let corners = all.iter().flatten().map(|p| to(*p)).collect();
    let faces = (0..all.len() as u32).map(|n| [n * 3, n * 3 + 1, n * 3 + 2]).collect();
    r::ColliderBuilder::trimesh(corners, faces).ok()
}

fn builder(kind: Kind) -> r::RigidBodyBuilder {
    match kind {
        Kind::Falls => r::RigidBodyBuilder::dynamic().ccd_enabled(true),
        Kind::Still => r::RigidBodyBuilder::fixed(),
        _ => r::RigidBodyBuilder::kinematic_position_based(),
    }
}

/// Whether it hangs on something. Let go, it flies on as fast as it was moved
fn hold(body: &mut r::RigidBody, one: &mut One, held: bool) {
    if held == one.held { return }
    let (way, spin) = (body.linvel(), body.angvel());
    body.set_body_type(if held { r::RigidBodyType::KinematicPositionBased } else { r::RigidBodyType::Dynamic }, true);
    if !held { body.set_linvel(way, true); body.set_angvel(spin, true) }
    one.held = held;
}

impl Bodies {
    fn add(&mut self, world: &mut World, id: i64) {
        let thing = &world.things[&id];
        let (at, turned, scale, group) = (world.stands.filter(|_| id == CAMERA).unwrap_or(thing.at), thing.turned, thing.scale, thing.kind);
        let (made, kind) = if id == CAMERA {
            let Some([half, high]) = self.how.player else { return };
            (Some(r::ColliderBuilder::capsule_y((high / 2.0 - half).max(0.01), half).friction(0.2)), Kind::Player)
        } else if let Some(&n) = group.and_then(|k| self.kinds.get(&k)) {
            let how = self.how.bodies[n].clone();
            let kind = match how.kind.as_str() { "still" => Kind::Still, "moved" => Kind::Moved, "touch" => Kind::Touch, _ => Kind::Falls };
            let made = shape(world, group.unwrap(), &how, scale).map(|(made, middle)| {
                let made = made.position(pose(middle, Quat::IDENTITY)).friction(how.grip).restitution(how.bounce).restitution_combine_rule(r::CoefficientCombineRule::Max);
                let made = made.mass(how.weight.max(0.001)).sensor(kind == Kind::Touch);
                if kind == Kind::Touch { made.active_collision_types(r::ActiveCollisionTypes::all()) } else { made }
            });
            (made, kind)
        } else {
            let place = Mat4::from_scale(scale);
            let made = match crate::rays::look_up(world, group.unwrap()) {
                crate::rays::Body::Solid(m) => triangles(&crate::rays::moved(&m.triangles, place)),
                _ => None,
            };
            (made.map(|m| m.friction(0.7)), Kind::Still)
        };
        let Some(made) = made else { log::warn!("{} has no shape for a body", world.name_of(&world.things[&id])); return };
        let turn = if kind == Kind::Player { Quat::IDENTITY } else { crate::attach::turn_of(turned) };
        let (body, collider) = self.world.insert(builder(kind).pose(pose(at - self.eyes(kind), turn)), made.user_data(id as u128));
        self.all.insert(id, One { body, collider, kind, known: (at, turned), scale, level: group.is_some_and(|k| self.solids.contains(&k)), on: true, held: false });
    }

    /// The player's place is where the eyes are
    fn eyes(&self, kind: Kind) -> Vec3 { if kind == Kind::Player { Vec3::Y * (self.how.player.unwrap()[1] / 2.0 - 1.0) } else { Vec3::ZERO } }

    fn remove(&mut self, id: i64) {
        if let Some(one) = self.all.remove(&id) { self.world.remove_body(one.body); }
    }

    /// What was created, destroyed or made larger
    fn look_again(&mut self, world: &mut World) {
        let gone: Vec<i64> = self.all.iter().filter(|(id, one)| world.things.get(id).is_none_or(|t| t.scale != one.scale)).map(|(id, _)| *id).collect();
        for id in gone { self.remove(id) }
        let new: Vec<i64> = world.things.iter().filter(|(id, t)| !self.all.contains_key(id) && (**id == CAMERA && self.how.player.is_some() || t.kind.is_some_and(|k| self.kinds.contains_key(&k) || self.solids.contains(&k)))).map(|(id, _)| *id).collect();
        for id in new { self.add(world, id) }
    }

    fn step(&mut self, world: &mut World) {
        let now = (world.things.len(), world.next_number());
        if now != self.seen {
            self.seen = now;
            self.look_again(world);
        }
        let mut other_size = false;
        let eyes = self.how.player.map_or(Vec3::ZERO, |_| self.eyes(Kind::Player));
        for (id, one) in &mut self.all {
            let Some(thing) = world.things.get(id) else { continue };
            other_size |= thing.scale != one.scale;
            let body = &mut self.world.bodies[one.body];
            // What can't be seen can't be bumped into, but zones are never seen
            let on = thing.visible || matches!(one.kind, Kind::Touch | Kind::Player) || thing.material.is_none();
            if on != one.on {
                body.set_enabled(on);
                one.on = on;
            }
            if one.kind == Kind::Falls {
                hold(body, one, world.links.of(*id).is_some());
            }
            let at = world.stands.filter(|_| one.kind == Kind::Player).unwrap_or(thing.at);
            if (at, thing.turned) == one.known { continue }
            let turn = if one.kind == Kind::Player { Quat::IDENTITY } else { crate::attach::turn_of(thing.turned) };
            let place = pose(at - if one.kind == Kind::Player { eyes } else { Vec3::ZERO }, turn);
            // Moving pushes what is in the way. What is suddenly somewhere else doesn't
            let slides = matches!(one.kind, Kind::Moved | Kind::Player | Kind::Touch) || one.held;
            if slides && at.distance(one.known.0) < METRE { body.set_next_kinematic_position(place) } else { body.set_position(place, true) }
            one.known = (at, thing.turned);
        }
        if other_size { self.look_again(world) }
        self.world.step();
        for (id, _, _) in self.moving.drain(..) {
            if let Some(thing) = world.things.get_mut(&id) { thing.fixed = None }
        }
        for (id, one) in &mut self.all {
            if one.kind != Kind::Falls || one.held || !one.on { continue }
            let body = &self.world.bodies[one.body];
            if body.is_sleeping() { continue }
            let (at, turn) = of(body.position());
            let Some(thing) = world.things.get_mut(id) else { continue };
            if !at.is_finite() || !turn.is_finite() { continue }
            let was = (thing.at, crate::attach::turn_of(thing.turned));
            (thing.at, thing.turned) = (at, crate::attach::angles_of(turn));
            one.known = (thing.at, thing.turned);
            self.moving.push((*id, was, (at, turn)));
        }
    }

    fn join(&mut self, how: &str, a: i64, b: i64, n: &[f32]) -> Result<i64, &'static str> {
        if n.len() < 14 || n.iter().any(|v| !v.is_finite()) { return Err("a joint needs places and numbers") }
        let first = self.all.get(&a).ok_or("only bodies can be joined, see World.add_body()")?.body;
        let other = if b == 0 {
            *self.anchor.get_or_insert_with(|| self.world.insert_body(r::RigidBodyBuilder::fixed()))
        } else {
            self.all.get(&b).ok_or("only bodies can be joined, see World.add_body()")?.body
        };
        if first == other { return Err("a body can't be joined with itself") }
        let (one, two) = (*self.world.bodies[first].position(), *self.world.bodies[other].position());
        let (at, there) = (to(Vec3::new(n[0], n[1], n[2])), to(Vec3::new(n[3], n[4], n[5])));
        let (here, there) = (one.inverse_transform_point(at), two.inverse_transform_point(there));
        let axis = Vec3::new(n[6], n[7], n[8]).try_normalize();
        let joint: r::GenericJoint = match how {
            "fixed" => {
                let turn = |p: &r::Pose, q: r::Vector| r::Pose::from_parts(q, p.rotation.inverse());
                r::FixedJointBuilder::new().local_frame1(turn(&one, here)).local_frame2(turn(&two, there)).contacts_enabled(false).build().into()
            }
            "ball" => r::SphericalJointBuilder::new().local_anchor1(here).local_anchor2(there).contacts_enabled(false).build().into(),
            "hinge" => {
                let axis = axis.ok_or("a hinge needs an axis such as (0, 1, 0)")?;
                // Its angle is 0 as the two stand now
                let turn = |p: &r::Pose, q: r::Vector| r::Pose::from_parts(q, p.rotation.inverse() * r::Rotation::from_rotation_arc(r::Vector::X, to(axis)));
                let mut made = r::GenericJointBuilder::new(r::JointAxesMask::LOCKED_REVOLUTE_AXES).local_frame1(turn(&two, there)).local_frame2(turn(&one, here)).contacts_enabled(false);
                if n[9] <= n[10] { made = made.limits(r::JointAxis::AngX, [n[9].to_radians(), n[10].to_radians()]) }
                if n[13] > 0.0 { made = made.motor_velocity(r::JointAxis::AngX, 0.0, n[13]) }
                let made = self.world.insert_impulse_joint(other, first, made.build());
                return Ok(self.keep(made));
            }
            "rope" => r::RopeJointBuilder::new(n[11].max(0.01)).local_anchor1(here).local_anchor2(there).build().into(),
            "spring" => r::SpringJointBuilder::new(n[11].max(0.0), n[12].max(0.0), n[13].max(0.0)).local_anchor1(here).local_anchor2(there).build().into(),
            _ => return Err("a joint can be fixed, hinge, ball, rope or spring"),
        };
        let made = self.world.insert_impulse_joint(first, other, joint);
        Ok(self.keep(made))
    }

    fn keep(&mut self, joint: r::ImpulseJointHandle) -> i64 {
        self.made += 1;
        self.joints.insert(self.made, joint);
        self.made
    }

    /// What touches a body now. A zone always reaches into the floor, so it doesn't count the level
    fn touching(&self, one: &One) -> Vec<i64> {
        let other = |a: r::ColliderHandle, b: r::ColliderHandle| if a == one.collider { b } else { a };
        let hits = self.world.contact_pairs_with(one.collider).filter(|p| p.has_any_active_contact()).map(|p| other(p.collider1, p.collider2));
        let inside = self.world.intersection_pairs_with(one.collider).filter(|p| p.4).map(|p| other(p.0, p.2));
        let mut found: Vec<i64> = hits.chain(inside).filter_map(|c| self.world.colliders.get(c)).map(|c| c.user_data as i64).filter(|id| one.kind != Kind::Touch || !self.all.get(id).is_some_and(|o| o.level)).collect();
        found.sort();
        found.dedup();
        found
    }
}

/// Before the things that hang on others get their places
pub fn step(world: &mut World) {
    let Some(mut bodies) = world.bodies.take() else { return };
    bodies.step(world);
    world.bodies = Some(bodies);
}

/// Before a picture: tumbling things between two ticks
pub fn settle(world: &mut World) {
    let Some(bodies) = &world.bodies else { return };
    for (id, was, now) in &bodies.moving {
        let Some(thing) = world.things.get_mut(id) else { continue };
        if thing.at != now.0 { thing.fixed = None; continue }               // The rules moved it
        let part = if was.0.distance(now.0) > METRE * 2.0 { 1.0 } else { world.part };
        thing.fixed = Some(Mat4::from_scale_rotation_translation(thing.scale, was.1.slerp(now.1, part), was.0.lerp(now.0, part)));
    }
}

/// "body ...": what the rules ask about a thing
pub fn act(world: &mut World, what: &str, id: i64, n: [f32; 6], at_place: bool) -> Value {
    let Some(bodies) = &mut world.bodies else { return Value::Nothing };
    // A thing that was created in this tick
    if !bodies.all.contains_key(&id) {
        let mut bodies = world.bodies.take().unwrap();
        bodies.look_again(world);
        world.bodies = Some(bodies);
    }
    let bodies = world.bodies.as_mut().unwrap();
    // It may have been let go in this tick
    if let Some(one) = bodies.all.get_mut(&id).filter(|one| one.kind == Kind::Falls) { hold(&mut bodies.world.bodies[one.body], one, world.links.of(id).is_some()) }
    let Some(one) = bodies.all.get(&id) else { return Value::Nothing };
    let falls = one.kind == Kind::Falls && !one.held;
    let list = |v: Vec3| Value::Text(format!("{}|{}|{}", v.x, v.y, v.z));
    let way = Vec3::new(n[0], n[1], n[2]);
    match what {
        "body touching" => return Value::Text(bodies.touching(one).iter().map(|id| format!("{id} ")).collect()),
        // It tells the rules that its place changes by itself
        "hit of" => return Value::Int(bodies.touching(one).first().copied().unwrap_or(0)),
        "body speed of" => return list(from(bodies.world.bodies[one.body].linvel())),
        "body spin of" => return list(from(bodies.world.bodies[one.body].angvel()).map(f32::to_degrees)),
        _ if !falls || !way.is_finite() => return Value::Nothing,
        "body speed" => bodies.world.bodies[one.body].set_linvel(to(way), true),
        "body spin" => bodies.world.bodies[one.body].set_angvel(to(way.map(f32::to_radians)), true),
        "body push" if at_place => bodies.world.bodies[one.body].apply_impulse_at_point(to(way), to(Vec3::new(n[3], n[4], n[5])), true),
        "body push" => bodies.world.bodies[one.body].apply_impulse(to(way), true),
        _ => return Value::Nothing,
    }
    Value::Int(1)
}

/// Joins two bodies, or one with the world if the other is 0. n: a place on the first one and one on the other, both in the world, an axis, the lowest
/// and the highest angle, a length, how stiff and how much it brakes. Gives the joint's number, or what is wrong
pub fn join(world: &mut World, how: &str, a: i64, b: i64, n: &[f32]) -> Value {
    let Some(mut bodies) = world.bodies.take() else { return Value::Text("this game has no bodies".into()) };
    if [a, b].iter().any(|id| *id != 0 && !bodies.all.contains_key(id)) { bodies.look_again(world) }
    let made = bodies.join(how, a, b, n);
    world.bodies = Some(bodies);
    made.map_or_else(|problem| Value::Text(problem.into()), Value::Int)
}

/// Whether a joint is still there. go: takes it away
pub fn joined(world: &mut World, number: i64, go: bool) -> Value {
    let Some(bodies) = &mut world.bodies else { return Value::Int(0) };
    let there = bodies.joints.get(&number).copied().filter(|j| bodies.world.impulse_joints.get(*j).is_some());
    if go || there.is_none() { bodies.joints.remove(&number); }
    if let (true, Some(joint)) = (go, there) { bodies.world.remove_impulse_joint(joint); }
    Value::Int(there.is_some() as i64)
}

pub fn gravity(world: &mut World, way: Vec3) -> Value {
    let Some(bodies) = &mut world.bodies else { return Value::Nothing };
    bodies.world.gravity = to(way);
    bodies.world.wake_up_all(true);
    Value::Int(1)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project::Project;

    fn world(bodies: &str) -> World {
        let text = r#"{"format": 1, "name": "Test", "size": [320, 240], "background": [0, 0, 0], "camera": {"at": [0, 14, -40], "target": [0, 14, 0], "far": 500}, "materials": [{"name": "a"}],
            "things": [{"name": "Floor", "shape": "empty", "solid": "f.solid", "places": [{"at": [0, 0, 0]}]}, {"name": "Crate", "shape": "model", "material": "a", "box": [8, 8, 8], "places": [{"at": [0, 20, 0], "turned": [0, 30, 0]}]},
                       {"name": "Ball", "shape": "model", "material": "a", "box": [4, 4, 4], "places": [{"at": [30, 20, 0]}]}, {"name": "Lift", "shape": "model", "material": "a", "box": [10, 2, 10], "places": [{"at": [-40, 1, 0]}]},
                       {"name": "Zone", "shape": "empty", "box": [20, 6, 20], "places": [{"at": [0, 3, 0]}]}], "physics": BODIES}"#;
        let project = Project::read(text.replace("BODIES", bodies).as_bytes()).unwrap();
        let floor: Vec<u8> = [0.0f32, -300.0, 0.0, -300.0, 300.0, 0.0, -300.0, 300.0, 0.0, 300.0, 0.0, -300.0, 0.0, -300.0, 300.0, 0.0, 300.0, -300.0, 0.0, 300.0].iter().flat_map(|v| v.to_le_bytes()).collect();
        World::new(project, [("f.solid".to_string(), floor)].into()).unwrap()
    }
    const ALL: &str = r#"{"gravity": [0, -80, 0], "player": [3, 14.5], "bodies": [{"things": "Crate", "kind": "falls", "weight": 20}, {"things": "Ball", "kind": "falls", "shape": "ball", "weight": 1, "bounce": 0.8}, {"things": "Lift", "kind": "moved"}, {"things": "Zone", "kind": "touch"}]}"#;
    fn ticks(w: &mut World, n: usize, mut each: impl FnMut(&mut World, usize)) { for k in 0..n { w.remember(); each(w, k); w.tick() } }
    fn named(w: &World, name: &str) -> i64 { *w.things.iter().find(|(_, t)| w.name_of(t) == name).unwrap().0 }
    fn touching(w: &mut World, id: i64) -> String { match act(w, "body touching", id, [0.0; 6], false) { Value::Text(t) => t, other => panic!("{other:?}") } }

    #[test]
    fn they_fall_bounce_and_touch() {
        let w = &mut world(ALL);
        let (crate_, ball, zone, floor) = (named(w, "Crate"), named(w, "Ball"), named(w, "Zone"), named(w, "Floor"));
        let (mut highest, mut down) = (0.0f32, false);
        ticks(w, 240, |w, _| { let y = w.things[&ball].at.y; down |= y < 3.0; if down { highest = highest.max(y) } });
        let one = &w.things[&crate_];
        assert!((one.at.y - 4.0).abs() < 0.15 && (one.turned.y - 30.0).abs() < 2.0 && one.turned.x.abs() < 1.0, "{} {}", one.at, one.turned);
        assert!(highest > 9.0 && highest < 20.0, "it bounced up to {highest}");
        assert_eq!(touching(w, crate_), format!("{floor} {zone} "));
        assert_eq!(touching(w, zone), format!("{crate_} "));
        // A push of its weight times 30 makes it 30 fast
        assert_eq!(act(w, "body push", crate_, [600.0, 0.0, 0.0, 0.0, 0.0, 0.0], false), Value::Int(1));
        assert!(matches!(act(w, "body speed of", crate_, [0.0; 6], false), Value::Text(t) if t.starts_with("30|") || t.starts_with("29.99") || t.starts_with("30.00")));
        assert_eq!(act(w, "body push", zone, [1.0; 6], false), Value::Nothing);
        ticks(w, 60, |_, _| {});
        assert!(w.things[&crate_].at.x > 2.0);
        // The rules put it somewhere else, and it falls from there
        ticks(w, 10, |w, k| if k == 0 { w.things.get_mut(&crate_).unwrap().at = Vec3::new(0.0, 50.0, 0.0) });
        assert!(w.things[&crate_].at.y < 50.0 && w.things[&crate_].at.y > 40.0);
    }

    #[test]
    fn a_lift_carries_and_the_player_pushes() {
        let w = &mut world(ALL);
        let (crate_, lift, ball) = (named(w, "Crate"), named(w, "Lift"), named(w, "Ball"));
        w.things.get_mut(&crate_).unwrap().at = Vec3::new(-40.0, 6.2, 0.0);
        w.things.get_mut(&ball).unwrap().at = Vec3::new(0.0, 2.0, 0.0);
        ticks(w, 30, |_, _| {});
        ticks(w, 120, |w, _| w.things.get_mut(&lift).unwrap().at.y += 0.2);
        assert!((w.things[&crate_].at.y - 30.0).abs() < 0.5, "{}", w.things[&crate_].at);
        ticks(w, 100, |w, _| w.things.get_mut(&CAMERA).unwrap().at.z += 0.5);
        assert!(w.things[&ball].at.z > 13.0, "{}", w.things[&ball].at);
    }

    #[test]
    fn held_and_thrown() {
        let w = &mut world(ALL);
        let ball = named(w, "Ball");
        crate::attach::act(w, "attach", ball, CAMERA, "", Vec3::new(0.0, 0.0, 6.0), Vec3::ZERO);
        ticks(w, 30, |w, _| { w.things.get_mut(&CAMERA).unwrap().at.x += 0.5; w.target.x += 0.5 });
        assert!((w.things[&ball].at.y - 14.0).abs() < 0.01, "{}", w.things[&ball].at);
        crate::attach::act(w, "detach", ball, 0, "", Vec3::ZERO, Vec3::ZERO);
        ticks(w, 10, |_, _| {});
        assert!(w.things[&ball].at.x > 18.0 && w.things[&ball].at.y < 14.0, "{}", w.things[&ball].at);
    }

    #[test]
    fn created_hidden_and_destroyed() {
        let w = &mut world(ALL);
        let ball = named(w, "Ball");
        let place = |w: &mut World| w.access(&[Value::Int(1), Value::Text("do".into()), Value::Text("create".into()), Value::Text("Ball".into())]);
        let Value::Int(new) = place(w) else { panic!() };
        w.things.get_mut(&new).unwrap().at = Vec3::new(60.0, 40.0, 0.0);
        ticks(w, 20, |_, _| {});
        assert!(w.things[&new].at.y < 40.0);
        w.things.get_mut(&new).unwrap().visible = false;
        w.things.remove(&ball);
        ticks(w, 1, |_, _| {});
        let still = w.things[&new].at;
        ticks(w, 20, |_, _| {});
        assert_eq!(w.things[&new].at, still);
        assert_eq!(act(w, "body touching", ball, [0.0; 6], false), Value::Nothing);
    }

    #[test]
    fn joints_hold() {
        let w = &mut world(ALL);
        let (crate_, ball) = (named(w, "Crate"), named(w, "Ball"));
        let numbers = |at: [f32; 3], to: [f32; 3], axis: [f32; 3], more: [f32; 5]| [&at[..], &to[..], &axis[..], &more[..]].concat();
        let put = |w: &mut World, id: i64, at: Vec3| { let t = w.things.get_mut(&id).unwrap(); t.at = at; t.turned = Vec3::ZERO };
        // A rope from the world, with a ball on it
        put(w, ball, Vec3::new(30.0, 30.0, 0.0));
        put(w, crate_, Vec3::new(0.0, 30.0, 0.0));
        ticks(w, 1, |_, _| {});
        let Value::Int(rope) = join(w, "rope", ball, 0, &numbers([30.0, 30.0, 0.0], [30.0, 40.0, 0.0], [0.0; 3], [1.0, 0.0, 12.0, 0.0, 0.0])) else { panic!() };
        // A door that opens up to 90 degrees around its edge
        let at = w.things[&crate_].at;
        let edge = [at.x - 4.0, at.y, at.z];
        let Value::Int(hinge) = join(w, "hinge", crate_, 0, &numbers(edge, edge, [0.0, 1.0, 0.0], [0.0, 90.0, 0.0, 0.0, 0.0])) else { panic!() };
        ticks(w, 180, |_, _| {});
        let away = w.things[&ball].at.distance(Vec3::new(30.0, 40.0, 0.0));
        assert!(away < 12.5 && w.things[&ball].at.y > 27.0, "the ball hangs {away} below at {}", w.things[&ball].at);
        assert!((w.things[&crate_].at - at).length() < 0.6, "the door doesn't fall: {}", w.things[&crate_].at);
        act(w, "body push", crate_, [0.0, 0.0, -400.0, 0.0, 0.0, 0.0], false);
        ticks(w, 240, |w, _| { act(w, "body push", crate_, [0.0, 0.0, -10.0, 0.0, 0.0, 0.0], false); });
        let now = w.things[&crate_].at - Vec3::from(edge);
        assert!((now.length() - 4.0).abs() < 0.4 && now.z < -3.0 && now.x > -1.0, "it opened: {now}");
        // Let go, they fall
        assert_eq!((joined(w, rope, false), joined(w, rope, true), joined(w, rope, false)), (Value::Int(1), Value::Int(1), Value::Int(0)));
        joined(w, hinge, true);
        ticks(w, 180, |_, _| {});
        assert!(w.things[&ball].at.y < 15.0 && w.things[&crate_].at.y < 6.0, "{} {}", w.things[&ball].at, w.things[&crate_].at);
        // A joint ends with one of its things
        let at = w.things[&ball].at.to_array();
        let Value::Int(two) = join(w, "ball", ball, crate_, &numbers(at, at, [0.0; 3], [1.0, 0.0, 0.0, 0.0, 0.0])) else { panic!() };
        w.things.remove(&ball);
        ticks(w, 2, |_, _| {});
        assert_eq!(joined(w, two, false), Value::Int(0));
        assert!(matches!(join(w, "glue", crate_, 0, &[0.0; 14]), Value::Text(_)) && matches!(join(w, "ball", 9999, 0, &[0.0; 14]), Value::Text(_)));
    }

    #[test]
    fn nothing_without_bodies() {
        let w = &mut world("null");
        assert!(w.bodies.is_none());
        ticks(w, 5, |_, _| {});
        assert_eq!(w.things[&named(w, "Crate")].at.y, 20.0);
        assert_eq!(gravity(w, Vec3::ZERO), Value::Nothing);
    }
}
