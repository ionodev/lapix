use lapix::app::{App, Message};
use lapix::live::{read, rules, Live};
use lapix::project::Project;
use lapix::render::Renderer;
use lapix::reporter::Reporter;
use lapix::rules::{give, with, Rules};
use std::time::Instant;

/// A game without a window: everything happens as fast as it can
struct Hidden {
    renderer: Renderer,
    rules: Option<Box<dyn Rules>>,
    reporter: Option<Reporter>,
    live: Option<Live>,
}

impl Hidden {
    fn new() -> Result<Hidden, String> {
        // Nobody plays: saved games are only remembered, unless a playtest gives them a folder. See python/saves.py
        if std::env::var_os("LAPIX_SAVES").is_none() { std::env::set_var("LAPIX_SAVES", "none") }
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
        let adapter = pollster::block_on(instance.request_adapter(&wgpu::RequestAdapterOptions { power_preference: if std::env::var_os("LAPIX_FAST").is_some() { wgpu::PowerPreference::HighPerformance } else { wgpu::PowerPreference::LowPower }, ..Default::default() })).map_err(|p| p.to_string())?;
        println!("on {}", adapter.get_info().name);
        let (device, queue) = pollster::block_on(adapter.request_device(&Default::default())).map_err(|p| p.to_string())?;
        give(read()?);
        let renderer = with(|w| Renderer::new(device, queue, w))?;
        Ok(Hidden { renderer, rules: rules()?, reporter: with(|w| Reporter::new(w)), live: Live::new() })
    }

    fn tick(&mut self) {
        if self.reporter.as_ref().is_some_and(Reporter::stands) {
            self.draw();
            if let Some(reporter) = &mut self.reporter { reporter.draw(&mut self.renderer) }
            return;
        }
        if let Some(rules) = &mut self.rules { rules.tick() }
        with(|w| w.tick());
        if with(|w| w.screenshot.is_some()) {
            self.draw();
            self.renderer.keep_screenshot();
        }
    }

    fn draw(&mut self) {
        let mut encoder = self.renderer.device.create_command_encoder(&Default::default());
        with(|w| self.renderer.draw(&mut encoder, w));
        self.renderer.queue.submit([encoder.finish()]);
    }

    fn picture(&mut self, name: &str) -> Result<(), String> {
        self.draw();
        let (data, [wide, high]) = match self.reporter.as_ref().and_then(Reporter::picture) {
            Some(page) => page,
            None => (self.renderer.read_picture()?, with(|w| w.project.size)),
        };
        image::save_buffer(name, &data, wide, high, image::ColorType::Rgba8).map_err(|p| format!("{name}: {p}"))
    }

    /// One order from a playtest, see Player in lapix/play.py
    fn obey(&mut self, order: &serde_json::Value) -> Result<serde_json::Value, String> {
        let number = |name: &str| order[name].as_f64().unwrap_or(0.0);
        let text = |name: &str| order[name].as_str().unwrap_or("").to_string();
        match order["do"].as_str().unwrap_or("") {
            "tick" => for _ in 0..number("times") as u32 {
                self.tick();
                if with(|w| w.over) { return Ok("over".into()) }
            },
            "down" if self.reporter.as_mut().is_some_and(|r| r.takes(number("key") as i64, true, &text("typed"))) => {}
            "up" if self.reporter.as_mut().is_some_and(|r| r.takes(number("key") as i64, false, "")) => {}
            "down" => with(|w| {
                let key = number("key") as i64;
                if w.input.down.insert(key) { w.input.tapped.insert(key); }
                if w.listens && !text("typed").is_empty() { w.input.typed += &(text("typed") + "\n") }
            }),
            "up" => with(|w| { w.input.down.remove(&(number("key") as i64)); }),
            "pad" => with(|w| w.input.pads.change(number("pad") as usize, |pad| {
                let button = 1u32 << (number("button") as u32).min(31);
                if order["down"] == true { pad.down |= button } else { pad.down &= !button }
            })),
            "stick" => with(|w| w.input.pads.change(number("pad") as usize, |pad| {
                let at = (number("stick") as usize).min(5);
                pad.sticks[at] = number("x") as f32;
                if at < 4 { pad.sticks[at + 1] = number("y") as f32 }
            })),
            "unplug" => with(|w| w.input.pads.unplug(number("pad") as usize)),
            "pointer" => {
                let at = [number("x") as f32, number("y") as f32];
                with(|w| w.input.pointer = at);
                if let Some(reporter) = &mut self.reporter { reporter.pointer(at) }
            }
            "look" => with(|w| if w.caught { w.input.moved[0] += number("x"); w.input.moved[1] += number("y") }),
            "ask" => return Ok(self.rules.as_mut().ok_or("the game has no rules")?.ask(&text("code")).into()),
            "change" => return Ok(self.live.as_mut().ok_or("this game can't be changed")?.change(&mut self.rules, &mut self.renderer)?.into()),
            "picture" => self.picture(&text("path"))?,
            other => return Err(format!("unknown order {other}")),
        }
        Ok(serde_json::Value::Null)
    }
}

