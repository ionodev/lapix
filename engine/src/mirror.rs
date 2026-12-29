//! Light on wet ground: each lamp near the camera shows as a streak where a mirror would show it, in three pieces, because the ground is
//! wet in some places and dry in others. It changes with every step, so the rules would be busy with nothing else.
use crate::world::World;
use glam::Vec3;
use serde::Deserialize;
use std::collections::HashMap;

#[derive(Deserialize, Clone)]
pub struct Kind {
    /// The name of its things, which lie flat and are one unit wide and long. Three for each light at once
    pub things: String,
    pub count: usize,
    pub wide: f32,
    /// How long the streaks are
    pub long: f32,
}

#[derive(Deserialize, Clone)]
pub struct Mirror {
    /// Where the squares of the ground begin, in x and z. They go on to the right and towards the camera's start
    pub corner: [f32; 2],
    pub cell: f32,
    /// Level squares under the open sky: column, row, height
    pub ground: Vec<(i32, i32, f32)>,
    pub kinds: Vec<Kind>,
    /// x, y, z and the number of its kind
    pub lights: Vec<[f32; 4]>,
    /// How far away streaks are seen
    pub near: f32,
    /// Upright metal: x, y of its foot, z, how it is turned in degrees, half its width, its height
    #[serde(default)]
    pub walls: Vec<[f32; 6]>,
    /// x, y of its foot, z, radius, height
    #[serde(default)]
    pub posts: Vec<[f32; 5]>,
    /// The things that show the light on walls and on posts
    #[serde(default)]
    pub metal: [String; 2],
}

#[derive(Default)]
pub struct Shine {
    /// Twice how far streaks are seen: how wide the parts of the map are in which lights are kept
    part: f32,
    ground: HashMap<(i32, i32), f32>,
    /// Lights by where they are
    lights: HashMap<(i32, i32), Vec<(Vec3, usize)>>,
    things: Vec<Vec<i64>>,
    metal: [Vec<i64>; 2],
    seen_from: Option<Vec3>,
    /// 0 dry, 1 after rain
    pub wet: f32,
}

/// How well the ground mirrors at a place, from 0 to 1. It belongs to the place, so walking past changes every streak
fn wetness(x: f32, z: f32) -> f32 {
    (0.42 + 0.3 * (0.55 * x + 1.7 * (0.23 * z).sin()).sin() * (0.47 * z + 1.3 * (0.31 * x).sin()).sin() + 0.2 * (1.9 * x + 0.8 * z).sin() * (1.6 * z - 0.7 * x).sin()).max(0.0)
}

impl Shine {
    pub fn new(how: &Mirror, find: impl Fn(&str) -> Vec<i64>) -> Shine {
        let mut lights: HashMap<_, Vec<_>> = HashMap::new();
        for &[x, y, z, kind] in &how.lights {
            lights.entry(((x / how.near / 2.0).floor() as i32, (z / how.near / 2.0).floor() as i32)).or_default().push((Vec3::new(x, y, z), kind as usize));
        }
        Shine { part: how.near * 2.0, ground: how.ground.iter().map(|&(a, b, h)| ((a, b), h)).collect(), lights, things: how.kinds.iter().map(|k| find(&k.things)).collect(), metal: [find(&how.metal[0]), find(&how.metal[1])], seen_from: None, wet: 1.0 }
    }
    /// All lights in the parts of the map around a place
    pub fn around(&self, at: Vec3) -> impl Iterator<Item = Vec3> + '_ {
        let (a, b) = ((at.x / self.part).floor() as i32, (at.z / self.part).floor() as i32);
        (-1..=1).flat_map(move |i| (-1..=1).map(move |j| (a + i, b + j))).filter_map(|key| self.lights.get(&key)).flatten().map(|l| l.0)
    }
    pub fn again(&mut self) { self.seen_from = None }
}

