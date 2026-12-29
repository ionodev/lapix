//! The bug reporter. A key stops the game and shows its picture: marks and a note say what is wrong with it, and both are kept as a picture and
//! a text file. A browser collects them, and offers all as one download when Tab says so. Nothing is sent anywhere. See guides/reports.md
use crate::project::Reports;
use crate::rays;
use crate::render::{Reading, Renderer};
use crate::rules::with;
use crate::world::{Thing, World, CAMERA};
use glam::Vec3;
use std::collections::{HashMap, HashSet};

/// The Western letters of lapix/fonts/pixel12.letters, in the same form, see tools/pack_font.py. Its licence is in lapix/fonts/OFL.txt
static LETTERS: &[u8] = include_bytes!("../../lapix/fonts/latin12.letters");
const ROWS: usize = 14;
/// How large the game's picture is on the page, so that there is room for words below it
const PART: f32 = 0.8;
const HELP: &str = if cfg!(target_arch = "wasm32") { COLLECTS } else { "Click: point  Drag: box  Right click: undo  Enter: keep  Esc: drop" };
const COLLECTS: &str = "Click, drag: mark  Right click: undo  Enter: keep  Esc: drop  Tab: zip";
const LEFT: i64 = 1;
const RIGHT: i64 = 2;
const ENTER: i64 = 0x0D;
const ESCAPE: i64 = 0x1B;
const TAB: i64 = 0x09;
const INK: [u8; 3] = [240, 236, 224];
const QUIET: [u8; 3] = [150, 152, 160];
const MARK: [u8; 3] = [255, 220, 40];
const BAD: [u8; 3] = [255, 110, 90];

pub struct Reporter {
    how: Reports,
    state: State,
    /// Keys that went down on the page. The game doesn't hear of them until they are up
    held: HashSet<i64>,
    /// In a browser: how many wait for Tab, also from before the page was loaded again
    kept: u32,
}

enum State {
    Closed,
    /// The next picture is the one
    Wanted,
    Reading(Reading),
    Open(Box<Page>),
}

struct Page {
    /// The game's picture, four bytes for each dot, and how large it is
    shot: Vec<u8>,
    size: [usize; 2],
    marks: Vec<Mark>,
    note: String,
    /// Where the mouse is and where it went down, in dots of the game's picture
    pointer: [f32; 2],
    from: Option<[f32; 2]>,
    /// What the mouse points at, or what went wrong
    says: String,
    bad: bool,
    stale: bool,
}

/// A point is a box without a size
struct Mark {
    low: [f32; 2],
    high: [f32; 2],
    found: Vec<Seen>,
}

/// Something in the picture: which part of the looks met it, how far away and where that was
struct Seen {
    id: i64,
    part: f32,
    far: f32,
    place: Vec3,
}

impl Reporter {
    pub fn new(world: &World) -> Option<Reporter> {
        world.project.reporter.clone().map(|how| Reporter { how, state: State::Closed, held: HashSet::new(), kept: waiting() })
    }

    /// Whether the game waits
    pub fn stands(&self) -> bool { !matches!(self.state, State::Closed) }
    pub fn is_open(&self) -> bool { matches!(self.state, State::Open(_)) }

    /// A key or a button of the mouse. typed: the same words as in World::input. Gives whether it is meant for the reporter
    pub fn takes(&mut self, key: i64, down: bool, typed: &str) -> bool {
        if !down {
            if key == LEFT { self.let_go() }
            return self.held.remove(&key) && key != 0;
        }
        if self.held.contains(&key) && (key == self.how.key || !self.is_open()) { return true }        // It repeats while it is held
        if key == self.how.key && !self.stands() {
            self.state = State::Wanted;
            with(|w| { w.input.down.clear(); w.input.tapped.clear() });
            self.held.insert(key);
            return true;
        }
        if !self.stands() { return false }
        self.held.insert(key);
        let State::Open(page) = &mut self.state else { return true };
        (page.stale, page.bad) = (true, false);
        match key {
            LEFT => page.from = page.inside().then_some(page.pointer),
            RIGHT => { page.marks.pop(); }
            ESCAPE => self.close(),
            _ if key == ENTER || key == self.how.key => { self.keep(); }
            TAB if cfg!(target_arch = "wasm32") => self.finish(),
            _ => match typed.trim_end() {
                "backspace" => { page.note.pop(); }
                _ => if let Some(text) = typed.strip_prefix('=') { page.note += text.trim_end_matches('\n') },
            },
        }
        true
    }

