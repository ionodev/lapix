//! People and animals from .b3d files: a skin that follows bones.
use crate::model::Corner;
use glam::{Mat4, Quat, Vec3};
use std::collections::BTreeMap;

struct Bone {
    name: String,
    parent: Option<usize>,
    at: Vec3,
    turned: Quat,
    keys: BTreeMap<i32, (Vec3, Quat)>,
    /// Back from where it is at rest
    back: Mat4,
}

impl Bone {
    /// Its place beside the bone it hangs on
    fn own(&self, frame: f32) -> Mat4 {
        let below = self.keys.range(..=frame.floor() as i32).next_back();
        let above = self.keys.range(frame.floor() as i32 + 1..).next();
        let (at, turned) = match (below, above) {
            (Some((f, a)), Some((g, b))) => {
                let part = ((frame - *f as f32) / (*g - *f) as f32).clamp(0.0, 1.0);
                (a.0.lerp(b.0, part), a.1.slerp(b.1, part))
            }
            (Some((_, a)), None) | (None, Some((_, a))) => *a,
            (None, None) => (self.at, self.turned),
        };
        Mat4::from_rotation_translation(turned, at)
    }
}

pub struct Figure {
    pub corners: Vec<Corner>,
    pub triangles: Vec<u32>,
    bones: Vec<Bone>,
    /// For each corner: (bone, how much it follows it)
    bends: Vec<Vec<(usize, f32)>>,
}

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
    fn int(&self, at: usize) -> Result<i32, String> {
        self.0.get(at..at + 4).map(|b| i32::from_le_bytes(b.try_into().unwrap())).ok_or("the file ends too early".into())
    }
    fn float(&self, at: usize) -> Result<f32, String> { self.int(at).map(|v| f32::from_bits(v as u32)) }
    fn place(&self, at: usize) -> Result<Vec3, String> { Ok(Vec3::new(self.float(at)?, self.float(at + 4)?, self.float(at + 8)?)) }
    /// Stored as w, x, y, z, and turned the other way round
    fn turn(&self, at: usize) -> Result<Quat, String> {
        Ok(Quat::from_xyzw(-self.float(at + 4)?, -self.float(at + 8)?, -self.float(at + 12)?, self.float(at)?).normalize())
    }
}

impl Figure {
    pub fn read(data: &[u8]) -> Result<Figure, String> {
        if data.get(..4) != Some(b"BB3D") {
            return Err("not a .b3d file".into());
        }
        let mut made = Figure { corners: vec![], triangles: vec![], bones: vec![], bends: vec![] };
        made.nodes(&Reader(data), 12, data.len(), None)?;
        // Their fronts are the other way round than in our .ply files, where y and z change places
        made.triangles.chunks_exact_mut(3).for_each(|t| t.swap(1, 2));
        let mut rest: Vec<Mat4> = vec![];
        for n in 0..made.bones.len() {
            let own = Mat4::from_rotation_translation(made.bones[n].turned, made.bones[n].at);
            let whole = made.bones[n].parent.map_or(own, |p| rest[p] * own);
            made.bones[n].back = whole.inverse();
            rest.push(whole);
        }
        Ok(made)
    }

