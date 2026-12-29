//! Fire, smoke, sparks, rain, snow: many small pictures that fly by themselves.
use crate::project::{Particles, Source};
use crate::world::TICK;
use glam::{Mat4, Vec3};
use std::f32::consts::TAU;

pub struct Particle {
    pub at: Vec3,
    speed: Vec3,
    pub age: f32,
    pub life: f32,
    size: f32,
    pub colour: [f32; 3],
    /// In radians
    pub angle: f32,
}

impl Particle {
    pub fn before(&self, seconds: f32) -> Vec3 { self.at - self.speed * seconds }
    /// How much is left of it while it fades out, 0 to 1
    pub fn left(&self, how: &Particles) -> f32 { if how.fade > 0.0 { ((self.life - self.age) / how.fade).clamp(0.0, 1.0) } else { 1.0 } }
    pub fn width(&self, how: &Particles) -> f32 { self.size * (1.0 + (how.grow - 1.0) * (self.age / self.life).min(1.0)) }
}

pub struct Cloud {
    pub all: Vec<Particle>,
    /// New ones per second
    pub amount: f32,
    owed: f32,
    dice: u32,
}

/// More than this at a time only makes a game slow
const MOST: usize = 10_000;

impl Cloud {
    pub fn new(how: &Particles, seed: i64) -> Cloud { Cloud { all: vec![], amount: how.amount, owed: 0.0, dice: seed as u32 * 7919 + 1 } }

    /// The same numbers in every game, so that a test sees the same picture
    fn chance(&mut self) -> f32 {
        self.dice ^= self.dice << 13;
        self.dice ^= self.dice >> 17;
        self.dice ^= self.dice << 5;
        (self.dice >> 8) as f32 / (1 << 24) as f32
    }
    fn between(&mut self, [a, b]: [f32; 2]) -> f32 { a + (b - a) * self.chance() }

    /// Somewhere in or on what they come from
    fn place(&mut self, source: &Source) -> Vec3 {
        match source {
            Source::Point => Vec3::ZERO,
            Source::Box([w, h, d]) => Vec3::new(self.between([-w / 2.0, w / 2.0]), self.between([-h / 2.0, h / 2.0]), self.between([-d / 2.0, d / 2.0])),
            Source::Ring([radius, wide]) => {
                let (turn, r) = (self.chance() * TAU, self.between([radius - wide / 2.0, radius + wide / 2.0]));
                Vec3::new(turn.cos() * r, 0.0, turn.sin() * r)
            }
            Source::Ball(radius) => self.way(Vec3::Y, 180.0) * *radius * self.chance().cbrt(),
            Source::Cylinder([radius, high]) => {
                let (turn, r) = (self.chance() * TAU, radius * self.chance().sqrt());
                Vec3::new(turn.cos() * r, self.between([0.0, *high]), turn.sin() * r)
            }
            Source::Points(all) => all.get((self.chance() * all.len() as f32) as usize).map_or(Vec3::ZERO, |p| (*p).into()),
        }
    }

    /// A direction that is at most so many degrees away from this one, all of them as likely
    fn way(&mut self, middle: Vec3, spread: f32) -> Vec3 {
        let along = self.between([1.0, spread.clamp(0.0, 180.0).to_radians().cos()]);
        let (turn, out) = (self.chance() * TAU, (1.0 - along * along).max(0.0).sqrt());
        let (a, b) = middle.any_orthonormal_pair();
        middle * along + (a * turn.cos() + b * turn.sin()) * out
    }

    pub fn burst(&mut self, how: &Particles, place: Mat4, count: usize) {
        let middle = place.transform_vector3(Vec3::from(how.direction)).try_normalize().unwrap_or(Vec3::Y);
        for _ in 0..count.min(MOST - self.all.len().min(MOST)) {
            let at = place.transform_point3(self.place(&how.source));
            let (speed, mix) = (self.way(middle, how.spread) * how.speed, self.chance());
            let colour = [0, 1, 2].map(|n| how.colours[0][n] + (how.colours[1][n] - how.colours[0][n]) * mix);
            let one = Particle { at, speed, age: 0.0, life: self.between(how.seconds).max(TICK), size: self.between(how.size), colour, angle: if how.turn != 0.0 { self.chance() * TAU } else { 0.0 } };
            self.all.push(one);
        }
    }

    pub fn tick(&mut self, how: &Particles, place: Mat4, shown: bool) {
        let to = how.pull.map(|[x, y, z, much]| (place.transform_point3(Vec3::new(x, y, z)), much));
        for one in &mut self.all {
            one.age += TICK;
            one.speed.y -= how.gravity * TICK;
            if let Some((to, much)) = to { one.speed += (to - one.at).try_normalize().unwrap_or(Vec3::ZERO) * much * TICK }
            one.at += one.speed * TICK;
            one.angle += how.turn.to_radians() * TICK;
        }
        self.all.retain(|one| one.age < one.life);
        if shown {
            self.owed += self.amount * TICK;
            let count = self.owed.floor().max(0.0);
            self.owed -= count;
            self.burst(how, place, count as usize);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn how(more: &str) -> Particles { serde_json::from_str(&format!(r#"{{"amount": 60, "seconds": [1, 1], "speed": 10, "direction": [0, 2, 0], "spread": 0, "size": [2, 4], "colours": [[0, 0, 0], [255, 0, 0]]{more}}}"#)).unwrap() }

    #[test]
    fn they_fly_and_end() {
        let how = how("");
        let mut cloud = Cloud::new(&how, 3);
        for _ in 0..30 { cloud.tick(&how, Mat4::IDENTITY, true) }
        assert!((29..=30).contains(&cloud.all.len()), "{}", cloud.all.len());
        assert!((cloud.all[0].at - Vec3::new(0.0, 10.0 * 29.0 / 60.0, 0.0)).length() < 0.2);
        for _ in 0..300 { cloud.tick(&how, Mat4::IDENTITY, true) }
        assert!((55..=61).contains(&cloud.all.len()));
        for _ in 0..61 { cloud.tick(&how, Mat4::IDENTITY, false) }
        assert!(cloud.all.is_empty());
    }

    #[test]
    fn they_start_inside() {
        for (source, far) in [(r#", "source": {"ball": 5}"#, 5.0), (r#", "source": {"box": [2, 2, 2]}"#, 1.8), (r#", "source": {"ring": [4, 2]}"#, 5.0), (r#", "source": {"cylinder": [3, 4]}"#, 5.0), (r#", "source": {"points": [[1, 0, 0]]}"#, 1.0)] {
            let how = how(source);
            let mut cloud = Cloud::new(&how, 3);
            cloud.burst(&how, Mat4::IDENTITY, 200);
            assert_eq!(cloud.all.len(), 200);
            assert!(cloud.all.iter().all(|p| p.at.length() <= far + 0.01), "{source}");
        }
    }

    #[test]
    fn the_spread_is_kept() {
        let how = how(r#", "gravity": 0"#);
        let mut cloud = Cloud::new(&how, 9);
        for _ in 0..200 { let way = cloud.way(Vec3::X, 20.0); assert!((way.length() - 1.0).abs() < 0.001 && way.x >= 20f32.to_radians().cos() - 0.001) }
    }
}