    /// The left button is up: a click is a point, and dragging makes a box
    fn let_go(&mut self) {
        let State::Open(page) = &mut self.state else { return };
        let Some(from) = page.from.take() else { return };
        let (low, high) = page.corners(from);
        let small = (high[0] - low[0]).max(high[1] - low[1]) < page.size[1] as f32 / 80.0;
        let (low, high) = if small { (from, from) } else { (low, high) };
        page.marks.push(Mark { low, high, found: with(|w| if small { at_point(w, low) } else { in_box(w, low, high, [24, 18]) }) });
        page.stale = true;
    }

    /// The window lost the keyboard: nobody will say when its keys are up
    pub fn forget(&mut self) { self.held.clear() }

    /// Where the mouse is, in dots of the window's picture, as in World::input
    pub fn pointer(&mut self, [x, y]: [f32; 2]) {
        let State::Open(page) = &mut self.state else { return };
        let [wide, _] = page.size.map(|v| v as f32);
        page.pointer = [(x - wide * (1.0 - PART) / 2.0) / PART, y / PART];
        if !page.bad { page.says = if page.inside() { with(|w| at_point(w, page.pointer).first().map_or(String::new(), |s| called(w, s.id))) } else { String::new() } }
        page.stale = true;
    }

    /// After each picture: takes the one that was asked for, and gives the renderer the page. A browser needs a few pictures for that
    pub fn draw(&mut self, renderer: &mut Renderer) {
        if matches!(self.state, State::Wanted) { self.state = State::Reading(renderer.start_reading()) }
        if let State::Reading(reading) = &self.state {
            match renderer.finish_reading(reading) {
                None => return,
                Some(Ok(shot)) => {
                    let size = with(|w| w.project.size.map(|v| v as usize));
                    self.state = State::Open(Box::new(Page { shot, size, marks: vec![], note: String::new(), pointer: [-1.0; 2], from: None, says: String::new(), bad: false, stale: true }));
                    let at = with(|w| w.input.pointer);
                    self.pointer(at);
                }
                Some(Err(problem)) => {
                    log::error!("no picture for a report: {problem}");
                    self.state = State::Closed;
                }
            }
        }
        match &mut self.state {
            State::Open(page) => if std::mem::take(&mut page.stale) {
                let sheet = page.draw(self.kept);
                renderer.lay_over(Some((&sheet.dots, [sheet.wide as u32, sheet.high as u32])));
            },
            _ => renderer.lay_over(None),
        }
    }

    /// The page as it is on the screen, for playtests
    pub fn picture(&self) -> Option<(Vec<u8>, [u32; 2])> {
        let State::Open(page) = &self.state else { return None };
        let sheet = page.draw(self.kept);
        Some((sheet.dots, [sheet.wide as u32, sheet.high as u32]))
    }

    fn close(&mut self) {
        self.state = State::Closed;
        with(|w| { w.input.moved = [0.0; 2]; w.input.down.clear(); w.input.tapped.clear() });
    }

    /// Gives whether it is kept
    fn keep(&mut self) -> bool {
        let State::Open(page) = &mut self.state else { return false };
        let made = page.picture().and_then(|(picture, size)| store(&self.how, self.kept + 1, |name| with(|w| page.tell(w, name, size)), picture));
        match made {
            Ok(name) => {
                self.kept += 1;
                log::info!("the report is in {name}");
                self.close();
                true
            }
            Err(problem) => {
                (page.says, page.bad) = (format!("Not kept: {problem}"), true);
                false
            }
        }
    }

    /// All reports in one file. The open one is among them if anything was written or marked
    fn finish(&mut self) {
        let State::Open(page) = &self.state else { return };
        if !(page.marks.is_empty() && page.note.trim().is_empty()) && !self.keep() { return }
        match hand_over() {
            Ok(()) => {
                self.kept = 0;
                self.close();
            }
            Err(problem) => if let State::Open(page) = &mut self.state { (page.says, page.bad) = (problem, true) },
        }
    }
}

/// Puts a report into the folder as the next number, and gives its name. text: made when the number is known
#[cfg(not(target_arch = "wasm32"))]
fn store(how: &Reports, _: u32, text: impl Fn(&str) -> String, picture: Vec<u8>) -> Result<String, String> {
    use std::io::Write;
    let folder = std::path::Path::new(how.folder.as_deref().unwrap_or("reports"));
    let say = |p: std::io::Error| p.to_string();
    std::fs::create_dir_all(folder).map_err(say)?;
    let known = std::fs::read_dir(folder).map_err(say)?.filter_map(|f| f.ok()?.path().file_stem()?.to_str()?.parse::<u32>().ok()).max().unwrap_or(0);
    let name = format!("{:03}", known + 1);
    for (end, data) in [("png", picture), ("txt", text(&name).into_bytes())] {
        std::fs::File::create_new(folder.join(format!("{name}.{end}"))).and_then(|mut f| f.write_all(&data)).map_err(say)?;
    }
    println!("Kept a report: reports/{name}.txt and {name}.png");
    Ok(name)
}