/// Before each picture, for the eye at this place
pub fn reflect(world: &mut World, eye: Vec3) {
    let Some(mut shine) = world.shine.take() else { return };
    let Some(how) = world.project.mirror.take() else { return };         // Lent, not copied: it is large
    if shine.seen_from.is_none_or(|from| from.distance_squared(eye) > 0.0009) {
        shine.seen_from = Some(eye);
        let at = |x: f32, z: f32| shine.ground.get(&(((x - how.corner[0]) / how.cell).floor() as i32, ((how.corner[1] - z) / how.cell).floor() as i32)).copied();
        let here = at(eye.x, eye.z).filter(|h| (-4.0..40.0).contains(&(eye.y - h)) && shine.wet > 0.0);
        let mut found: Vec<Vec<(f32, Vec3)>> = vec![vec![]; how.kinds.len()];
        if let Some(here) = here {
            let (a, b) = ((eye.x / how.near / 2.0).floor() as i32, (eye.z / how.near / 2.0).floor() as i32);
            for key in (-1..=1).flat_map(|i| (-1..=1).map(move |j| (a + i, b + j))) {
                for &(light, kind) in shine.lights.get(&key).into_iter().flatten() {
                    let away = (light.x - eye.x).hypot(light.z - eye.z);
                    if light.y > here + 3.0 && away < 2.2 * how.near { found[kind].push((away, light)) }
                }
            }
        }
        for ((kind, things), mut lights) in how.kinds.iter().zip(&shine.things).zip(found) {
            lights.sort_by(|a, b| a.0.total_cmp(&b.0));
            for (n, id) in things.iter().enumerate() {
                let Some(thing) = world.things.get_mut(id) else { continue };
                thing.visible = false;
                let (Some(&(_, light)), Some(here)) = (lights.get(n / 3).filter(|_| n / 3 < kind.count), here) else { continue };
                let part = (eye.y - here) / (eye.y + light.y - 2.0 * here);
                let (x, z) = (eye.x + (light.x - eye.x) * part, eye.z + (light.z - eye.z) * part);
                let far = (x - eye.x).hypot(z - eye.z);
                if far <= 1.0 || far >= how.near { continue }
                let (turn, long) = ((light.x - eye.x).atan2(light.z - eye.z), (3.0 + 0.42 * far) * kind.long);
                let along = (n % 3) as f32 - 1.0;
                let (x, z) = (x + along * 0.36 * long * turn.sin(), z + along * 0.36 * long * turn.cos());
                let wet = shine.wet * wetness(x, z) * (0.35 + far / 45.0).min(1.0) * if along == 0.0 { 1.0 } else { 0.75 };
                if wet <= 0.12 || at(x, z) != Some(here) { continue }
                thing.visible = true;
                thing.put(Vec3::new(x, here + 0.75, z), Vec3::new(0.0, turn.to_degrees(), 0.0), Vec3::new((kind.wide + 3.0 * part) * (0.3 + 0.8 * wet), 1.0, long * (0.15 + 0.6 * wet)));
            }
        }
        on_metal(world, &shine, &how, eye);
    }
    (world.shine, world.project.mirror) = (Some(shine), Some(how));
}