    fn nodes(&mut self, r: &Reader, mut at: usize, end: usize, me: Option<usize>) -> Result<(), String> {
        while at + 8 <= end {
            let kind: [u8; 4] = r.0[at..at + 4].try_into().unwrap();
            let (a, b) = (at + 8, at + 8 + r.int(at + 4)? as usize);
            if b > r.0.len() || b < a {
                return Err("the file ends too early".into());
            }
            match &kind {
                b"NODE" => {
                    let stop = a + r.0[a..b].iter().position(|c| *c == 0).ok_or("a name without its end")? + 1;
                    let name = String::from_utf8_lossy(&r.0[a..stop - 1]).into_owned();
                    self.bones.push(Bone { name, parent: me, at: r.place(stop)?, turned: r.turn(stop + 24)?, keys: BTreeMap::new(), back: Mat4::IDENTITY });
                    let new = self.bones.len() - 1;
                    self.nodes(r, stop + 40, b, Some(new))?;
                }
                b"MESH" => self.nodes(r, a + 4, b, me)?,
                b"VRTS" => {
                    for k in (a + 12..b).step_by(48) {
                        let n = r.place(k + 12)?;
                        let c = r.place(k + 24)?.to_array().map(|v| (v * 255.0).round().clamp(0.0, 255.0) as u8);
                        self.corners.push(Corner { place: r.place(k)?.into(), normal: n.into(), colour: [c[0], c[1], c[2], 255], uv: [r.float(k + 40)?, r.float(k + 44)?] });
                    }
                    self.bends = vec![vec![]; self.corners.len()];
                }
                b"TRIS" => {
                    for k in (a + 4..b).step_by(4) {
                        self.triangles.push(r.int(k)? as u32);
                    }
                }
                b"BONE" => {
                    for k in (a..b).step_by(8) {
                        let (corner, much) = (r.int(k)? as usize, r.float(k + 4)?);
                        self.bends.get_mut(corner).ok_or("a bone without its corners")?.push((me.ok_or("a bone without a name")?, much));
                    }
                }
                b"KEYS" => {
                    for k in (a + 4..b).step_by(32) {
                        let key = (r.place(k + 4)?, r.turn(k + 16)?);
                        self.bones[me.ok_or("keys without a bone")?].keys.insert(r.int(k)? - 1, key);
                    }
                }
                _ => {}
            }
            at = b;
        }
        if self.triangles.iter().any(|&t| t as usize >= self.corners.len()) && !self.corners.is_empty() {
            return Err("a triangle without its corners".into());
        }
        Ok(())
    }

    /// Its bones without its skin
    pub fn only_bones(self) -> Figure { Figure { corners: vec![], triangles: vec![], bends: vec![], bones: self.bones } }
    pub fn names(&self) -> Vec<&str> { self.bones.iter().map(|b| b.name.as_str()).collect() }
    /// Whatever its letters look like: "Hand.R" is also "hand.r"
    pub fn find(&self, name: &str) -> Option<usize> { self.bones.iter().position(|b| b.name == name).or_else(|| self.bones.iter().position(|b| b.name.eq_ignore_ascii_case(name))) }

    /// Where a bone is at a frame, and how far it has turned away from its rest
    pub fn bone_at(&self, bone: usize, frame: f32) -> (Vec3, Quat) {
        let whole = std::iter::successors(Some(bone), |n| self.bones[*n].parent).fold(Mat4::IDENTITY, |inner, n| self.bones[n].own(frame) * inner);
        let (_, turn, at) = whole.to_scale_rotation_translation();
        (at, (turn * self.bones[bone].back.to_scale_rotation_translation().1).normalize())
    }

    /// Where the skin is at a frame, which may be between two of them
    pub fn pose(&self, frame: f32, out: &mut Vec<Corner>) {
        let mut now: Vec<Mat4> = Vec::with_capacity(self.bones.len());
        for bone in &self.bones {
            let own = bone.own(frame);
            now.push(bone.parent.map_or(own, |p| now[p] * own));
        }
        let moved: Vec<Mat4> = now.iter().zip(&self.bones).map(|(m, b)| *m * b.back).collect();
        out.clear();
        out.extend(self.corners.iter().zip(&self.bends).map(|(corner, bends)| {
            if bends.is_empty() {
                return *corner;
            }
            let (place, normal) = (Vec3::from(corner.place), Vec3::from(corner.normal));
            let (mut p, mut n) = (Vec3::ZERO, Vec3::ZERO);
            for &(bone, much) in bends {
                p += moved[bone].transform_point3(place) * much;
                n += moved[bone].transform_vector3(normal) * much;
            }
            Corner { place: p.into(), normal: n.into(), ..*corner }
        }));
    }
}