/// A browser puts it to the others, see web/play.js
#[cfg(target_arch = "wasm32")]
fn store(_: &Reports, _: u32, text: impl Fn(&str) -> String, picture: Vec<u8>) -> Result<String, String> {
    let name = crate::web::next_report();
    crate::web::add_report(&name, text(&name).as_bytes(), &picture)?;
    Ok(name)
}

#[cfg(not(target_arch = "wasm32"))]
fn waiting() -> u32 { 0 }
#[cfg(target_arch = "wasm32")]
fn waiting() -> u32 { crate::web::reports_waiting() }

/// Offers all reports as one download
#[cfg(not(target_arch = "wasm32"))]
fn hand_over() -> Result<(), String> { Ok(()) }
#[cfg(target_arch = "wasm32")]
fn hand_over() -> Result<(), String> {
    let files = crate::web::reports();
    let names: Vec<&str> = files.iter().filter_map(|(name, _)| name.strip_suffix(".txt")).collect();
    let which = match names[..] { [] => return Err("No reports yet: write a note or mark something".into()), [one] => format!("report {one}"), [first, .., last] => format!("reports {first}-{last}") };
    crate::web::download(&format!("{} {which}.zip", with(|w| w.project.name.replace(['/', '\\', ':'], "-"))), &zip(&files))?;
    crate::web::reports_given();
    Ok(())
}

/// A .zip whose files aren't made smaller: a .png is small already
#[cfg(any(target_arch = "wasm32", test))]
fn zip(files: &[(String, Vec<u8>)]) -> Vec<u8> {
    let sum = |data: &[u8]| !data.iter().fold(!0u32, |sum, b| (0..8).fold(sum ^ *b as u32, |s, _| (s >> 1) ^ (0xEDB88320 & (s & 1).wrapping_neg())));
    let (mut out, mut list) = (vec![], vec![]);
    for (name, data) in files {
        let at = out.len() as u32;
        let mut about = vec![20, 0, 0, 8, 0, 0, 0, 0, 0x21, 0x5C];               // Version 2.0, names in UTF-8, stored, and a day
        for n in [sum(data), data.len() as u32, data.len() as u32, name.len() as u32] { about.extend(n.to_le_bytes()) }      // Its name's length, and 0 for more
        out.extend(b"PK\x03\x04");
        out.extend(&about);
        out.extend(name.as_bytes());
        out.extend(data);
        list.extend(b"PK\x01\x02\x14\x00");
        list.extend(&about);
        list.extend([0; 10]);
        list.extend(at.to_le_bytes());
        list.extend(name.as_bytes());
    }
    let (at, count) = (out.len() as u32, (files.len() as u16).to_le_bytes());
    out.extend(&list);
    out.extend(b"PK\x05\x06\0\0\0\0");
    out.extend([count, count].concat());
    out.extend((list.len() as u32).to_le_bytes());
    out.extend(at.to_le_bytes());
    out.extend([0; 2]);
    out
}

// -- What is in the picture

/// What one look through the picture meets
fn look(world: &mut World, at: [f32; 2]) -> Option<rays::Hit> {
    let (start, way) = rays::through_picture(world, at);
    let far = world.far;
    rays::cast(world, start, way, far, &[])
}

/// Where a place of the world is in the picture, in its dots, and how far ahead of the camera
fn in_picture(world: &World, place: Vec3) -> Option<[f32; 2]> {
    let (at, ahead) = world.seen_from();
    let right = Vec3::Y.cross(ahead).try_normalize().unwrap_or(Vec3::X);
    let (off, [wide, high]) = (place - at, world.project.size.map(|v| v as f32));
    let deep = off.dot(ahead);
    if deep < 0.1 { return None }
    let scale = high / 2.0 / (world.view.to_radians() / 2.0).tan() / deep;
    Some([wide / 2.0 + off.dot(right) * scale, high / 2.0 - off.dot(ahead.cross(right)) * scale])
}

fn shape_of<'a>(world: &'a World, thing: &Thing) -> &'a str { thing.kind.map_or("camera", |k| &world.project.things[k].shape) }

fn is_panel(world: &World, thing: &Thing) -> bool { thing.material.is_some_and(|m| world.project.materials[m].flat.is_some()) }

