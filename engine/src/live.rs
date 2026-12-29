//! Changes that show while the game runs, under `lapix run`: lapix/live.py builds the game anew into the same folder and then touches live.txt.
//! What can be changed in place is, and all else goes on as it was. Otherwise the game starts again, with the player in the same place.
use crate::project::{Files, Place, Project};
use crate::render::Renderer;
use crate::rules::{desktop::Python3, with, Rules};
use crate::world::{index, Drawn, World, CAMERA};
use serde_json::Value as Json;
use std::collections::HashMap;
use std::time::{Instant, SystemTime};

/// The game in the folder where the engine is now
pub fn read() -> Result<World, String> {
    let (project, files) = parts(&get("game.json")?)?;
    World::new(project, files)
}

fn get(name: &str) -> Result<Vec<u8>, String> { std::fs::read(name).map_err(|p| format!("{name}: {p}")) }

fn parts(json: &[u8]) -> Result<(Project, Files), String> {
    let project = Project::read(json)?;
    let files = project.needs().into_iter().map(|name| get(&name).map(|data| (name, data))).collect::<Result<Files, _>>()?;
    Ok((project, files))
}

pub fn rules() -> Result<Option<Box<dyn Rules>>, String> {
    Ok(match with(|w| code_of(w)) {
        Some(code) => Some(Box::new(Python3::start(&code)?)),
        None => None,
    })
}

fn code_of(world: &World) -> Option<String> { world.project.rules.as_ref().map(|name| String::from_utf8_lossy(&world.files[name]).into_owned()) }

/// game.json without the lines that things come from: they change with every line that is added above
fn plain(json: &[u8]) -> Result<Json, String> {
    let mut made: Json = serde_json::from_slice(json).map_err(|p| p.to_string())?;
    for thing in made["things"].as_array_mut().into_iter().flatten() { if let Some(thing) = thing.as_object_mut() { thing.remove("made"); } }
    Ok(made)
}

/// The floors and walls, which are read when they are needed
fn solids(json: &Json) -> HashMap<String, Vec<u8>> {
    json["things"].as_array().into_iter().flatten().filter_map(|t| t["solid"].as_str()).filter_map(|name| Some((name.to_string(), std::fs::read(name).ok()?))).collect()
}

pub struct Live {
    looked: Instant,
    seen: Option<SystemTime>,
    json: Json,
    solids: HashMap<String, Vec<u8>>,
}

fn touched() -> Option<SystemTime> { std::fs::metadata("live.txt").and_then(|m| m.modified()).ok() }

impl Live {
    /// Only for a game that somebody works on
    pub fn new() -> Option<Live> {
        std::env::var_os("LAPIX_LIVE")?;
        let json = plain(&std::fs::read("game.json").ok()?).ok()?;
        Some(Live { looked: Instant::now(), seen: touched(), solids: solids(&json), json })
    }

    /// Whether the game was built again
    pub fn is_due(&mut self) -> bool {
        if self.looked.elapsed().as_secs_f32() < 0.2 { return false }
        self.looked = Instant::now();
        let now = touched();
        let due = now != self.seen;
        self.seen = now;
        due
    }

    /// Gives whether the game started again. If something is wrong, nothing was changed
    pub fn change(&mut self, rules: &mut Option<Box<dyn Rules>>, renderer: &mut Renderer) -> Result<bool, String> {
        let text = get("game.json")?;
        let (json, (project, files)) = (plain(&text)?, parts(&text)?);
        let ground = solids(&json);
        let fresh = World::new(project.clone(), files.clone())?;
        let (before, code) = (with(|w| code_of(w)), code_of(&fresh));
        let same_files = with(|w| w.files.iter().all(|(name, data)| Some(name) == w.project.rules.as_ref() || files.get(name).is_none_or(|new| new == data)));
        if json == self.json && before == code && same_files && ground == self.solids { return Ok(false) }
        let mut reason = with(|w| w.unfit(&self.json, &json, &files, ground != self.solids)).unwrap_or_default();
        if reason.is_empty() {
            reason = match (rules.as_mut(), &before, &code) {
                (Some(rules), Some(_), Some(code)) => rules.live("fits", code),
                (None, None, None) => String::new(),
                _ => "the rules are new".into(),
            };
        }
        let looks = !same_files || ["things", "materials", "sky", "levels"].iter().any(|part| without_places(&self.json[*part]) != without_places(&json[*part]));
        let drawn = if looks || !reason.is_empty() { Some(Renderer::new(renderer.device.clone(), renderer.queue.clone(), &fresh)?) } else { None };
        if reason.is_empty() {
            with(|w| w.change(&self.json, &json, project, files, drawn.is_some()));
            if let (Some(rules), Some(code)) = (rules.as_mut(), &code) { rules.live("change", code); }
            println!("lapix: the change is in the game");
        } else {
            let kept = rules.as_mut().map(|r| r.live("keep", ""));
            with(|w| {
                let mut fresh = fresh;
                fresh.fullscreen = w.fullscreen;
                std::mem::swap(&mut fresh.input, &mut w.input);
                *w = fresh;
            });
            *rules = None;
            *rules = self::rules()?;
            if let (Some(rules), Some(kept)) = (rules.as_mut(), kept) { rules.live("resume", &kept); }
            println!("lapix: the game started again: {reason}");
        }
        if let Some(drawn) = drawn { *renderer = drawn }
        (self.json, self.solids) = (json, ground);
        Ok(!reason.is_empty())
    }
}

