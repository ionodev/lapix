//! What "lapix run --debug" and the editor see of a running game, see lapix/debug.py. Only the program lapix-debug has it, never a finished game.
//! Lapix sends lines "NUMBER WORD WORD ..." with tabs between them, and gets a line of JSON with that number for each.
use crate::rules::{with, Rules};
use crate::world::{Value, World};
use serde_json::{json, Value as Json};
use std::io::{ErrorKind, Read, Write};
use std::net::TcpStream;
use std::time::Instant;

pub struct Debugger {
    line: Option<TcpStream>,
    waiting: Vec<u8>,
    pub paused: bool,
    steps: u32,
    ticks: u64,
    logging: bool,
    /// Since when pictures are counted, how many there were, and how many a second that was the last time
    pictures: (Instant, u32, u32),
}

impl Debugger {
    /// Connects to who started the game, on this computer only
    pub fn new() -> Debugger {
        let given = std::env::var("LAPIX_DEBUG").unwrap_or_default();                  // PORT:KEY
        std::env::remove_var("LAPIX_DEBUG");
        let line = given.split_once(':').and_then(|(port, key)| {
            let mut line = TcpStream::connect(("127.0.0.1", port.parse().ok()?)).ok()?;
            line.set_nodelay(true).ok()?;
            line.write_all(format!("{key}\n").as_bytes()).ok()?;
            line.set_nonblocking(true).ok()?;
            Some(line)
        });
        Debugger { line, waiting: vec![], paused: false, steps: 0, ticks: 0, logging: false, pictures: (Instant::now(), 0, 0) }
    }

    pub fn stands(&self) -> bool { self.paused && self.steps == 0 }

    /// Answers what was asked. Once for each picture
    pub fn listen(&mut self, rules: &mut Option<Box<dyn Rules>>) {
        self.pictures.1 += 1;
        let passed = self.pictures.0.elapsed().as_secs_f32();
        if passed >= 1.0 {
            self.pictures = (Instant::now(), 0, (self.pictures.1 as f32 / passed).round() as u32);
        }
        let mut part = [0; 4096];
        while let Some(line) = &mut self.line {
            match line.read(&mut part) {
                Ok(0) => return self.gone(),
                Ok(size) => self.waiting.extend_from_slice(&part[..size]),
                Err(p) if p.kind() == ErrorKind::WouldBlock => break,
                Err(p) if p.kind() == ErrorKind::Interrupted => {}
                Err(_) => return self.gone(),
            }
        }
        while let Some(end) = self.waiting.iter().position(|b| *b == b'\n') {
            let one: Vec<u8> = self.waiting.drain(..=end).collect();
            let text = String::from_utf8_lossy(&one[..end]).into_owned();
            let words: Vec<String> = text.split('\t').map(plain).collect();
            let answer = self.answer(&words, rules).unwrap_or_else(|problem| json!({"problem": problem}));
            let told = json!({"id": words[0].parse::<i64>().unwrap_or(0), "answer": answer}).to_string() + "\n";
            if self.tell(told.as_bytes()).is_err() { return self.gone() }
        }
    }

    fn tell(&mut self, told: &[u8]) -> std::io::Result<()> {
        let Some(line) = &mut self.line else { return Ok(()) };
        line.set_nonblocking(false)?;
        line.set_write_timeout(Some(std::time::Duration::from_secs(5)))?;
        line.write_all(told)?;
        line.set_nonblocking(true)
    }

    /// Nobody is there to go on
    fn gone(&mut self) {
        self.line = None;
        self.logging = false;
        self.pause(false);
    }

    fn pause(&mut self, on: bool) {
        if self.paused && !on {
            with(|w| { w.input.moved = [0.0; 2]; w.input.tapped.clear() });               // Meant for the debugger
        }
        (self.paused, self.steps) = (on, 0);
    }

    /// Whether the game may do its next tick
    pub fn allows(&mut self) -> bool {
        if self.stands() { return false }
        self.steps = self.steps.saturating_sub(1);
        self.ticks += 1;
        true
    }