/// Panels, lamps, particles, words and places in this part of the picture. No ray meets them. near: how far beside it they may be, in dots
fn without_surface(world: &World, low: [f32; 2], high: [f32; 2], near: f32) -> Vec<Seen> {
    let eye = world.camera().at;
    let mut found = vec![];
    for (&id, thing) in world.things.iter().filter(|(id, _)| **id != CAMERA) {
        let panel = thing.visible && is_panel(world, thing);
        let bodiless = matches!(shape_of(world, thing), "light" | "particles" | "text" | "empty") && (thing.visible || shape_of(world, thing) == "empty") && !thing.light.as_ref().is_some_and(|l| l.sun);
        if !panel && !bodiless { continue }
        let place = thing.matrix();
        let corners: Vec<[f32; 2]> = if panel { [(-0.5, -0.5), (0.5, 0.5)].iter().filter_map(|&(x, y)| in_picture(world, place.transform_point3(Vec3::new(x, y, 0.0)))).collect() } else { in_picture(world, thing.at).into_iter().collect() };
        if corners.is_empty() { continue }
        let room = if panel { 0.0 } else { near };
        let inside = (0..2).all(|n| {
            let (a, b) = corners.iter().fold((f32::MAX, f32::MIN), |(a, b), c| (a.min(c[n]), b.max(c[n])));
            b >= low[n] - room && a <= high[n] + room
        });
        if inside { found.push(Seen { id, part: 0.0, far: thing.at.distance(eye), place: thing.at }) }
    }
    found.sort_by(|a, b| a.far.total_cmp(&b.far));
    found
}

fn at_point(world: &mut World, at: [f32; 2]) -> Vec<Seen> {
    let hit = look(world, at).map(|h| Seen { id: h.id, part: 1.0, far: h.far, place: h.place });
    let near = world.project.size[1] as f32 / 24.0;
    // Panels are in front of everything
    let (mut all, beside): (Vec<Seen>, Vec<Seen>) = without_surface(world, at, at, near).into_iter().partition(|s| is_panel(world, &world.things[&s.id]));
    all.extend(hit);
    all.extend(beside);
    all
}

/// Everything in a part of the picture, the nearest first. looks: how many, across and down
fn in_box(world: &mut World, low: [f32; 2], high: [f32; 2], [across, down]: [usize; 2]) -> Vec<Seen> {
    let mut found: HashMap<i64, Seen> = HashMap::new();
    let part = 1.0 / (across * down) as f32;
    let mut met = |world: &mut World, at: [f32; 2], part: f32| if let Some(h) = look(world, at) {
        let one = found.entry(h.id).or_insert(Seen { id: h.id, part: 0.0, far: h.far, place: h.place });
        one.part += part;
        if h.far < one.far { (one.far, one.place) = (h.far, h.place) }
    };
    for n in 0..across * down {
        let at = |k: usize, step: usize, all: usize| low[k] + (high[k] - low[k]) * (step as f32 + 0.5) / all as f32;
        met(world, [at(0, n % across, across), at(1, n / across, down)], part);
    }
    // What is so small that it was between those looks
    let mut small: Vec<(f32, [f32; 2])> = world.things.iter().filter(|(_, t)| t.visible).filter_map(|(_, t)| {
        let at = in_picture(world, t.at)?;
        (0..2).all(|n| at[n] >= low[n] && at[n] <= high[n]).then(|| (t.at.distance(world.camera().at), at))
    }).collect();
    small.sort_by(|a, b| a.0.total_cmp(&b.0));
    for (_, at) in small.into_iter().take(300) { met(world, at, 0.0) }
    let mut all: Vec<Seen> = found.into_values().collect();
    all.extend(without_surface(world, low, high, 0.0));
    all.sort_by(|a, b| a.far.total_cmp(&b.far).then(a.id.cmp(&b.id)));
    all
}

/// Its name as playtests know it: "Crate#2" is the second crate
fn called(world: &World, id: i64) -> String {
    let Some(thing) = world.things.get(&id) else { return String::new() };
    let same = || world.things.iter().filter(|(_, t)| t.kind == thing.kind);
    let name = world.name_of(thing);
    if same().count() > 1 { format!("{name}#{}", same().filter(|(k, _)| **k <= id).count()) } else { name.into() }
}

fn short(n: f32) -> String {
    let text = format!("{n:.2}");
    let text = text.trim_end_matches('0').trim_end_matches('.');
    if text == "-0" { "0".into() } else { text.into() }
}
fn three(v: Vec3) -> String { format!("({}, {}, {})", short(v.x), short(v.y), short(v.z)) }