/// Places alone need no new models or pictures
fn without_places(part: &Json) -> Json {
    let mut part = part.clone();
    for one in part.as_array_mut().into_iter().flatten().filter_map(Json::as_object_mut) { one.remove("places"); }
    part
}


/// Which kind of thing: its level and its name
fn who(thing: &Json) -> (u64, &str) { (thing["level"].as_u64().unwrap_or(0), thing["name"].as_str().unwrap_or("")) }
fn list(part: &Json) -> &[Json] { part.as_array().map_or(&[], |all| all) }
/// What a level has of its own. The first one's is beside everything else
fn about(json: &Json, level: usize) -> &Json { if level == 0 { json } else { &json["levels"][level - 1] } }

impl World {
    /// Why a changed game can't go on as it is, or nothing
    fn unfit(&self, old: &Json, new: &Json, files: &Files, ground: bool) -> Option<String> {
        let free = ["background", "ambient", "fog", "sky", "things", "materials", "files", "levels", "camera", "rules"];
        let (Json::Object(a), Json::Object(b)) = (old, new) else { return Some("it is another game".into()) };
        if let Some(key) = a.keys().chain(b.keys()).find(|k| !free.contains(&k.as_str()) && a.get(*k) != b.get(*k)) { return Some(format!("its {key} changed")) }
        if let Some(sound) = self.project.sounds.iter().find(|s| self.files.get(&s.file) != files.get(&s.file)) { return Some(format!("the sound {} changed", sound.name)) }
        let (la, lb) = (list(&old["levels"]), list(&new["levels"]));
        if la.len() != lb.len() || la.iter().zip(lb).any(|(a, b)| ["name", "physics", "mirror"].iter().any(|k| a[*k] != b[*k])) { return Some("its levels changed".into()) }
        // What falls or is mirrored knows its things by their numbers
        let part = |key: &str| (0..=la.len()).map(|n| &about(new, n)[key]).filter(|p| !p.is_null()).collect::<Vec<_>>();
        let (falls, mirrors) = (part("physics"), part("mirror"));
        if falls.is_empty() && mirrors.is_empty() { return None }
        let (ta, tb) = (list(&old["things"]), list(&new["things"]));
        if ta.len() != tb.len() || ta.iter().zip(tb).any(|(a, b)| who(a) != who(b)) { return Some("there are other things, in a game with bodies".into()) }
        let is_body = |name: &str| falls.iter().any(|p| list(&p["bodies"]).iter().any(|b| b["things"] == name)) || mirrors.iter().any(|m| m.to_string().contains(&format!("\"{name}\"")));
        if ground && !falls.is_empty() { return Some("the ground of a game with bodies changed".into()) }
        ta.iter().zip(tb).find(|(a, b)| a != b && (is_body(who(b).1) || !falls.is_empty() && b["solid"].is_string())).map(|(_, b)| format!("{} is a body", who(b).1))
    }

