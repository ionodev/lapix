//! Everything in the game and what it does. The rules in Python ask and change it through access().
use crate::particles::Cloud;
use crate::project::{Files, Level, Light, Place, Project};
use crate::voices::{length, Voice, Voices};
use glam::{EulerRot, Mat4, Quat, Vec3};
use std::cell::Cell;
use std::collections::{BTreeMap, HashMap, HashSet, VecDeque};

#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    Nothing,
    Int(i64),
    Float(f64),
    Text(String),
}

impl Value {
    pub fn number(&self) -> f64 {
        match self {
            Value::Int(v) => *v as f64,
            Value::Float(v) => *v,
            _ => 0.0,
        }
    }
    pub fn text(&self) -> &str {
        match self {
            Value::Text(t) => t,
            _ => "",
        }
    }
}

/// How long one tick is, in seconds
pub const TICK: f32 = 1.0 / 60.0;
/// The camera is a thing too
pub const CAMERA: i64 = 1;
/// The rules see at most this many letters of a name
const LONGEST_NAME: usize = 23;

pub struct Thing {
    /// Which of the project's things it is one of, or None for the camera
    pub kind: Option<usize>,
    /// In which level it is. None: in all of them
    pub level: Option<usize>,
    pub at: Vec3,
    /// Around x, y and z, in degrees
    pub turned: Vec3,
    pub scale: Vec3,
    pub visible: bool,
    pub material: Option<usize>,
    pub values: BTreeMap<i64, Value>,
    path: VecDeque<Vec3>,
    /// Units per second while it glides
    speed: f32,
    /// The frames of a figure that are played: first, last, how many in a second
    pub frames: (f32, f32, f32),
    /// It stops at the last one
    pub once: bool,
    /// How much of it can be seen through: 0 nothing, 1 all
    pub hidden: f32,
    pub frame: f32,
    pub light: Option<Light>,
    pub cloud: Option<Cloud>,
    pub words: Option<String>,
    /// Its place and angles one tick ago
    was: Option<(Vec3, Vec3)>,
    /// Where it is in the next picture, whatever its place says: what is attached, see attach.rs
    pub fixed: Option<Mat4>,
    /// Its matrix, and for which place, angles and size. Most things never move, and there are thousands of them
    kept: Cell<Option<(Vec3, Vec3, Vec3, Mat4)>>,
}

/// What moves further than this in one tick was put somewhere else, instead of moving there
const JUMP: f32 = 3.5;

fn matrix_of(at: Vec3, turned: Vec3, scale: Vec3) -> Mat4 {
    let t = turned * (std::f32::consts::PI / 180.0);
    Mat4::from_scale_rotation_translation(scale, Quat::from_euler(EulerRot::ZYX, t.z, t.y, t.x), at)
}

impl Thing {
    /// Somewhere else at once, for what the engine itself places before a picture
    pub fn put(&mut self, at: Vec3, turned: Vec3, scale: Vec3) { (self.at, self.turned, self.scale, self.was) = (at, turned, scale, None) }

    /// Its place and angles between the last tick and this one. part: 1 is now
    pub fn between(&self, part: f32) -> (Vec3, Vec3) {
        match self.was {
            Some((at, turned)) if part < 1.0 && at.distance_squared(self.at) < JUMP * JUMP => {
                let off = (self.turned - turned + 180.0).rem_euclid(Vec3::splat(360.0)) - 180.0;
                (at.lerp(self.at, part), if off.abs().max_element() < 45.0 { turned + off * part } else { self.turned })
            }
            _ => (self.at, self.turned),
        }
    }
    pub fn matrix_between(&self, part: f32) -> Mat4 {
        if let Some(fixed) = self.fixed { return fixed }
        match self.was {
            Some((at, turned)) if at != self.at || turned != self.turned => {
                let (at, turned) = self.between(part);
                matrix_of(at, turned, self.scale)
            }
            _ => self.matrix(),
        }
    }
    pub fn matrix(&self) -> Mat4 {
        if let Some((at, turned, scale, matrix)) = self.kept.get() {
            if at == self.at && turned == self.turned && scale == self.scale { return matrix }
        }
        let matrix = matrix_of(self.at, self.turned, self.scale);
        self.kept.set(Some((self.at, self.turned, self.scale, matrix)));
        matrix
    }
}

#[derive(Default)]
pub struct Input {
    /// The numbers of the keys that are down, as in Windows, and 1, 2 and 4 for the buttons of the mouse
    pub down: HashSet<i64>,
    /// Keys that went down since the last tick: they count for a whole one, however short they were pressed
    pub tapped: HashSet<i64>,
    /// In dots of the picture
    pub pointer: [f32; 2],
    /// How far the mouse went since somebody asked
    pub moved: [f64; 2],
    pub typed: String,
    pub pads: crate::pads::Pads,
}

pub enum Drawn {
    /// A picture from a file for this material
    Picture(usize, String),
    /// This material has other values for its shader
    Values(usize),
}

/// A level while the player is somewhere else
pub(crate) struct Resting {
    pub(crate) how: Level,
    shine: Option<crate::mirror::Shine>,
    #[cfg(feature = "bodies")]
    bodies: Option<Box<crate::bodies::Bodies>>,
    /// Where the camera was, where it looked, and how much fog there was. None if nobody was there yet
    left: Option<(Vec3, Vec3, Value)>,
    pub(crate) view: f32,
    pub(crate) far: f32,
}