/// One line about a thing
fn about(world: &World, seen: &Seen) -> String {
    let Some(thing) = world.things.get(&seen.id) else { return "something that is gone".into() };
    let mut line = format!("{}: number {}, at {}", called(world, seen.id), seen.id, three(thing.at));
    if thing.turned != Vec3::ZERO { line += &format!(", turned {}", three(thing.turned)) }
    let Some(kind) = thing.kind.map(|k| &world.project.things[k]) else { return line };
    let large = Vec3::from(kind.extent) * thing.scale;
    if large != Vec3::ZERO { line += &format!(", size {}", three(large)) }
    line += &format!(", {} away", short(seen.far));
    if seen.part > 0.0 && seen.part < 1.0 { line += &format!(", fills {} %", short(seen.part * 100.0)) }
    line += &format!("; {}", if is_panel(world, thing) { "panel" } else { &kind.shape });
    if let Some(file) = &kind.file { line += &format!(" {file}") }
    if let Some(m) = thing.material.map(|m| &world.project.materials[m]) {
        line += &format!(", material {}", m.name);
        if let Some(picture) = &m.picture { line += &format!(" with {picture}") }
    }
    if let Some(made) = &kind.made { line += &format!("; made in {made}") }
    line
}

/// The clock of the computer, in UTC: 2026-12-28 15:04
fn clock() -> String {
    #[cfg(not(target_arch = "wasm32"))]
    use std::time::{SystemTime, UNIX_EPOCH};
    #[cfg(target_arch = "wasm32")]
    use web_time::{SystemTime, UNIX_EPOCH};
    date(SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |t| t.as_secs() as i64))
}

fn date(seconds: i64) -> String {
    let (days, minutes) = (seconds.div_euclid(86400) + 719468, seconds.rem_euclid(86400) / 60);
    // The calendar in rounds of 400 years, whose years begin in March
    let (round, day) = (days.div_euclid(146097), days.rem_euclid(146097));
    let year = (day - day / 1460 + day / 36524 - day / 146096) / 365;
    let day = day - (365 * year + year / 4 - year / 100);
    let month = (5 * day + 2) / 153;
    let (day, month) = (day - (153 * month + 2) / 5 + 1, if month < 10 { month + 3 } else { month - 9 });
    format!("{:04}-{month:02}-{day:02} {:02}:{:02}", year + round * 400 + (month <= 2) as i64, minutes / 60, minutes % 60)
}

impl Page {
    fn inside(&self) -> bool { (0..2).all(|n| self.pointer[n] >= 0.0 && self.pointer[n] < self.size[n] as f32) }

    /// The box from there to the mouse, no larger than the picture
    fn corners(&self, from: [f32; 2]) -> ([f32; 2], [f32; 2]) {
        let to = [0, 1].map(|n| self.pointer[n].clamp(0.0, self.size[n] as f32));
        ([0, 1].map(|n| from[n].min(to[n])), [0, 1].map(|n| from[n].max(to[n])))
    }

    /// Small pictures are enlarged, so that marks and words are sharp beside them
    fn times(&self) -> usize { 700usize.div_ceil(self.size[1]) }