    /// Becomes the changed game. What the rules did stays, unless the same thing was changed. looks: the pictures and models are new too
    fn change(&mut self, old: &Json, new: &Json, project: Project, files: Files, looks: bool) {
        let Ok((by_name, materials)) = index(&project) else { return };                     // World::new() found it right before
        let mut was = std::mem::replace(&mut self.project, project);
        self.files = files;
        // -- What the levels are like. The one where the player is has its own in the project
        let now = self.project.clone();
        for level in 0..=now.levels.len() {
            let differs = |key: &str| about(old, level)[key] != about(new, level)[key];
            let (background, ambient, fog, camera) = if level == 0 { (now.background, now.ambient, now.fog, now.camera.clone()) } else { let l = &now.levels[level - 1]; (l.background, l.ambient, l.fog, l.camera.clone()) };
            let (view, far) = (camera.view, camera.far);
            let seen = |key: &str| about(old, level)["camera"][key] != about(new, level)["camera"][key];
            if level == self.level {
                self.project.background = if differs("background") { background } else { was.background };
                self.project.ambient = if differs("ambient") { ambient } else { was.ambient };
                self.project.fog = if differs("fog") { fog } else { was.fog };
                self.project.camera = camera;
                if seen("view") { self.view = view }
                if seen("far") { self.far = far }
            } else if let Some(rest) = &mut self.resting[level] {
                if differs("background") { rest.how.background = background }
                if differs("ambient") { rest.how.ambient = ambient }
                if differs("fog") { rest.how.fog = fog }
                rest.how.camera = camera;
                if seen("view") { rest.view = view }
                if seen("far") { rest.far = far }
            }
        }
        (self.project.mirror, self.project.physics) = (was.mirror.take(), was.physics.take());
        // -- Materials. One that is as before keeps what the rules did with it
        let (ma, mb) = (list(&old["materials"]), list(&new["materials"]));
        let material_now: Vec<Option<usize>> = was.materials.iter().map(|m| materials.get(&m.name).copied()).collect();
        for (n, to) in material_now.iter().enumerate() {
            if let Some(to) = to { if ma[n] == mb[*to] { self.project.materials[*to] = was.materials[n].clone() } }
        }
        if looks {
            for n in 0..self.project.materials.len() { if self.project.materials[n].shader.is_some() { self.drawn.push(Drawn::Values(n)) } }
            self.drawn.retain(|d| !matches!(d, Drawn::Picture(..)));
            for (n, name) in std::mem::take(&mut self.chosen) {
                if let Some(to) = material_now[n].filter(|to| ma[n] == mb[*to]) {
                    self.chosen.insert(to, name.clone());
                    self.drawn.push(Drawn::Picture(to, name));
                }
            }
        }
        // -- Things
        let (ta, tb) = (list(&old["things"]), list(&new["things"]));
        let places: HashMap<(u64, &str), usize> = tb.iter().enumerate().map(|(n, t)| (who(t), n)).collect();
        let kind_now: Vec<Option<usize>> = ta.iter().map(|t| places.get(&who(t)).copied()).collect();
        let default = |project: &Project, materials: &HashMap<String, usize>, kind: usize| project.things[kind].material.as_ref().and_then(|m| materials.get(m).copied());
        for all in [&mut self.things, &mut self.asleep] {
            all.retain(|_, thing| thing.kind.is_none_or(|k| kind_now[k].is_some()));
            for thing in all.values_mut() {
                let Some(before) = thing.kind else { continue };
                let kind = kind_now[before].unwrap();
                let (a, b, known) = (&ta[before], &tb[kind], &self.project.things[kind]);
                thing.kind = Some(kind);
                let usual = default(&self.project, &materials, kind);
                thing.material = if thing.material == default(&was, &self.materials, before) { usual } else { thing.material.and_then(|m| material_now[m]).or(usual) };
                if a["light"] != b["light"] { thing.light = known.light.clone() }
                if a["text"] != b["text"] { thing.words = known.text.as_ref().map(|t| t.words.clone()) }
                if a["hidden"] != b["hidden"] { thing.visible = !known.hidden }
                if a["particles"] != b["particles"] { thing.cloud = known.particles.as_ref().map(|p| crate::particles::Cloud::new(p, 1)) }
            }
        }
        (self.by_name, self.materials) = (by_name, materials);
        self.links.figures = std::mem::take(&mut self.links.figures).into_iter().filter_map(|(k, figure)| Some((kind_now[k]?, figure))).collect();
        self.rays = Default::default();
        let mut placed: Vec<Vec<i64>> = vec![vec![]; tb.len()];
        for (n, ids) in std::mem::take(&mut self.placed).into_iter().enumerate() { if let Some(kind) = kind_now[n] { placed[kind] = ids } }
        for (kind, mut left) in placed.into_iter().enumerate() {
            let before = kind_now.iter().position(|k| *k == Some(kind)).map_or(&[][..], |k| list(&ta[k]["places"]));
            let after = list(&tb[kind]["places"]);
            let mut ids = vec![0; after.len()];
            // Those that stayed where they were are the same things, wherever they are in the list. The others follow in their order
            let mut free: Vec<(usize, i64)> = left.drain(..).enumerate().collect();
            for (n, place) in after.iter().enumerate() {
                if let Some(at) = free.iter().position(|(old, _)| before.get(*old) == Some(place)) { ids[n] = free.remove(at).1 }
            }
            let mut free = free.into_iter();
            for (n, id) in ids.iter_mut().enumerate().filter(|(_, id)| **id == 0) {
                let place: Place = self.project.things[kind].places[n].clone();
                match free.next() {
                    Some((_, old)) => {
                        *id = old;
                        if let Some(thing) = self.things.get_mut(&old).or(self.asleep.get_mut(&old)) { thing.put(place.at.into(), place.turned.into(), place.scale.into()) }
                    }
                    None => *id = self.add(Some(kind), place),
                }
            }
            for (_, gone) in free { if gone != CAMERA { self.things.remove(&gone); self.asleep.remove(&gone); } }
            self.placed.push(ids);
        }
        self.sort_levels();
    }
}