pub struct World {
    pub project: Project,
    pub files: Files,
    pub things: BTreeMap<i64, Thing>,
    next: i64,
    /// Different levels can have things of the same name
    pub(crate) by_name: HashMap<String, Vec<usize>>,
    /// The things that the project itself put there, by their kinds
    pub(crate) placed: Vec<Vec<i64>>,
    /// The pictures that the rules chose for materials
    pub(crate) chosen: HashMap<usize, String>,
    /// Where the player is now
    pub level: usize,
    /// The things of all other levels
    pub(crate) asleep: BTreeMap<i64, Thing>,
    /// What the other levels are like. None for the one where the player is
    pub(crate) resting: Vec<Option<Resting>>,
    pub(crate) materials: HashMap<String, usize>,
    pub target: Vec3,
    target_was: Vec3,
    /// Which moment between the last tick and this one is drawn. 1 is now
    pub part: f32,
    pub view: f32,
    pub far: f32,
    pub input: Input,
    pub time: f64,
    /// What the window should be like
    pub caught: bool,
    /// In a browser: whether it really has the mouse. It only gives it after a click, and takes it away at Escape
    pub locked: Option<bool>,
    pub listens: bool,
    pub fullscreen: bool,
    pub pointer_shown: bool,
    /// The rules decide what happens when somebody closes the window, and whether somebody did
    pub asks_close: bool,
    pub close_asked: bool,
    /// Files that were dropped on the window
    pub dropped: Vec<String>,
    /// How many pictures a second at most, 0 for as many as the screen shows, and whether they wait for the screen
    pub frame_rate: f32,
    pub vsync: bool,
    /// The rules want the debugger to stop the game
    pub wants_pause: bool,
    /// Nothing moves by itself, see lapix.pause_game()
    pub held: bool,
    pub over: bool,
    pub drawn: Vec<Drawn>,
    pub voices: Voices,
    /// How long the sounds are, once they were played
    lengths: HashMap<String, f32>,
    /// Lines for finding faults: from, to, colour
    pub lines: Vec<([f32; 3], [f32; 3], u32)>,
    pub screenshot: Option<String>,
    pub shine: Option<crate::mirror::Shine>,
    /// How much further than usual things with a distance of their own are drawn
    pub reach: f32,
    /// How much of an old television the picture looks like, from 0 to 1
    pub crt: f32,
    /// The picture disappears behind a colour: red, green, blue and how much of it, from 0 to 1
    pub fade: [f32; 4],
    /// Where the player's eyes are, if the camera is somewhere else
    pub stands: Option<Vec3>,
    pub links: crate::attach::Links,
    pub rays: crate::rays::Rays,
    #[cfg(feature = "bodies")]
    pub bodies: Option<Box<crate::bodies::Bodies>>,
}

fn short(name: &str) -> String { name.chars().take(LONGEST_NAME).collect() }

/// The kinds of things and the materials by their names
pub(crate) fn index(project: &Project) -> Result<(HashMap<String, Vec<usize>>, HashMap<String, usize>), String> {
    let (mut by_name, mut materials) = (HashMap::new(), HashMap::new());
    for (n, material) in project.materials.iter().enumerate() {
        if materials.insert(material.name.clone(), n).is_some() {
            return Err(format!("there are two materials called {}", material.name));
        }
    }
    for (n, thing) in project.things.iter().enumerate() {
        let same: &mut Vec<usize> = by_name.entry(short(&thing.name)).or_default();
        let twice = same.iter().any(|k| { let other = &project.things[*k]; other.everywhere || thing.everywhere || other.level == thing.level });
        same.push(n);
        if thing.level > project.levels.len() { return Err(format!("{} is in a level that isn't there", thing.name)) }
        if thing.name == "Camera" || twice {
            return Err(format!("there are two things called {}", thing.name));
        }
        if let Some(name) = thing.material.as_ref().filter(|m| !materials.contains_key(*m)) {
            return Err(format!("{} has the unknown material {name}", thing.name));
        }
        for (shape, there) in [("light", thing.light.is_some()), ("particles", thing.particles.is_some()), ("water", thing.water.is_some()), ("text", thing.text.is_some())] {
            if (thing.shape == shape) != there { return Err(format!("{}: it needs its {shape}", thing.name)) }
        }
    }
    Ok((by_name, materials))
}

impl World {
    /// What is under this place of the window, both in dots of the game's picture: the glass of an old television bulges. As show_dot() in ps1.wgsl
    pub fn on_glass(&self, at: [f32; 2]) -> [f32; 2] {
        if self.crt == 0.0 { return at }
        let size = self.project.size.map(|v| v as f32);
        let (x, y) = (at[0] / size[0] * 2.0 - 1.0, at[1] / size[1] * 2.0 - 1.0);
        let bent = [x * (1.0 + self.crt * 0.028 * y * y), y * (1.0 + self.crt * 0.04 * x * x)];
        [(bent[0] * 0.5 + 0.5) * size[0], (bent[1] * 0.5 + 0.5) * size[1]]
    }