    /// The words of a report
    fn tell(&self, world: &mut World, name: &str, [wide, high]: [usize; 2]) -> String {
        let times = self.times();
        let place = |p: [f32; 2]| format!("({}, {})", short(p[0] * times as f32), short(p[1] * times as f32));
        let all = in_box(world, [0.0; 2], self.size.map(|v| v as f32), [48, 36]);
        let world = &*world;
        let (at, ahead) = (world.camera().at, world.seen_from().1);
        let (turn, tilt) = (ahead.x.atan2(ahead.z).to_degrees(), ahead.y.clamp(-1.0, 1.0).asin().to_degrees());
        let walks = world.project.rules.as_ref().and_then(|r| world.files.get(r)).is_some_and(|r| r.windows(13).any(|w| w == b"first_person("));
        let look = if walks { format!("ask(\"lapix.player.heading = ({}, {})\")", short(turn), short(tilt)) } else { format!("ask(\"lapix.objects['Camera'].look_at{}\")", three(world.target)) };
        let mut out = format!("{}: report {name}\nKept {} UTC, {} seconds after the game began\nPicture: {name}.png, {wide} x {high}", world.project.name, clock(), short(world.time as f32));
        if times > 1 { out += &format!(", {times} times as large as the game's own {} x {}", self.size[0], self.size[1]) }
        out += &format!("\n\nNOTE\n{}\n\nCAMERA\nat {}, looks along {}: turned {}, tilted {} degrees\nA playtest comes back here with:\n    set(\"Camera.place\", {})\n    {look}\n", if self.note.trim().is_empty() { "(none)" } else { self.note.trim() }, three(at), three(ahead), short(turn), short(tilt), three(at));
        out += "\nMARKS, with what is under them, the nearest first. Places in the picture are (from the left, from the top)\n";
        if self.marks.is_empty() { out += "(none)\n" }
        for (n, mark) in self.marks.iter().enumerate() {
            if mark.low == mark.high {
                out += &format!("{}. A point at {}", n + 1, place(mark.low));
                if let Some(first) = mark.found.iter().find(|s| s.part > 0.0) { out += &format!(", which meets {} at {}", called(world, first.id), three(first.place)) }
            } else {
                out += &format!("{}. A box from {} to {}", n + 1, place(mark.low), place(mark.high));
                // Somebody who draws a box around a thing means it, and not the floor behind it
                let area = (mark.high[0] - mark.low[0]) * (mark.high[1] - mark.low[1]) / (self.size[0] * self.size[1]) as f32;
                let whole: Vec<String> = mark.found.iter().filter(|s| all.iter().find(|a| a.id == s.id).is_none_or(|a| s.part * area > a.part * 0.85)).map(|s| called(world, s.id)).collect();
                if !whole.is_empty() { out += &format!(", around {}", whole.join(", ")) }
            }
            out += "\n";
            for one in &mark.found { out += &format!("    {}\n", about(world, one)) }
            if mark.found.is_empty() { out += "    nothing: only the background\n" }
        }
        out += "\nIN VIEW, the nearest first\n";
        for one in all.iter().take(MOST) { out += &format!("{}\n", about(world, one)) }
        if all.is_empty() { out += "(nothing)\n" }
        if all.len() > MOST { out += &format!("... and {} more\n", all.len() - MOST) }
        out + "\n\"Crate#2\" is the second of its name: lapix.objects[\"Crate\"][1] in the rules, get(\"Crate#2.place\") in a playtest.\n"
    }

    /// The picture of a report: the game's own with the marks on it, as a .png
    fn picture(&self) -> Result<(Vec<u8>, [usize; 2]), String> {
        let times = self.times();
        let mut sheet = Sheet::new(self.size[0] * times, self.size[1] * times);
        sheet.show(&self.shot, self.size, [0, 0], times as f32);
        self.draw_marks(&mut sheet, [0.0; 2], times as f32);
        let mut out = std::io::Cursor::new(vec![]);
        image::write_buffer_with_format(&mut out, &sheet.dots, sheet.wide as u32, sheet.high as u32, image::ColorType::Rgba8, image::ImageFormat::Png).map_err(|p| p.to_string())?;
        Ok((out.into_inner(), [sheet.wide, sheet.high]))
    }

    fn draw_marks(&self, sheet: &mut Sheet, [left, top]: [f32; 2], scale: f32) {
        let on = |p: [f32; 2]| [(left + p[0] * scale) as i32, (top + p[1] * scale) as i32];
        for (n, mark) in self.marks.iter().enumerate() { sheet.mark(on(mark.low), on(mark.high), &(n + 1).to_string()) }
        if let Some(from) = self.from {
            let (low, high) = self.corners(from);
            sheet.mark(on(low), on(high), "");
        }
    }

    /// The whole page
    fn draw(&self, kept: u32) -> Sheet {
        let times = self.times();
        let mut sheet = Sheet::new(self.size[0] * times, self.size[1] * times);
        let (scale, left) = (times as f32 * PART, (sheet.wide as f32 * (1.0 - PART) / 2.0) as i32);
        sheet.show(&self.shot, self.size, [left, 0], scale);
        self.draw_marks(&mut sheet, [left as f32, 0.0], scale);
        let (big, edge) = (sheet.big as i32, 8 * sheet.big as i32);
        let line = (sheet.high as i32 - (sheet.high as f32 * PART) as i32) / 5;
        let room = sheet.wide as i32 - 2 * edge;
        let mut y = (sheet.high as f32 * PART) as i32 + (line - ROWS as i32 * big) / 2;
        let says = match (&self.says[..], self.marks.last()) {
            ("", Some(Mark { found, .. })) if found.len() > 1 => format!("{}: {} things", self.marks.len(), found.len()),
            ("", Some(mark)) => format!("{}: {}", self.marks.len(), mark.found.first().map_or("nothing".into(), |s| with(|w| called(w, s.id)))),
            ("", None) if kept > 0 => format!("{kept} kept{}", if cfg!(target_arch = "wasm32") { ". Tab: all of them in one file" } else { "" }),
            (says, _) => says.into(),
        };
        sheet.write(&says, edge, y, if self.bad { BAD } else { MARK });
        // The last three lines of the note
        let mut lines = vec![String::new()];
        for c in format!("Note: {}_", self.note).chars() {
            let last = lines.last_mut().unwrap();
            last.push(c);
            if width(last) * big > room {
                let cut = last.rfind(' ').filter(|n| *n > 0).map_or(last.len() - c.len_utf8(), |n| n + 1);
                let rest = last.split_off(cut);
                lines.push(rest);
            }
        }
        for text in &lines[lines.len().saturating_sub(3)..] { y += line; sheet.write(text, edge, y, INK) }
        let bottom = sheet.high as i32 - line + (line - ROWS as i32 * big) / 2;
        sheet.write(HELP, edge, bottom, QUIET);
        sheet
    }
}