/// The same on shutters and posts: the nearest of them, each with the lamp nearest to it
fn on_metal(world: &mut World, shine: &Shine, how: &Mirror, eye: Vec3) {
    let lamp = |at: Vec3| shine.around(at).filter(|l| l.y > at.y + 6.0 && l.y < at.y + 60.0).map(|l| ((l.x - at.x).hypot(l.z - at.z), l)).filter(|l| l.0 < 90.0).min_by(|a, b| a.0.total_cmp(&b.0)).map(|l| l.1);
    let mut show = |ids: &[i64], mut found: Vec<(f32, Vec3, f32, Vec3)>| {
        found.sort_by(|a, b| a.0.total_cmp(&b.0));
        for (n, id) in ids.iter().enumerate() {
            let Some(thing) = world.things.get_mut(id) else { continue };
            thing.visible = found.get(n).is_some();
            if let Some(&(_, at, yaw, scale)) = found.get(n) { thing.put(at, Vec3::new(0.0, yaw, 0.0), scale) }
        }
    };
    let close = |x: f32, y: f32, z: f32, far: f32| (x - eye.x).abs() < far && (z - eye.z).abs() < far && (y - eye.y).abs() < 40.0;
    show(&shine.metal[0], how.walls.iter().filter(|w| !shine.metal[0].is_empty() && close(w[0], w[1], w[2], 110.0)).filter_map(|&[x, y, z, yaw, half, high]| {
        let (s, c) = yaw.to_radians().sin_cos();
        let foot = Vec3::new(x, y, z);
        let light = lamp(foot)?;
        let out = |p: Vec3| (p.x - x) * s + (p.z - z) * c;       // How far something is before the wall, and along it
        let along = |p: Vec3| (p.x - x) * c - (p.z - z) * s;
        let (a, b) = (out(eye), out(light));
        if a < 1.0 || b < 1.0 { return None }
        let part = a / (a + b);
        let (u, up) = (along(eye) + (along(light) - along(eye)) * part, eye.y + (light.y - eye.y) * part - y);
        if u.abs() > half || up > high * 1.3 { return None }
        Some((a.hypot(along(eye) - u), Vec3::new(x + c * u + s * 0.35, y + up.clamp(high * 0.4, high * 0.6), z - s * u + c * 0.35), yaw + 90.0, Vec3::new(1.0, high * 0.7, 3.2)))
    }).collect());
    show(&shine.metal[1], how.posts.iter().filter(|p| !shine.metal[1].is_empty() && close(p[0], p[1], p[2], 80.0)).filter_map(|&[x, y, z, radius, high]| {
        let foot = Vec3::new(x, y, z);
        let light = shine.around(foot).filter(|l| l.y > y + 6.0 && l.y < y + 60.0).map(|l| ((l.x - x).hypot(l.z - z), l)).filter(|l| l.0 > 12.0 && l.0 < 160.0).min_by(|a, b| a.0.total_cmp(&b.0))?.1;
        let (a, b) = ((eye.x - x).atan2(eye.z - z), (light.x - x).atan2(light.z - z));
        let turn = std::f32::consts::PI;
        let middle = a + ((b - a + turn).rem_euclid(2.0 * turn) - turn) / 2.0;                 // Between the eye and the light
        Some(((eye.x - x).hypot(eye.z - z), Vec3::new(x + (radius + 0.06) * middle.sin(), y + high * 0.5, z + (radius + 0.06) * middle.cos()), middle.to_degrees(), Vec3::new(radius * 0.7, high * 0.8, 1.0)))
    }).collect());
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project::Project;

    #[test]
    fn a_lamp_shines_between_it_and_the_eye() {
        let project = Project::read(br#"{"format": 1, "name": "Test", "size": [320, 240], "background": [0, 0, 0], "camera": {"at": [0, 13, 0], "target": [0, 13, 5], "far": 100},
            "materials": [{"name": "a"}], "things": [{"name": "Wet", "shape": "model", "material": "a", "places": [{"at": [0, 0, 0]}, {"at": [0, 0, 0]}, {"at": [0, 0, 0]}]}],
            "mirror": {"corner": [-400, 400], "cell": 800, "ground": [[0, 0, 0]], "near": 90, "lights": [[0, 40, 100, 0]], "kinds": [{"things": "Wet", "count": 1, "wide": 2, "long": 1.5}]}}"#).unwrap();
        let mut world = World::new(project, Default::default()).unwrap();
        reflect(&mut world, Vec3::new(0.0, 13.0, 0.0));
        let middle = &world.things[&3];
        assert!((middle.at.z - 100.0 * 13.0 / 53.0).abs() < 0.01 && middle.at.x.abs() < 0.01);
        world.shine.as_mut().unwrap().wet = 0.0;
        world.shine.as_mut().unwrap().again();
        reflect(&mut world, Vec3::new(0.0, 13.0, 0.0));
        assert!(world.things.values().skip(1).all(|t| !t.visible));
    }
}