    pub fn new(project: Project, files: Files) -> Result<World, String> {
        let ((by_name, materials), camera) = (index(&project)?, project.camera.clone());
        let resting = std::iter::once(None).chain(project.levels.iter().map(|l| Some(Resting { how: l.clone(), shine: None, #[cfg(feature = "bodies")] bodies: None, left: None, view: l.camera.view, far: l.camera.far }))).collect();
        let mut world = World {
            things: BTreeMap::new(), next: CAMERA, by_name, placed: vec![], chosen: HashMap::new(), level: 0, asleep: BTreeMap::new(), resting, materials, target: camera.target.into(), target_was: camera.target.into(), part: 1.0, view: camera.view, far: camera.far, input: Input::default(), time: 0.0,
            caught: false, locked: None, listens: false, fullscreen: false, pointer_shown: true, asks_close: false, close_asked: false, dropped: vec![], frame_rate: 0.0, vsync: true, wants_pause: false, held: false, over: false, drawn: vec![], voices: Voices::default(), lengths: HashMap::new(), lines: vec![], screenshot: None, shine: None, reach: 1.0, crt: 0.0, fade: [0.0; 4], stands: None, links: Default::default(), rays: Default::default(), #[cfg(feature = "bodies")] bodies: None, project, files,
        };
        world.add(None, Place { at: camera.at, turned: [0.0; 3], scale: [1.0; 3] });
        for n in 0..world.project.things.len() {
            let placed = world.project.things[n].places.clone().into_iter().map(|place| world.add(Some(n), place)).collect();
            world.placed.push(placed);
        }
        world.sort_levels();
        world.begin()?;
        #[cfg(not(feature = "bodies"))]
        if world.project.physics.is_some() || world.project.levels.iter().any(|l| l.physics.is_some()) { return Err("this Lapix was made without bodies that fall: build the game again".into()) }
        Ok(world)
    }

    /// What a level needs when somebody comes there for the first time
    fn begin(&mut self) -> Result<(), String> {
        self.shine = self.project.mirror.as_ref().map(|how| crate::mirror::Shine::new(how, |name| self.named(name).map(|(id, _)| *id).collect()));
        #[cfg(feature = "bodies")]
        { self.bodies = crate::bodies::new(self)?; }
        Ok(())
    }

    fn named<'a>(&'a self, name: &str) -> impl Iterator<Item = (&'a i64, &'a Thing)> {
        let kinds = self.by_name.get(&short(name));
        self.things.iter().filter(move |(_, t)| t.kind.is_some_and(|k| kinds.is_some_and(|all| all.contains(&k))))
    }

    /// Whether a thing hangs on the camera, or on something that does
    fn carried(&self, mut id: i64) -> bool {
        for _ in 0..20 {
            match self.links.of(id) { Some(CAMERA) => return true, Some(to) => id = to, None => return false }
        }
        false
    }

    /// Things of other levels sleep, those of this one wake up
    pub(crate) fn sort_levels(&mut self) {
        let now = self.level;
        let go: Vec<i64> = self.things.iter().filter(|(_, t)| t.level.is_some_and(|l| l != now)).map(|(id, _)| *id).collect();
        for id in go { let thing = self.things.remove(&id).unwrap(); self.asleep.insert(id, thing); }
        let come: Vec<i64> = self.asleep.iter().filter(|(_, t)| t.level == Some(now)).map(|(id, _)| *id).collect();
        for id in come { let mut thing = self.asleep.remove(&id).unwrap(); thing.was = None; self.things.insert(id, thing); }
        self.rays.forget();
    }

    pub fn is_asleep(&self, id: i64) -> bool { self.asleep.contains_key(&id) }
    pub fn level_name(&self) -> &str { if self.level == 0 { &self.project.level } else { &self.project.levels[self.level - 1].name } }

    /// To another level. Everything there is as it was left
    pub fn go_to(&mut self, name: &str) -> Result<(), String> {
        let to = if name == self.project.level { 0 } else { 1 + self.project.levels.iter().position(|l| l.name == name).ok_or_else(|| format!("there is no level {name}"))? };
        if to == self.level { return Ok(()) }
        let new = self.resting[to].take().ok_or("a level is gone")?;
        let haze = self.camera().values.get(&22).cloned().unwrap_or(Value::Int(1));
        let project = &mut self.project;
        let old = Resting {
            how: Level {
                name: String::new(), background: project.background, ambient: project.ambient, fog: project.fog, camera: project.camera.clone(), sky: None, mirror: project.mirror.take(), physics: project.physics.take(),
            },
            shine: self.shine.take(), #[cfg(feature = "bodies")] bodies: self.bodies.take(), left: Some((self.things[&CAMERA].at, self.target, haze)), view: self.view, far: self.far,
        };
        (project.background, project.ambient, project.fog, project.camera, project.mirror, project.physics) = (new.how.background, new.how.ambient, new.how.fog, new.how.camera, new.how.mirror, new.how.physics);
        self.resting[self.level] = Some(old);
        // What the player carries comes along
        let along: Vec<i64> = self.things.iter().filter(|(id, t)| t.level.is_some() && self.carried(**id)).map(|(id, _)| *id).collect();
        for id in along { self.things.get_mut(&id).unwrap().level = Some(to) }
        self.level = to;
        self.sort_levels();
        (self.view, self.far, self.shine) = (new.view, new.far, new.shine);
        #[cfg(feature = "bodies")]
        { self.bodies = new.bodies; }
        let first = new.left.is_none();
        let (at, target, haze) = new.left.unwrap_or((self.project.camera.at.into(), self.project.camera.target.into(), Value::Int(1)));
        (self.target, self.target_was) = (target, target);
        let camera = self.things.get_mut(&CAMERA).unwrap();
        (camera.at, camera.was) = (at, None);
        camera.values.insert(22, haze);
        self.lines.clear();
        if first { self.begin()? }
        Ok(())
    }

    /// This level from its beginning: what was moved, made or destroyed in it is as it was
    pub fn restart(&mut self) -> Result<(), String> {
        let gone: Vec<i64> = self.things.iter().filter(|(_, t)| t.level == Some(self.level)).map(|(id, _)| *id).collect();
        for id in gone { self.things.remove(&id); self.links.gone(id); }
        for n in 0..self.project.things.len() {
            let known = &self.project.things[n];
            if known.everywhere || known.level != self.level { continue }
            self.placed[n] = known.places.clone().into_iter().map(|place| self.add(Some(n), place)).collect();
        }
        let start = self.project.camera.clone();
        (self.target, self.target_was) = (start.target.into(), start.target.into());
        let camera = self.things.get_mut(&CAMERA).unwrap();
        (camera.at, camera.was) = (start.at.into(), None);
        camera.values.insert(22, Value::Int(1));
        self.lines.clear();
        self.rays.forget();
        self.begin()
    }

    /// A material by its name. Those of other levels can have the same one: then the level's name stands before it
    fn material(&self, name: &str) -> Option<usize> { self.materials.get(&format!("{}/{name}", self.level_name())).or_else(|| self.materials.get(name)).copied() }

    /// The number that the next thing gets
    pub fn next_number(&self) -> i64 { self.next }

    pub(crate) fn add(&mut self, kind: Option<usize>, place: Place) -> i64 {
        let known = kind.map(|n| &self.project.things[n]);
        let material = known.and_then(|t| t.material.as_ref()).map(|m| self.materials[m]);
        let mut values = BTreeMap::new();
        if kind.is_none() {
            values.insert(22, Value::Int(1));                   // W: how much fog there is
        }
        let thing = Thing {
            kind, level: known.filter(|t| !t.everywhere).map(|t| t.level), at: place.at.into(), turned: place.turned.into(), scale: place.scale.into(), visible: known.is_some_and(|t| !t.hidden), material, values,
            path: VecDeque::new(), speed: 0.0, frames: (0.0, f32::MAX, 25.0), once: false, hidden: 0.0, frame: 0.0,
            light: known.and_then(|t| t.light.clone()), cloud: known.and_then(|t| t.particles.as_ref()).map(|p| Cloud::new(p, self.next)), words: known.and_then(|t| t.text.as_ref()).map(|t| t.words.clone()), was: None, fixed: None, kept: Cell::new(None),
        };
        let id = self.next;
        self.next += 1;
        self.things.insert(id, thing);
        id
    }

    pub fn camera(&self) -> &Thing { &self.things[&CAMERA] }
    pub fn haze(&self) -> f32 { self.camera().values.get(&22).map_or(1.0, |v| v.number() as f32) }
    pub fn name_of(&self, thing: &Thing) -> &str { thing.kind.map_or("Camera", |n| &self.project.things[n].name) }

    /// Before the rules of a tick: remembers where everything was
    pub fn remember(&mut self) {
        for thing in self.things.values_mut() { thing.was = Some((thing.at, thing.turned)) }
        self.target_was = self.target;
    }

    /// Where the camera is at the moment that is drawn, and the way it looks
    pub fn seen_from(&self) -> (Vec3, Vec3) {
        let (now, before) = (self.camera().at, self.camera().between(self.part).0);
        let way = (self.target - now).try_normalize().unwrap_or(Vec3::Z);
        let was = self.camera().was.map_or(way, |(at, _)| (self.target_was - at).try_normalize().unwrap_or(way));
        // A quick turn is one too, but not from one side to the other
        (before, if was.dot(way) > 0.5 { was.lerp(way, self.part).try_normalize().unwrap_or(way) } else { way })
    }

    /// The lamp that throws the shadow of what stands here: the nearest one overhead
    /// own: where the lamps are that shine now
    pub fn lamp_near(&self, at: Vec3, own: &[Vec3]) -> Vec3 {
        let far = |lamp: Vec3| if lamp.y > at.y + 9.0 && lamp.y < at.y + 90.0 { (lamp.x - at.x).hypot(lamp.z - at.z) } else { f32::MAX };
        let mirrored = self.shine.iter().flat_map(|s| s.around(at));
        own.iter().copied().chain(mirrored).map(|lamp| (far(lamp), lamp)).filter(|l| l.0 < 170.0).min_by(|a, b| a.0.total_cmp(&b.0)).map_or(at + Vec3::new(-14.0, 60.0, -9.0), |l| l.1)
    }

    /// Where somebody hears, and what is to the right
    pub fn ear(&self) -> (Vec3, Vec3) {
        let at = self.camera().at;
        (at, Vec3::Y.cross(self.target - at).try_normalize().unwrap_or(Vec3::X))
    }

    fn play(&mut self, name: &str, voice: Voice) -> bool {
        if !self.lengths.contains_key(name) {
            let Some(sound) = self.project.sounds.iter().find(|s| s.name == name) else { return false };
            let Some(long) = self.files.get(&sound.file).and_then(|data| length(data)) else { return false };
            self.lengths.insert(name.into(), long);
        }
        self.voices.play(Voice { name: name.into(), length: self.lengths[name], ..voice });
        true
    }

    /// Moves what moves by itself. After the rules
    pub fn tick(&mut self) {
        self.time += TICK as f64;
        self.input.tapped.clear();
        self.input.pads.tick();
        if self.held { self.time -= TICK as f64; return }
        for thing in self.things.values_mut() {
            let mut left = thing.speed * TICK;
            while left > 0.0 {
                let Some(&goal) = thing.path.front() else { thing.speed = 0.0; break };
                let far = thing.at.distance(goal);
                if far > left {
                    thing.at += (goal - thing.at) * (left / far);
                    break;
                }
                thing.at = goal;
                left -= far;
                thing.path.pop_front();
            }
            let (first, last, speed) = thing.frames;
            if last > first && last < f32::MAX {
                thing.frame += speed * TICK;
                if thing.once && thing.frame >= last { thing.frame = last; continue }
                while thing.frame > last { thing.frame -= last - first }
                while thing.frame < first { thing.frame += last - first }
            }
            if thing.cloud.is_none() { continue }
            let (place, shown) = (thing.matrix(), thing.visible);
            if let (Some(cloud), Some(how)) = (&mut thing.cloud, thing.kind.and_then(|n| self.project.things[n].particles.as_ref())) {
                cloud.tick(how, place, shown);
            }
        }
        let asking: Vec<i64> = self.things.iter().filter(|(_, t)| t.cloud.as_ref().is_some_and(|c| c.notices)).map(|(id, _)| *id).collect();
        for id in asking {
            let Some(mut cloud) = self.things.get_mut(&id).and_then(|t| t.cloud.take()) else { continue };
            cloud.meet(|from, way| crate::rays::cast(self, from, way, way.length(), &[id]).map(|hit| (hit.id, hit.place, hit.facing)));
            if let Some(thing) = self.things.get_mut(&id) { thing.cloud = Some(cloud) }
        }
        #[cfg(feature = "bodies")]
        crate::bodies::step(self);
        crate::attach::follow(self);
        self.voices.tick(|id| self.things.get(&id).map(|t| t.at));
    }

    /// Which thing, 0 for its place, 1 for how it is turned or 2 for its size, x, y and z, as often as needed. Tells how many it could move
    pub fn move_all(&mut self, orders: &[f64]) -> usize {
        let mut done = 0;
        for order in orders.chunks_exact(5) {
            let id = order[0] as i64;
            let Some(thing) = self.things.get_mut(&id).or_else(|| self.asleep.get_mut(&id)) else { continue };
            let new = Vec3::new(order[2] as f32, order[3] as f32, order[4] as f32);
            match order[1] as u8 { 0 => thing.at = new, 1 => thing.turned = new, _ => thing.scale = new }
            done += 1;
        }
        done
    }

    /// Everything that Python asks, see engine/python/rules.py. Nothing if that isn't possible
    pub fn access(&mut self, args: &[Value]) -> Value {
        let number = |n: usize| args.get(n).map_or(0.0, Value::number);
        let whole = |n: usize| number(n) as i64;
        let text = |n: usize| args.get(n).map_or("", Value::text);
        let yes = Value::Int(1);
        match text(1) {
            "do" => return self.act(text(2), text(3), &args[4.min(args.len())..]),
            "names" => return Value::Text(std::iter::once("Camera\n".to_string()).chain(self.project.things.iter().enumerate().filter(|(n, t)| self.by_name[&short(&t.name)][0] == *n).map(|(_, t)| short(&t.name) + "\n")).collect()),
            "level" => return Value::Text(self.level_name().into()),
            "restart" => return match self.restart() { Ok(()) => yes, Err(problem) => Value::Text(problem) },
            "go to" => return match self.go_to(text(2)) { Ok(()) => yes, Err(problem) => Value::Text(problem) },
            "find" => {
                if text(2) == "Camera" { return Value::Text(format!("{CAMERA} ")) }
                return Value::Text(self.named(text(2)).map(|(id, _)| format!("{id} ")).collect());
            }
            "key" => return Value::Int((self.input.down.contains(&whole(2)) || self.input.tapped.contains(&whole(2))) as i64),
            // All of them at once, and the gamepads together: a tick asks only once, see python/fast.py
            "senses" => {
                let keys: std::collections::BTreeSet<i64> = self.input.down.iter().chain(self.input.tapped.iter()).copied().collect();
                return Value::Text(keys.iter().map(|k| format!("{k} ")).collect::<String>() + "/" + &self.input.pads.tell(0));
            }
            "moves" => {
                let numbers: Vec<f64> = args[2..].iter().map(Value::number).collect();
                return Value::Int(self.move_all(&numbers) as i64);
            }
            // A gamepad, or all of them together with 0. See python/pads.py
            "pad" => return Value::Text(self.input.pads.tell(whole(2) as usize)),
            "pads" => return Value::Text(self.input.pads.names()),
            "front" => return yes,
            #[cfg(target_arch = "wasm32")]
            "may sound" => return Value::Int(crate::web::may_sound() as i64),
            #[cfg(not(target_arch = "wasm32"))]
            "may sound" => return yes,
            "mouse_x" => return Value::Int(self.input.pointer[0] as i64),
            "mouse_y" => return Value::Int(self.input.pointer[1] as i64),
            "game" => return Value::Text(self.project.name.clone()),
            "time" => return Value::Int((self.time * 1000.0) as i64),
            "width" => return Value::Int(self.project.size[0] as i64),
            "height" => return Value::Int(self.project.size[1] as i64),
            "fullscreen" => self.fullscreen = whole(2) != 0,
            "look" => {
                let wanted = whole(2) != 0;
                let [x, y] = std::mem::take(&mut self.input.moved);
                let before = std::mem::replace(&mut self.caught, wanted);
                let (x, y) = if wanted && before && self.locked != Some(false) { (x, y) } else { (0.0, 0.0) };
                return Value::Text(match self.locked {
                    Some(locked) => format!("{x:.3} {y:.3} {}", locked as u8),
                    None => format!("{x:.3} {y:.3}"),
                });
            }
            "typed" => {
                let wanted = whole(2) != 0;
                if wanted != std::mem::replace(&mut self.listens, wanted) {
                    self.input.typed.clear();
                }
                return Value::Text(std::mem::take(&mut self.input.typed));
            }
            "quit" => self.over = true,
            "hold" => self.held = whole(2) != 0,
            "letter" => return text(4).chars().next().and_then(|one| crate::letters::letter(&self.files, text(2), number(3) as f32, one)).map_or(Value::Nothing, Value::Text),
            "asks close" => self.asks_close = whole(2) != 0,
            "close asked" => return Value::Int(std::mem::take(&mut self.close_asked) as i64),
            "dropped" => return Value::Text(std::mem::take(&mut self.dropped).join("\n")),
            "frame rate" => self.frame_rate = number(2).max(0.0) as f32,
            "vsync" => self.vsync = whole(2) != 0,
            "debugger pause" => self.wants_pause = true,
            #[cfg(not(target_arch = "wasm32"))]
            "clipboard" => return clipboard(None).map_or(Value::Nothing, Value::Text),
            #[cfg(not(target_arch = "wasm32"))]
            "to clipboard" => return if clipboard(Some(text(2))).is_some() { yes } else { Value::Nothing },
            "show pointer" => self.pointer_shown = whole(2) != 0,
            "background" => self.project.background = [2, 3, 4].map(|n| number(n) as f32),
            "wet" => if let Some(shine) = &mut self.shine { shine.wet = number(2) as f32; shine.again() },
            "reach" => self.reach = number(2) as f32,
            "fade" => self.fade = [number(2), number(3), number(4), number(5) * 255.0].map(|v| (v as f32 / 255.0).clamp(0.0, 1.0)),
            "stands" => self.stands = (args.len() > 4).then(|| Vec3::new(number(2) as f32, number(3) as f32, number(4) as f32)),
            "crt" => self.crt = (number(2) as f32).clamp(0.0, 1.0),
            // A value of a material's shader: which material, its name, and new numbers if it changes. Answers its numbers, or nothing
            "shader" => {
                let given: Vec<f32> = args[4.min(args.len())..].iter().map(|v| v.number() as f32).collect();
                let own = format!("{}/{}", self.level_name(), text(2));
                let name = if self.materials.contains_key(&own) { own.as_str() } else { text(2) };
                let with = format!("{name} (");                       // In the PS1 look a material can be there once more for another kind of thing
                let mut found = Value::Nothing;
                for (n, material) in self.project.materials.iter_mut().enumerate().filter(|(_, m)| m.name == name || m.name.starts_with(&with)) {
                    let Some((_, numbers)) = material.values.iter_mut().find(|(v, _)| v == text(3)) else { continue };
                    if !given.is_empty() && given.len() != numbers.len() { return Value::Nothing }
                    if !given.is_empty() && *numbers != given {
                        numbers.clone_from(&given);
                        if !self.drawn.iter().any(|d| matches!(d, Drawn::Values(m) if *m == n)) { self.drawn.push(Drawn::Values(n)) }
                    }
                    found = Value::Text(numbers.iter().map(f32::to_string).collect::<Vec<_>>().join("|"));
                }
                return found;
            }
            "ray" => return crate::rays::ask(self, "ray", &[2, 3, 4, 5, 6, 7, 8].map(|n| number(n) as f32), text(9)),
            "under" => return crate::rays::ask(self, "under", &[number(2) as f32], text(3)),
            #[cfg(feature = "bodies")]
            "gravity" => return crate::bodies::gravity(self, Vec3::new(number(2) as f32, number(3) as f32, number(4) as f32)),
            // Joins two bodies, see World.add_joint() in lapix/game.py: how, the two, then all numbers
            #[cfg(feature = "bodies")]
            "join" => {
                let numbers: Vec<f32> = args[5.min(args.len())..].iter().map(|v| v.number() as f32).collect();
                return crate::bodies::join(self, text(2), whole(3), whole(4), &numbers);
            }
            #[cfg(feature = "bodies")]
            "joined" => return crate::bodies::joined(self, whole(2), whole(3) != 0),
            "lines" => {
                let all: Vec<f32> = text(2).split_whitespace().filter_map(|w| w.parse().ok()).collect();
                self.lines = all.chunks_exact(7).map(|c| ([c[0], c[1], c[2]], [c[3], c[4], c[5]], c[6] as u32)).collect();
            }
            "screenshot" => self.screenshot = Some(text(2).into()),
            "move" => {
                // "thing what x y z " as often as needed. Answers how many it could move
                let words: Vec<&str> = text(2).split_whitespace().collect();
                let mut done = 0;
                for order in words.chunks_exact(5) {
                    let id: i64 = order[0].parse().unwrap_or(0);
                    let [x, y, z] = [2, 3, 4].map(|n| order[n].parse::<f32>().unwrap_or(0.0));
                    if let Some(thing) = self.things.get_mut(&id) {
                        match order[1] {
                            "0" => thing.at = Vec3::new(x, y, z),
                            "1" => thing.turned = Vec3::new(x, y, z),
                            _ => thing.scale = Vec3::new(x, y, z),
                        }
                        done += 1;
                    }
                }
                return Value::Int(done);
            }
            _ => {
                let id = whole(2);
                let Some(thing) = self.things.get(&id).or_else(|| self.asleep.get(&id)) else { return Value::Nothing };
                match text(1) {
                    "exists" => {}
                    "get" => {
                        return match text(3) {
                            // What the rules take for something in the 3D world, in the numbers of engine/python/rules.py
                            "code" => Value::Int(i32::from_le_bytes(if id == CAMERA { *b"ACRI" } else { *b"TSRI" }) as i64),
                            "name" => Value::Text(short(self.name_of(thing))),
                            "type" => Value::Int(38),
                            "visible" => Value::Int(thing.visible as i64),
                            "value" => thing.values.get(&whole(4)).cloned().unwrap_or(Value::Int(0)),
                            "x" | "y" => Value::Int(0),
                            _ => Value::Nothing,
                        }
                    }
                    "set" if text(3) == "value" && args.len() > 5 => {
                        self.things.get_mut(&id).unwrap().values.insert(whole(4), args[5].clone());
                    }
                    "destroy" if id != CAMERA => {
                        self.things.remove(&id);
                        self.asleep.remove(&id);
                    }
                    _ => return Value::Nothing,
                }
            }
        }
        yes
    }

    /// What Python does with a thing of this name. The first of the values is which one
    fn act(&mut self, what: &str, name: &str, values: &[Value]) -> Value {
        let number = |n: usize| values.get(n).map_or(0.0, |v| v.number() as f32);
        let text = |n: usize| values.get(n).map_or("", Value::text);
        let place = Vec3::new(number(1), number(2), number(3));
        let yes = Value::Int(1);
        match what {
            "create" => {
                let Some(kinds) = self.by_name.get(name) else { return Value::Nothing };
                let kind = *kinds.iter().find(|k| self.project.things[**k].level == self.level).unwrap_or(&kinds[0]);
                let known = &self.project.things[kind];
                let place = Place { at: [0.0; 3], turned: known.turned, scale: known.scale };
                let new = self.add(Some(kind), place);
                if let Some(thing) = self.things.get_mut(&new).filter(|t| t.level.is_some()) { thing.level = Some(self.level) }
                return Value::Int(new);
            }
            // The channel (0 for none), how often, volume, side, speed, seconds after its beginning, and a place, a thing there and how far it is heard
            "play" => {
                let or = |n: usize, usual: f32| if values.len() > n { number(n) } else { usual };
                let voice = Voice {
                    name: String::new(), length: 1.0, channel: Some(or(0, 0.0) as i64).filter(|c| *c != 0), left: or(1, 1.0) as i64 - 1, volume: or(2, 100.0), pan: or(3, 0.0), speed: or(4, 1.0).max(0.01), at: or(5, 0.0).max(0.0),
                    from: (values.len() > 10).then(|| (Vec3::new(number(6), number(7), number(8)), number(9) as i64, number(10))), paused: false, jumps: 0,
                };
                return if self.play(name, voice) { yes } else { Value::Nothing };
            }
            "silence" => { self.voices.stop(|v| v.name == name); return yes }
            "volume" | "pan" | "pitch" | "pause sound" | "seek" | "silence channel" | "sound at" => {
                let channel = Some(number(0) as i64).filter(|c| *c != 0);
                match what {
                    "silence channel" => self.voices.stop(|v| channel.is_none() || v.channel == channel),
                    "sound at" => return self.voices.on(channel).next().map_or(Value::Float(-1.0), |v| Value::Float(v.at as f64)),
                    _ => for v in self.voices.on(channel) {
                        match what {
                            "volume" => v.volume = number(1),
                            "pan" => v.pan = number(1),
                            "pitch" => v.speed = number(1).max(0.01),
                            "pause sound" => v.paused = number(1) != 0.0,
                            _ => { v.at = number(1).clamp(0.0, v.length); v.jumps += 1 }
                        }
                    },
                }
                return yes;
            }
            _ => {}
        }
        let id = values.first().map_or(0, |v| v.number() as i64);
        // The rules can also look after a thing in another level
        if let Some(thing) = self.asleep.remove(&id) {
            if what.starts_with("body ") || matches!(what, "attach" | "detach" | "attached to" | "hit of") { self.asleep.insert(id, thing); return Value::Nothing }
            self.things.insert(id, thing);
            let told = self.act(what, name, values);
            if let Some(thing) = self.things.remove(&id) { self.asleep.insert(id, thing); }
            return told;
        }
        // To whom, which bone, a place and angles
        if matches!(what, "attach" | "detach" | "attached to") && self.things.contains_key(&id) {
            return crate::attach::act(self, what, id, number(1) as i64, text(2), Vec3::new(number(3), number(4), number(5)), Vec3::new(number(6), number(7), number(8)));
        }
        #[cfg(feature = "bodies")]
        if what.starts_with("body ") || what == "hit of" { return crate::bodies::act(self, what, id, [1, 2, 3, 4, 5, 6].map(number), values.len() > 4) }
        let extra = if id == CAMERA { format!("|{}|{}|{}", self.target.x, self.target.y, self.target.z) } else { String::new() };
        let Some(thing) = self.things.get_mut(&id) else { return Value::Nothing };
        let kind = thing.kind.map(|n| &self.project.things[n]);
        match what {
            "place of" => {
                let (a, t, s) = (thing.at, thing.turned, thing.scale);
                return Value::Text(format!("{}|{}|{}|{}|{}|{}|{}|{}|{}{extra}", a.x, a.y, a.z, t.x, t.y, t.z, s.x, s.y, s.z));
            }
            "place" => thing.at = place,
            "turn" => thing.turned = place,
            "resize" => thing.scale = place,
            "show" => thing.visible = true,
            "hide" => thing.visible = false,
            "box of" => {
                let [w, h, d] = kind.map_or([6.0, 16.0, 6.0], |k| k.extent);
                return Value::Text(format!("{w}|{h}|{d}"));
            }
            "ground of" => return kind.and_then(|k| k.solid.clone()).map_or(Value::Nothing, Value::Text),
            "paint" => match self.material(text(1)) {
                Some(n) => self.things.get_mut(&id).unwrap().material = Some(n),
                None => return Value::Nothing,
            },
            "play frames of" => {
                let (first, last) = (number(1), number(2));
                thing.frame = first;
                thing.frames = (first, last, number(3));
                thing.once = number(4) != 0.0;
            }
            // Which frame it shows, from which to which it goes, and how fast. Changes the frame or the speed
            "frame of" => return Value::Text(format!("{}|{}|{}|{}", thing.frame, thing.frames.0, if thing.frames.1 == f32::MAX { -1.0 } else { thing.frames.1 }, thing.frames.2)),
            "see through" => thing.hidden = number(1).clamp(0.0, 1.0),
            "to frame" => thing.frame = number(1),
            "frame speed" => thing.frames.2 = number(1),
            "glide" | "follow" => {
                let between = text(5).split('|').filter_map(|p| {
                    let v: Vec<f32> = p.split(',').filter_map(|w| w.parse().ok()).collect();
                    (v.len() == 3).then(|| Vec3::new(v[0], v[1], v[2]))
                });
                thing.path = if what == "follow" { between.collect() } else { VecDeque::new() };
                thing.path.push_back(place);
                thing.speed = number(4) * 7.5;                  // The rules count in steps of 7.5 units a second
            }
            "halt" => { thing.path.clear(); thing.speed = 0.0 }
            "speed of" => return Value::Float((thing.speed / 7.5) as f64),
            "particles hitting" | "particles leaving" | "count particles" => {
                let Some(cloud) = &mut thing.cloud else { return Value::Nothing };
                let told = |all: Vec<(u32, i64, Vec3)>| Value::Text(all.iter().map(|(n, id, at)| format!("{n} {id} {:.3} {:.3} {:.3};", at.x, at.y, at.z)).collect());
                return match what {
                    "count particles" => Value::Int(cloud.all.len() as i64),
                    "particles hitting" => { cloud.notices = true; told(cloud.news.clone()) }
                    _ => told(cloud.leaving(place, Vec3::new(number(4), number(5), number(6))).into_iter().map(|(n, at)| (n, 0, at)).collect()),
                };
            }
            // Which, by their numbers, and how much of their speed is left after bouncing
            "stop particles" | "destroy particles" | "bounce particles" => {
                let Some(cloud) = &mut thing.cloud else { return Value::Nothing };
                let which: Vec<u32> = text(1).split(' ').filter_map(|n| n.parse().ok()).collect();
                cloud.change(what.split(' ').next().unwrap_or(""), &which, number(2));
            }
            "emit" | "make a burst of" => {
                let place = thing.matrix();
                let (Some(cloud), Some(how)) = (&mut thing.cloud, kind.and_then(|k| k.particles.as_ref())) else { return Value::Nothing };
                if what == "emit" { cloud.amount = number(1).max(0.0) } else { cloud.burst(how, place, number(1).max(0.0) as usize) }
            }
            "get the light of" | "set the light of" => {
                let Some(light) = &mut thing.light else { return Value::Nothing };
                if what == "get the light of" { return Value::Text(format!("{}|{}|{}|{}|{}", light.colour[0], light.colour[1], light.colour[2], light.reach, light.cone)) }
                light.colour = [number(1), number(2), number(3)];
                (light.reach, light.cone) = (number(4).max(0.001), number(5).clamp(0.0, 170.0));
            }
            "get text of" => return thing.words.clone().map_or(Value::Nothing, Value::Text),
            "set text of" if thing.words.is_some() => thing.words = Some(text(1).into()),
            "aim" if id == CAMERA => self.target = place,
            "see" if id == CAMERA => self.view = number(1),
            "see far" if id == CAMERA => self.far = number(1),
            "show pointer" => self.pointer_shown = true,
            "hide pointer" => self.pointer_shown = false,
            "load picture" => match self.materials.get(text(1)) {
                Some(&n) => {
                    let name = text(2).replace('\\', "/");
                    self.chosen.insert(n, name.clone());
                    self.drawn.push(Drawn::Picture(n, name));
                }
                None => return Value::Nothing,
            },
            _ => return Value::Nothing,
        }
        yes
    }

    /// A file of the game, or on the computer
    pub fn read_file(files: &Files, name: &str) -> Option<Vec<u8>> {
        if let Some(data) = files.get(name) {
            return Some(data.clone());
        }
        #[cfg(not(target_arch = "wasm32"))]
        return std::fs::read(name).ok();
        #[cfg(target_arch = "wasm32")]
        None
    }
}

/// The text in the clipboard of the computer, after putting another one there. It stays open: on Linux the text is gone with whoever put it there
#[cfg(not(target_arch = "wasm32"))]
fn clipboard(new: Option<&str>) -> Option<String> {
    thread_local! { static OPEN: std::cell::RefCell<Option<arboard::Clipboard>> = const { std::cell::RefCell::new(None) }; }
    OPEN.with(|open| {
        let mut open = open.borrow_mut();
        if open.is_none() { *open = arboard::Clipboard::new().ok() }
        let board = open.as_mut()?;
        match new {
            Some("") => board.clear().ok().map(|()| String::new()),
            Some(words) => board.set_text(words).ok().map(|()| words.into()),
            None => Some(board.get_text().unwrap_or_default()),
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn world() -> World {
        let project = Project::read(br#"{"format": 1, "name": "Test", "size": [320, 240], "background": [0, 0, 0], "camera": {"at": [0, 10, 0], "target": [0, 10, 5], "far": 100},
            "materials": [{"name": "a"}, {"name": "b"}],
            "things": [{"name": "Box", "shape": "model", "material": "a", "places": [{"at": [1, 2, 3]}, {"at": [4, 5, 6]}]}, {"name": "Later", "shape": "model", "scale": [2, 2, 2]}]}"#).unwrap();
        World::new(project, Files::new()).unwrap()
    }
    fn ask(world: &mut World, words: &[&str]) -> Value {
        let args: Vec<Value> = std::iter::once(Value::Int(1)).chain(words.iter().map(|w| w.parse::<f64>().map_or(Value::Text(w.to_string()), Value::Float))).collect();
        world.access(&args)
    }

    #[test]
    fn a_tick_asks_once() {
        let mut world = world();
        world.input.down.insert(87);
        world.input.tapped.insert(69);
        assert!(matches!(ask(&mut world, &["senses"]), Value::Text(t) if t == "69 87 /"));
        let id = *world.things.keys().find(|n| **n != CAMERA).unwrap();
        assert_eq!(world.move_all(&[id as f64, 0.0, 1.5, 2.0, 3.0, id as f64, 1.0, 0.0, 90.0, 0.0, 9999.0, 0.0, 0.0, 0.0, 0.0]), 2);
        assert_eq!((world.things[&id].at, world.things[&id].turned.y), (Vec3::new(1.5, 2.0, 3.0), 90.0));
    }

    #[test]
    fn the_glass_of_a_television() {
        let mut world = world();
        assert_eq!(world.on_glass([10.0, 20.0]), [10.0, 20.0]);         // Off: nothing moves
        ask(&mut world, &["crt", "1"]);
        assert_eq!(world.on_glass([160.0, 120.0]), [160.0, 120.0]);     // The middle never does
        let [x, y] = world.on_glass([0.0, 0.0]);
        assert!(x < -4.0 && y < -4.0, "the corner is black: {x} {y}");
    }

    #[test]
    fn finds_and_moves() {
        let w = &mut world();
        assert_eq!(ask(w, &["find", "Box"]), Value::Text("2 3 ".into()));
        assert_eq!(ask(w, &["do", "place of", "Box", "3"]), Value::Text("4|5|6|0|0|0|1|1|1".into()));
        assert_eq!(ask(w, &["move", "3 0 7 8 9 2 1 0 90 0"]), Value::Int(2));
        assert_eq!(w.things[&3].at, Vec3::new(7.0, 8.0, 9.0));
        assert_eq!(ask(w, &["do", "place of", "Camera", "1"]), Value::Text("0|10|0|0|0|0|1|1|1|0|10|5".into()));
        assert_eq!(ask(w, &["do", "place of", "Nobody", "77"]), Value::Nothing);
    }

    #[test]
    fn values_of_a_shader() {
        let w = &mut world();
        w.project.materials[0].values = vec![("speed".into(), vec![1.0]), ("tint".into(), vec![1.0, 0.5, 0.0])];
        assert_eq!(ask(w, &["shader", "a", "tint"]), Value::Text("1|0.5|0".into()));
        assert_eq!(ask(w, &["shader", "a", "speed", "1"]), Value::Text("1".into()));
        assert!(w.drawn.is_empty());                                                         // Nothing changed
        for v in ["2", "3"] { ask(w, &["shader", "a", "speed", v]); }
        assert!(w.drawn.len() == 1 && w.project.materials[0].values[0].1 == [3.0]);
        for wrong in [vec!["shader", "a", "sped", "1"], vec!["shader", "b", "speed", "1"], vec!["shader", "a", "tint", "1"]] { assert_eq!(ask(w, &wrong), Value::Nothing) }
    }

    #[test]
    fn draws_between_two_ticks() {
        let w = &mut world();
        w.remember();
        ask(w, &["move", "2 0 2 2 3 2 1 0 350 0 3 0 90 0 0"]);
        w.part = 0.5;
        assert_eq!(w.things[&2].between(0.5), (Vec3::new(1.5, 2.0, 3.0), Vec3::new(0.0, -5.0, 0.0)));
        assert_eq!(w.things[&3].between(0.5).0, Vec3::new(90.0, 0.0, 0.0));             // Too far: it jumped
        w.target = Vec3::new(5.0, 10.0, 0.0);
        w.target_was = Vec3::new(3.0, 10.0, 4.0);
        let way = w.seen_from().1;
        assert!((way.length() - 1.0).abs() < 1e-5 && way.x > 0.6 && way.x < 1.0);
        w.part = 1.0;
        assert_eq!(w.seen_from().1, Vec3::X);
    }

    #[test]
    fn creates_paints_and_destroys() {
        let w = &mut world();
        assert_eq!(ask(w, &["do", "create", "Later"]), Value::Int(4));
        assert_eq!(w.things[&4].scale, Vec3::splat(2.0));
        assert_eq!(ask(w, &["do", "paint", "Later", "4", "b"]), Value::Int(1));
        assert_eq!(w.things[&4].material, Some(1));
        assert_eq!(ask(w, &["do", "paint", "Later", "4", "c"]), Value::Nothing);
        ask(w, &["destroy", "4"]);
        assert_eq!(ask(w, &["exists", "4"]), Value::Nothing);
        assert_eq!(ask(w, &["destroy", "1"]), Value::Nothing);
    }

    #[test]
    fn glides_until_it_arrives() {
        let w = &mut world();
        ask(w, &["do", "glide", "Box", "2", "1", "2", "18", "2"]);
        for _ in 0..59 { w.tick() }
        assert!(w.things[&2].at.z < 18.0 && w.things[&2].at.z > 17.0);
        for _ in 0..3 { w.tick() }
        assert_eq!((w.things[&2].at.z, ask(w, &["do", "speed of", "Box", "2"])), (18.0, Value::Float(0.0)));
    }
}