/// How many things of the view are told
const MOST: usize = 80;

// -- Drawing

/// How wide a letter is and its rows of dots, the highest of 16 bits on the left. Unknown ones are a question mark
fn letter(c: char) -> (i32, &'static [u8]) {
    let count = u32::from_le_bytes(LETTERS[4..8].try_into().unwrap()) as usize;
    let code = |n: usize| u16::from_le_bytes([LETTERS[8 + 2 * n], LETTERS[9 + 2 * n]]) as u32;
    let find = |wanted: u32| {
        let (mut low, mut high) = (0, count);
        while low < high { let half = (low + high) / 2; if code(half) < wanted { low = half + 1 } else { high = half } }
        (low < count && code(low) == wanted).then_some(low)
    };
    let n = find(c as u32).or(find('?' as u32)).unwrap_or(0);
    let dots = 8 + 3 * count + 2 * ROWS * n;
    (LETTERS[8 + 2 * count + n] as i32, &LETTERS[dots..dots + 2 * ROWS])
}

fn width(text: &str) -> i32 { text.chars().map(|c| letter(c).0).sum() }

struct Sheet {
    wide: usize,
    high: usize,
    /// How many dots one dot of a letter is wide
    big: usize,
    dots: Vec<u8>,
}

impl Sheet {
    fn new(wide: usize, high: usize) -> Sheet { Sheet { wide, high, big: (high / 360).max(1), dots: [22, 23, 27, 255].repeat(wide * high) } }

    fn fill(&mut self, x: i32, y: i32, wide: i32, high: i32, [r, g, b]: [u8; 3]) {
        let within = |from: i32, long: i32, all: usize| from.clamp(0, all as i32) as usize..(from + long).clamp(0, all as i32) as usize;
        for row in within(y, high, self.high) {
            for column in within(x, wide, self.wide) { self.dots[(row * self.wide + column) * 4..][..4].copy_from_slice(&[r, g, b, 255]) }
        }
    }

    /// A picture, enlarged
    fn show(&mut self, picture: &[u8], [wide, high]: [usize; 2], [left, top]: [i32; 2], scale: f32) {
        let (left, top) = (left as usize, top as usize);
        for y in 0..((high as f32 * scale) as usize).min(self.high - top) {
            let from = ((y as f32 / scale) as usize).min(high - 1) * wide;
            for x in 0..((wide as f32 * scale) as usize).min(self.wide - left) {
                let dot = (from + ((x as f32 / scale) as usize).min(wide - 1)) * 4;
                let to = ((top + y) * self.wide + left + x) * 4;
                self.dots[to..to + 3].copy_from_slice(&picture[dot..dot + 3]);
            }
        }
    }

    fn write(&mut self, text: &str, mut x: i32, y: i32, colour: [u8; 3]) {
        let big = self.big as i32;
        for c in text.chars() {
            let (wide, dots) = letter(c);
            for (row, bits) in dots.chunks(2).map(|b| u16::from_le_bytes([b[0], b[1]])).enumerate() {
                for n in (0..16).filter(|n| bits & 0x8000 >> n != 0) { self.fill(x + n * big, y + row as i32 * big, big, big, colour) }
            }
            x += wide * big;
        }
    }