/// to: PORT:KEY of this computer, where somebody waits for the answers
fn drive(to: &str) -> Result<(), String> {
    use std::io::{BufRead, Write};
    let (port, key) = to.split_once(':').ok_or("--drive needs PORT:KEY")?;
    let mut answers = std::net::TcpStream::connect(("127.0.0.1", port.parse::<u16>().map_err(|p| p.to_string())?)).map_err(|p| p.to_string())?;
    let _ = answers.set_nodelay(true);
    writeln!(answers, "{key}").map_err(|p| p.to_string())?;
    let mut game = Hidden::new()?;
    let mut tell = |what: serde_json::Value| answers.write_all(format!("{what}\n").as_bytes()).map_err(|p| p.to_string());
    tell(serde_json::json!({"answer": "ready"}))?;
    for line in std::io::stdin().lock().lines() {
        let order = serde_json::from_str(&line.map_err(|p| p.to_string())?).map_err(|p| p.to_string())?;
        tell(match game.obey(&order) {
            Ok(answer) => serde_json::json!({"answer": answer}),
            Err(problem) => serde_json::json!({"problem": problem}),
        })?;
    }
    Ok(())
}

/// Each tick and its picture, waiting until the graphics card is done with it
fn speed(ticks: usize) -> Result<(), String> {
    let mut game = Hidden::new()?;
    for _ in 0..60 { game.tick() }
    let mut all: [Vec<f32>; 4] = Default::default();
    for _ in 0..ticks {
        let began = Instant::now();
        with(|w| w.remember());
        if let Some(rules) = &mut game.rules { rules.tick() }
        let after_rules = Instant::now();
        with(|w| w.tick());
        let after_world = Instant::now();
        game.draw();
        let drawn = Instant::now();
        game.renderer.device.poll(wgpu::PollType::wait_indefinitely()).map_err(|p| p.to_string())?;
        for (list, part) in all.iter_mut().zip([after_rules - began, after_world - after_rules, drawn - after_world, drawn.elapsed()]) { list.push(part.as_secs_f32() * 1000.0) }
    }
    println!("{} of {} things drawn", game.renderer.drawn, with(|w| w.things.len() - 1));
    for (name, times) in ["rules", "world", "telling the graphics card", "waiting for it"].iter().zip(&mut all) {
        times.sort_by(f32::total_cmp);
        println!("{name}: {:.2} ms usually, {:.2} ms for the slowest of a hundred, {:.2} ms at most", times[ticks / 2], times[ticks * 99 / 100], times[ticks - 1]);
    }
    println!("at 60 pictures a second there are 16.7 ms for all of it");
    Ok(())
}

fn pictures(out: &str, ticks: &[&str]) -> Result<(), String> {
    let mut ticks: Vec<u32> = ticks.iter().map(|t| t.parse().map_err(|_| format!("{t} is not a number of ticks"))).collect::<Result<_, _>>()?;
    ticks.sort();
    let began = Instant::now();
    let mut game = Hidden::new()?;
    println!("ready in {:.2} s", began.elapsed().as_secs_f32());
    let (mut done, began) = (0, Instant::now());
    for tick in ticks {
        while done < tick {
            game.tick();
            done += 1;
        }
        let name = format!("{out}_{tick}.png");
        game.picture(&name)?;
        println!("{name}: {} of {} things", game.renderer.drawn, with(|w| w.things.len() - 1));
    }
    if done > 0 { println!("{:.2} ms for each tick", began.elapsed().as_secs_f32() * 1000.0 / done as f32) }
    Ok(())
}

/// Looks for mistakes in the game's own shaders. Needs no graphics card
fn shaders() -> Result<(), String> {
    let project = Project::read(&std::fs::read("game.json").map_err(|p| format!("game.json: {p}"))?)?;
    let files = project.materials.iter().filter_map(|m| m.shader.clone()).filter_map(|name| std::fs::read(&name).ok().map(|data| (name, data))).collect();
    let found = lapix::own::mistakes(&project, &files);
    if found.is_empty() { Ok(()) } else { Err(found.join("\n")) }
}

fn play() -> Result<(), String> {
    give(read()?);
    let rules = rules()?;
    let events = winit::event_loop::EventLoop::<Message>::with_user_event().build().map_err(|p| p.to_string())?;
    let mut app = App::new(rules, events.create_proxy());
    events.run_app(&mut app).map_err(|p| p.to_string())?;
    app.problem.take().map_or(Ok(()), Err)
}

fn main() {
    env_logger::init();
    let mut words: Vec<String> = std::env::args().skip(1).collect();
    // A finished game that somebody opens: it lies beside its program
    if words.first().is_none_or(|w| w.starts_with('-')) {
        let beside = std::env::current_exe().ok().and_then(|p| p.parent().map(|p| p.to_path_buf())).filter(|p| p.join("game.json").is_file());
        if let Some(folder) = beside { words.insert(0, folder.to_string_lossy().into_owned()) }
    }
    let words: Vec<&str> = words.iter().map(String::as_str).collect();
    let here = std::env::current_dir().unwrap_or_default();
    let done = match words[..] {
        [folder, ..] => std::env::set_current_dir(folder).map_err(|p| format!("{folder}: {p}")).and_then(|_| match words[1..] {
            ["--drive", to] => drive(to),
            ["--speed", ref ticks @ ..] => speed(ticks.first().and_then(|t| t.parse().ok()).unwrap_or(600).max(1)),
            ["--shaders"] => shaders(),
            ["--pictures", out, ref ticks @ ..] => pictures(&here.join(out).to_string_lossy(), ticks),
            _ => play(),
        }),
        _ => Err("lapix FOLDER".into()),
    };
    if let Err(problem) = done {
        eprintln!("{problem}");
        std::process::exit(1);
    }
}