    fn answer(&mut self, words: &[String], rules: &mut Option<Box<dyn Rules>>) -> Result<Json, String> {
        let word = |n: usize| words.get(n).map_or("", String::as_str);
        match word(1) {
            "state" => return Ok(self.state(rules)),
            "pause" => self.pause(true),
            "go" => self.pause(false),
            "step" => {
                self.pause(true);
                self.steps = word(2).parse().unwrap_or(1).clamp(1, 100_000);
            }
            "log" => self.logging = word(2) == "1",
            "set" => with(|w| set(w, &words[2..]))?,
            "python" => {
                let made = rules.as_mut().ok_or("the game has no rules")?.ask(word(2));
                return serde_json::from_str(&made).map_err(|p| p.to_string());
            }
            _ => return Err("unknown".into()),
        }
        Ok(true.into())
    }

    fn state(&mut self, rules: &mut Option<Box<dyn Rules>>) -> Json {
        let python: Json = rules.as_mut().and_then(|r| serde_json::from_str(&r.report(self.logging)).ok()).unwrap_or(Json::Null);
        with(|w| {
            let things: Vec<Json> = w.things.iter().map(|(id, thing)| {
                let round = |v: glam::Vec3| v.to_array().map(|n| (n as f64 * 1000.0).round() / 1000.0);
                let at = round(thing.at);
                let last = thing.values.keys().next_back().map_or(0, |n| n + 1).clamp(0, 26);
                let values: Vec<Json> = (0..last).map(|n| match thing.values.get(&n) {
                    Some(Value::Int(v)) => json!(v),
                    Some(Value::Float(v)) => json!(v),
                    Some(Value::Text(v)) => json!(v),
                    _ => json!(0),
                }).collect();
                let mut told = json!({"id": id, "name": w.name_of(thing), "type": 38, "place": at, "x": at[0], "y": at[1], "z": at[2], "turned": round(thing.turned),
                    "scale": round(thing.scale), "visible": thing.visible || thing.kind.is_none(), "values": values, "strings": [], "flags": []});
                if let Some(n) = thing.material { told["material"] = json!(w.project.materials[n].name) }
                if thing.frames.1 < f32::MAX { told["frame"] = json!(thing.frame.round()) }
                told
            }).collect();
            json!({"tick": self.ticks, "paused": self.stands(), "fps": self.pictures.2, "target": 60, "globals": [], "strings": [], "scores": [], "lives": [],
                "frame": {"index": 0, "name": w.project.name, "width": w.project.size[0], "height": w.project.size[1]},
                "timer": (w.time * 1000.0) as i64, "objects": things, "python": python})
        })
    }
}

/// Tabs and line ends inside a word
fn plain(text: &str) -> String {
    let (mut made, mut letters) = (String::new(), text.chars());
    while let Some(c) = letters.next() {
        made.push(if c != '\\' { c } else { match letters.next() { Some('n') => '\n', Some('t') => '\t', Some(c) => c, None => break } });
    }
    made
}

/// object ID FIELD INDEX VALUE
fn set(world: &mut World, words: &[String]) -> Result<(), String> {
    let [what, id, field, index, value] = words else { return Err("Lapix's games keep that in Python: change it with  py NAME = VALUE".into()) };
    if what != "object" { return Err("that can't be changed".into()) }
    let index: usize = index.parse().map_err(|_| "that can't be changed")?;
    let number: f64 = value.parse().unwrap_or(0.0);
    let thing = id.parse().ok().and_then(|id: i64| world.things.get_mut(&id)).ok_or("that object is gone")?;
    match (field.as_str(), index) {
        ("x", _) => thing.at.x = number as f32,
        ("y", _) => thing.at.y = number as f32,
        ("z", _) => thing.at.z = number as f32,
        ("turned", 0..3) => thing.turned[index] = number as f32,
        ("scale", 0..3) => thing.scale[index] = number as f32,
        ("visible", _) => thing.visible = number != 0.0,
        ("values", 0..26) => { thing.values.insert(index as i64, if number.fract() == 0.0 { Value::Int(number as i64) } else { Value::Float(number) }); }
        _ => return Err(format!("that object has no {field}")),
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn words_with_tabs() {
        assert_eq!(plain("two\\nlines\\tand \\\\"), "two\nlines\tand \\");
    }
}