    /// The edge of a box, or a cross that leaves its middle free. Dark beside it, so that it can be seen everywhere
    fn mark(&mut self, low: [i32; 2], high: [i32; 2], number: &str) {
        let big = self.big as i32;
        let lines: [[i32; 4]; 4] = if low == high {
            let ([x, y], half) = (low, big / 2);
            [[x - 9 * big, y - half, 6 * big, big], [x + 4 * big, y - half, 6 * big, big], [x - half, y - 9 * big, big, 6 * big], [x - half, y + 4 * big, big, 6 * big]]
        } else {
            let ([x, y], [w, h]) = (low, [high[0] - low[0], high[1] - low[1]]);
            [[x, y, w, big], [x, y + h - big, w, big], [x, y, big, h], [x + w - big, y, big, h]]
        };
        for [x, y, w, h] in lines { self.fill(x - big, y - big, w + 2 * big, h + 2 * big, [0; 3]) }
        for [x, y, w, h] in lines { self.fill(x, y, w, h, MARK) }
        if number.is_empty() { return }
        // Its number above, or below if there is no room
        let (w, h) = (width(number) * big + 4 * big, ROWS as i32 * big);
        let x = (if low == high { low[0] + 6 * big } else { low[0] }).min(self.wide as i32 - w).max(0);
        let above = low[1] - h - if low == high { 4 * big } else { big };
        let y = if above >= 0 { above } else { high[1] + 4 * big };
        self.fill(x, y, w, h, MARK);
        self.write(number, x + 2 * big, y, [0; 3]);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project::Project;

    fn world() -> World {
        let project = Project::read(br#"{"format": 1, "name": "Test", "size": [320, 240], "background": [0, 0, 0], "camera": {"at": [0, 0, 0], "target": [0, 0, 5], "far": 500},
            "reporter": {"key": 119}, "materials": [{"name": "a"}, {"name": "p", "flat": "panel"}],
            "things": [{"name": "Crate", "shape": "model", "file": "none.ply", "material": "a", "box": [10, 10, 10], "made": "game.py:7", "places": [{"at": [0, 0, 50]}, {"at": [30, 0, 60]}, {"at": [0, 0, 90]}]},
                       {"name": "Lamp", "shape": "light", "light": {"colour": [255, 255, 255], "reach": 50}, "places": [{"at": [-20, 10, 40]}]},
                       {"name": "Panel", "shape": "model", "material": "p", "places": [{"at": [-1, -1, 2], "scale": [0.5, 0.5, 1]}]}]}"#).unwrap();
        World::new(project, Default::default()).unwrap()
    }

    #[test]
    fn finds_what_is_marked() {
        let w = &mut world();
        let names = |w: &World, all: Vec<Seen>| all.iter().map(|s| called(w, s.id)).collect::<Vec<_>>();
        let found = at_point(w, [160.0, 120.0]);
        assert_eq!(names(w, found), ["Crate#1"]);
        let right = in_picture(w, Vec3::new(30.0, 0.0, 60.0)).unwrap();
        let found = at_point(w, right);
        assert!(about(w, &found[0]).starts_with("Crate#2: number 3, at (30, 0, 60), size (10, 10, 10), ") && about(w, &found[0]).ends_with("material a; made in game.py:7"), "{}", about(w, &found[0]));
        let lamp = in_picture(w, Vec3::new(-20.0, 10.0, 40.0)).unwrap();
        let found = at_point(w, [lamp[0] + 5.0, lamp[1]]);
        assert_eq!(names(w, found), ["Lamp"]);
        let panel = in_picture(w, Vec3::new(-1.0, -1.0, 2.0)).unwrap();
        let found = at_point(w, panel);
        assert_eq!(names(w, found), ["Panel"]);
        let found = in_box(w, [0.0; 2], [320.0, 240.0], [48, 36]);
        assert_eq!(names(w, found), ["Panel", "Crate#1", "Lamp", "Crate#2"]);                // The third crate is behind the first one
        assert!(at_point(w, [10.0, 10.0]).is_empty());
    }

    #[test]
    fn dates() {
        assert_eq!(date(0), "1970-01-01 00:00");
        assert_eq!(date(951_782_400 + 3600), "2000-02-29 01:00");
        assert_eq!(date(1_798_470_240), "2026-12-28 15:04");
    }

    #[test]
    fn draws_letters() {
        let mut sheet = Sheet::new(200, 100);
        sheet.write("\u{c5}?\u{4e00}", 0, 0, INK);
        assert!(letter('\u{4e00}') == letter('?') && letter('\u{c5}') != letter('?'));
        assert!(sheet.dots.chunks(4).filter(|d| d[..3] == INK).count() > 20);
        for help in [HELP, COLLECTS] { assert!(width(help) * 2 < 960 - 32, "{}", width(help) * 2) }
        sheet.mark([0, 0], [0, 0], "12");                                                       // At an edge
        sheet.mark([-9, 90], [500, 300], "1");
    }

    #[test]
    fn packs_files() {
        let made = zip(&[("a.txt".into(), b"123456789".to_vec())]);
        assert_eq!(made[14..18], 0xCBF43926u32.to_le_bytes());
        assert_eq!(made.len(), 30 + 5 + 9 + 46 + 5 + 22);
    }
}
