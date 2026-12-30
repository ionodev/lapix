//! The window: keys, mouse and time go in, pictures come out.
use crate::render::Renderer;
use crate::reporter::Reporter;
use crate::rules::{with, Rules};
use crate::sound::Sounds;
use crate::world::TICK;
use std::sync::Arc;
use winit::application::ApplicationHandler;
use winit::event::{DeviceEvent, DeviceId, ElementState, MouseButton, MouseScrollDelta, WindowEvent};
use winit::event_loop::{ActiveEventLoop, ControlFlow};
use winit::keyboard::{KeyCode, PhysicalKey};
use winit::window::{CursorGrabMode, Fullscreen, Window, WindowId};

#[cfg(not(target_arch = "wasm32"))]
use std::time::Instant;
#[cfg(target_arch = "wasm32")]
use web_time::Instant;

/// What draws into the window. In a browser it takes a moment until it is there
pub struct Stage {
    surface: wgpu::Surface<'static>,
    config: wgpu::SurfaceConfiguration,
    pub renderer: Renderer,
}

impl Stage {
    pub async fn new(window: Arc<Window>) -> Result<Stage, String> {
        #[cfg(not(target_arch = "wasm32"))]
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
        // Some browsers offer WebGPU and then have no graphics card for it. This asks first, and takes WebGL if so
        #[cfg(target_arch = "wasm32")]
        let instance = wgpu::util::new_instance_with_webgpu_detection(wgpu::InstanceDescriptor::new_without_display_handle()).await;
        let surface = instance.create_surface(window.clone()).map_err(|p| p.to_string())?;
        let options = wgpu::RequestAdapterOptions { compatible_surface: Some(&surface), power_preference: wgpu::PowerPreference::HighPerformance, ..Default::default() };
        let adapter = instance.request_adapter(&options).await.map_err(|p| format!("there is no graphics card that can be used: {p}"))?;
        let limits = if cfg!(target_arch = "wasm32") { wgpu::Limits::downlevel_webgl2_defaults().using_resolution(adapter.limits()) } else { wgpu::Limits::default() };
        let (device, queue) = adapter.request_device(&wgpu::DeviceDescriptor { required_limits: limits, ..Default::default() }).await.map_err(|p| p.to_string())?;
        log::info!("drawing with {} ({:?})", adapter.get_info().name, adapter.get_info().backend);
        let size = window.inner_size();
        let mut config = surface.get_default_config(&adapter, size.width.max(1), size.height.max(1)).ok_or("the window can't be drawn into")?;
        config.format = config.format.remove_srgb_suffix();                 // Colours are kept as they are
        config.present_mode = wgpu::PresentMode::AutoVsync;
        surface.configure(&device, &config);
        crate::render::try_shaders(&device).await;
        let renderer = with(|world| Renderer::new(device, queue, world))?;
        Ok(Stage { surface, config, renderer })
    }

    fn resize(&mut self, wide: u32, high: u32) {
        (self.config.width, self.config.height) = (wide.max(1), high.max(1));
        self.surface.configure(&self.renderer.device, &self.config);
    }

    fn draw(&mut self, reporter: &mut Option<Reporter>) {
        let mut encoder = self.renderer.device.create_command_encoder(&Default::default());
        if !reporter.as_ref().is_some_and(Reporter::is_open) { with(|world| self.renderer.draw(&mut encoder, world)) }
        let picture = match self.surface.get_current_texture() {
            wgpu::CurrentSurfaceTexture::Success(t) | wgpu::CurrentSurfaceTexture::Suboptimal(t) => Some(t),
            wgpu::CurrentSurfaceTexture::Outdated | wgpu::CurrentSurfaceTexture::Lost => { self.surface.configure(&self.renderer.device, &self.config); None }
            _ => None,
        };
        if let Some(picture) = &picture {
            let view = picture.texture.create_view(&Default::default());
            self.renderer.show(&mut encoder, &view, self.config.format, [self.config.width, self.config.height], with(|world| world.crt));
        }
        self.renderer.queue.submit([encoder.finish()]);
        if let Some(picture) = picture {
            self.renderer.queue.present(picture);
        }
        if let Some(reporter) = reporter { reporter.draw(&mut self.renderer) }
        #[cfg(not(target_arch = "wasm32"))]
        self.renderer.keep_screenshot();
    }
}

pub enum Message {
    Ready(Box<Stage>),
    Failed(String),
}

pub struct App {
    pub rules: Option<Box<dyn Rules>>,
    pub proxy: winit::event_loop::EventLoopProxy<Message>,
    window: Option<Arc<Window>>,
    stage: Option<Stage>,
    last: Option<Instant>,
    /// Time that no tick has used yet, in seconds
    left: f32,
    rhythm: Rhythm,
    catching: Catching,
    caught: bool,
    full: bool,
    shown: bool,
    ctrl: bool,
    pads: crate::pads::Listener,
    /// Another window is in front
    away: bool,
    sounds: Sounds,
    /// Whether the player pressed anything yet
    touched: bool,
    pub problem: Option<String>,
    reporter: Option<Reporter>,
    /// In a browser: how many pictures the game still waits for the mouse, after the reporter was closed
    regains: u32,
    #[cfg(not(target_arch = "wasm32"))]
    live: Option<crate::live::Live>,
    #[cfg(feature = "debugger")]
    debugger: crate::debugger::Debugger,
}

thread_local! {
    /// How often and how many milliseconds: the rules, the world, drawing. A test or a curious player asks for them, in a browser with askTimes()
    static TIMES: std::cell::Cell<[(u32, f32); 4]> = const { std::cell::Cell::new([(0, 0.0); 4]) };
}

fn count(which: usize, long: std::time::Duration) {
    TIMES.with(|t| {
        let mut all = t.get();
        all[which].0 += 1;
        all[which].1 += long.as_secs_f32() * 1000.0;
        t.set(all);
    });
}

/// What happened since somebody asked: "rules 120 480.5 ..."
pub fn times() -> String {
    let all = TIMES.with(|t| t.replace([(0, 0.0); 4]));
    ["rules", "world", "drawing"].iter().zip(&all[1..]).map(|(name, (often, long))| format!("{name} {often} {long:.1} ")).collect()
}

/// How fast the screen is, and how many of its pictures the game draws
#[derive(Default)]
struct Rhythm {
    times: Vec<f32>,
    next: usize,
    /// Seconds from one picture of the screen to the next
    period: f32,
    owed: f32,
    since: u32,
    /// How many pictures a second at most, and when the last one was drawn
    most: f32,
    drawn: Option<Instant>,
}

impl Rhythm {
    /// The time that really passed on the screen: a whole number of its pictures, whenever the computer got around to tell
    fn even(&mut self, passed: f32) -> f32 {
        if passed > 0.002 && passed < 0.1 {
            if self.times.len() < 90 { self.times.push(passed) } else { self.times[self.next % 90] = passed }
            self.next += 1;
            if self.next % 30 == 0 || self.period == 0.0 {
                let mut sorted = self.times.clone();
                sorted.sort_by(f32::total_cmp);
                let usual = sorted[sorted.len() / 2];
                let near: Vec<f32> = sorted.into_iter().filter(|t| (t / usual - 1.0).abs() < 0.5).collect();
                self.period = near.iter().sum::<f32>() / near.len() as f32;
            }
        }
        let count = if self.period > 0.0 { (passed / self.period).round() } else { 0.0 };
        self.since += (count as u32).max(1);
        if count >= 1.0 && passed < 0.1 && (passed / self.period - count).abs() < 0.35 {
            // What this leaves out or adds is paid back little by little, so that the game is never too fast or too slow
            self.owed += passed - count * self.period;
            let back = self.owed * 0.05;
            self.owed -= back;
            count * self.period + back
        } else {
            passed
        }
    }

    /// In a browser: at a fast screen every second or third picture, always the same. An even rhythm looks better than more pictures.
    /// Elsewhere the graphics card waits for the screen by itself
    fn wants_picture(&mut self) -> bool {
        if self.most > 0.0 {
            let (each, now) = (1.0 / self.most, Instant::now());
            let passed = self.drawn.map_or(each, |last| (now - last).as_secs_f32());
            if passed < each - 0.001 {
                #[cfg(not(target_arch = "wasm32"))]             // Nothing else would make it wait
                std::thread::sleep(std::time::Duration::from_secs_f32((each - passed).min(0.004)));
                return false
            }
            self.drawn = Some(now);
        }
        if !cfg!(target_arch = "wasm32") || self.period == 0.0 { return true }
        let each = ((1.0 / self.period + 2.0) / 60.0).floor().max(1.0) as u32;
        if self.since < each { return false }
        self.since = 0;
        true
    }
}

/// After one late picture two ticks are due. If only one fits into the time of a picture, doing both makes the next picture late as well, and so on
/// for seconds. Then it is better to leave one out. At most three in a second, so that the game never gets slow
struct Catching {
    /// How long a tick and drawing usually take, in seconds
    tick: f32,
    draw: f32,
    allowed: f32,
}

impl Default for Catching {
    fn default() -> Catching { Catching { tick: 0.0, draw: 0.0, allowed: 3.0 } }
}

impl Catching {
    fn learn(old: &mut f32, long: f32) { *old += (long.min(0.05) - *old) * 0.05 }

    /// Whether to leave out the next tick of this picture. period: how long the screen shows a picture
    fn leaves_out(&mut self, period: f32) -> bool {
        let fits = |ticks: f32| ticks * self.tick + self.draw < period * 0.8;
        if period < TICK * 0.9 || fits(2.0) || !fits(1.0) || self.allowed < 1.0 { return false }
        self.allowed -= 1.0;
        true
    }
}

impl App {
    pub fn new(rules: Option<Box<dyn Rules>>, proxy: winit::event_loop::EventLoopProxy<Message>) -> App {
        App {
            #[cfg(feature = "debugger")]
            debugger: crate::debugger::Debugger::new(),
            #[cfg(not(target_arch = "wasm32"))]
            live: crate::live::Live::new(),
            rules, proxy, window: None, stage: None, last: None, left: 0.0, rhythm: Rhythm::default(), catching: Catching::default(), caught: false, full: false, shown: true, ctrl: false, pads: Default::default(), away: false, sounds: with(|w| Sounds::new(w)), touched: false, problem: None, reporter: with(|w| Reporter::new(w)), regains: 0,
        }
    }

    /// Whether the game waits for the bug reporter
    fn waits(&self) -> bool { self.regains > 0 || self.reporter.as_ref().is_some_and(Reporter::stands) }

    /// A key or a button for the bug reporter. Gives whether it was one
    fn reports(&mut self, key: i64, down: bool, typed: &str) -> bool {
        let Some(reporter) = &mut self.reporter else { return false };
        let before = reporter.stands();
        let taken = reporter.takes(key, down, typed);
        // The game gets the mouse back before it goes on. Otherwise it would think that the player let go of it, and open its menu
        #[cfg(target_arch = "wasm32")]
        if let (true, false, true, Some(window)) = (before, reporter.stands(), with(|w| w.caught), &self.window) {
            let _ = window.set_cursor_grab(CursorGrabMode::Locked);
            self.regains = 60;
        }
        let _ = before;
        taken
    }

    /// As many ticks as time has passed. After a long pause the game doesn't try to catch up.
    /// Gives whether it is time for a new picture
    fn tick(&mut self) -> bool {
        let now = Instant::now();
        let passed = self.rhythm.even(self.last.replace(now).map_or(TICK, |last| (now - last).as_secs_f32()));
        self.left = (self.left + passed).min(TICK * 5.0);
        with(|world| self.pads.listen(&mut world.input.pads, self.away));
        #[cfg(feature = "debugger")]
        {
            self.debugger.listen(&mut self.rules);
            if with(|w| std::mem::take(&mut w.wants_pause)) { self.debugger.paused = true }
        }
        #[cfg(target_arch = "wasm32")]
        { self.regains = if crate::web::has_pointer() { 0 } else { self.regains.saturating_sub(1) } }
        #[cfg(not(target_arch = "wasm32"))]
        if let (Some(live), Some(stage)) = (&mut self.live, &mut self.stage) {
            if live.is_due() {
                match live.change(&mut self.rules, &mut stage.renderer) {
                    Ok(true) => (self.sounds, self.reporter) = (with(|w| Sounds::new(w)), with(|w| Reporter::new(w))),
                    Ok(false) => {}
                    Err(problem) => eprintln!("lapix: the change isn't in the game: {problem}"),
                }
                self.last = None;                               // It took time that no tick has to catch up with
            }
        }
        let waits = self.waits();
        let mut done = false;
        while self.left >= TICK - 1e-5 {
            self.left = (self.left - TICK).max(0.0);
            if waits || done && self.catching.leaves_out(self.rhythm.period) { continue }
            done = true;
            self.catching.allowed = (self.catching.allowed + 0.05).min(3.0);
            #[cfg(feature = "debugger")]
            if !self.debugger.allows() { continue }
            let began = Instant::now();
            with(|world| world.remember());
            if let Some(rules) = &mut self.rules { rules.tick() }
            let ruled = Instant::now();
            with(|world| world.tick());
            count(1, ruled - began);
            count(2, ruled.elapsed());
            Catching::learn(&mut self.catching.tick, began.elapsed().as_secs_f32());
        }
        // Browsers only allow sounds after the player did something
        #[cfg(target_arch = "wasm32")]
        let allowed = self.touched && crate::web::may_sound();
        #[cfg(not(target_arch = "wasm32"))]
        let allowed = true;
        if allowed {
            #[cfg(feature = "debugger")]
            let still = self.debugger.stands();
            #[cfg(not(feature = "debugger"))]
            let still = false;
            with(|world| self.sounds.tick(world, still || waits));
        }
        // The picture shows the moment between two ticks that fits its time, so that everything moves evenly on every screen
        with(|world| world.part = if waits { 1.0 } else { (self.left / TICK).clamp(0.0, 1.0) });
        self.rhythm.most = with(|world| world.frame_rate);
        self.rhythm.wants_picture()
    }

    /// The window becomes what the rules want
    fn obey(&mut self, target: &ActiveEventLoop) {
        let vsync = with(|w| w.vsync);
        if let Some(stage) = &mut self.stage {
            let mode = if vsync { wgpu::PresentMode::AutoVsync } else { wgpu::PresentMode::AutoNoVsync };
            if stage.config.present_mode != mode {
                stage.config.present_mode = mode;
                stage.surface.configure(&stage.renderer.device, &stage.config);
            }
        }
        let Some(window) = &self.window else { return };
        let (caught, full, shown, over) = with(|w| (w.caught, w.fullscreen, w.pointer_shown && !w.caught, w.over));
        #[cfg(feature = "debugger")]
        let (caught, shown) = (caught && !self.debugger.stands(), shown || self.debugger.stands());        // Somebody wants to use the editor
        let reports = self.reporter.as_ref().is_some_and(Reporter::stands);
        let (caught, shown) = (caught && !reports, shown || reports);
        if over { target.exit() }
        #[cfg(target_arch = "wasm32")]
        {
            let locked = crate::web::has_pointer();
            with(|w| w.locked = Some(locked));
            if locked && !caught { let _ = window.set_cursor_grab(CursorGrabMode::None); }
            self.caught = locked;
        }
        #[cfg(not(target_arch = "wasm32"))]
        if caught != self.caught {
            let done = if caught { window.set_cursor_grab(CursorGrabMode::Locked).or_else(|_| window.set_cursor_grab(CursorGrabMode::Confined)) } else { window.set_cursor_grab(CursorGrabMode::None) };
            if done.is_ok() || !caught { self.caught = caught }
        }
        if shown != self.shown {
            window.set_cursor_visible(shown);
            self.shown = shown;
        }
        if full != self.full {
            window.set_fullscreen(full.then_some(Fullscreen::Borderless(None)));
            self.full = full;
        }
    }
}

impl ApplicationHandler<Message> for App {
    fn resumed(&mut self, target: &ActiveEventLoop) {
        if self.window.is_some() { return }
        let (name, size) = with(|w| (w.project.name.clone(), w.project.window.unwrap_or(w.project.size)));
        #[allow(unused_mut)]
        let mut wanted = Window::default_attributes().with_title(name).with_inner_size(winit::dpi::LogicalSize::new(size[0], size[1]));
        let (is, icon) = with(|w| (w.project.window_is.clone(), w.project.icon.as_ref().and_then(|file| crate::world::World::read_file(&w.files, file))));
        let is = |what: &str| is.iter().any(|one| one == what);
        wanted = wanted.with_resizable(!is("fixed")).with_maximized(is("maximized")).with_decorations(!is("bare"));
        #[cfg(not(target_arch = "wasm32"))]
        if let Some(Ok(picture)) = icon.map(|data| image::load_from_memory(&data)) {
            let picture = picture.to_rgba8();
            let (wide, high) = picture.dimensions();
            wanted = wanted.with_window_icon(winit::window::Icon::from_rgba(picture.into_raw(), wide, high).ok());
        }
        #[cfg(target_arch = "wasm32")]
        let _ = icon;
        #[cfg(target_arch = "wasm32")]
        {
            wanted.inner_size = None;                       // As large as the page
            wanted = crate::web::into_page(wanted);
        }
        let window = match target.create_window(wanted) {
            Ok(window) => Arc::new(window),
            Err(problem) => { self.problem = Some(format!("no window: {problem}")); return target.exit() }
        };
        self.window = Some(window.clone());
        let proxy = self.proxy.clone();
        let made = async move {
            let _ = proxy.send_event(match Stage::new(window).await {
                Ok(stage) => Message::Ready(Box::new(stage)),
                Err(problem) => Message::Failed(problem),
            });
        };
        #[cfg(not(target_arch = "wasm32"))]
        pollster::block_on(made);
        #[cfg(target_arch = "wasm32")]
        wasm_bindgen_futures::spawn_local(made);
    }

    fn user_event(&mut self, target: &ActiveEventLoop, message: Message) {
        match message {
            Message::Ready(stage) => {
                self.stage = Some(*stage);
                // Each picture asks for the next one. A browser would otherwise ask for events without a pause, and use a whole processor for it
                target.set_control_flow(if cfg!(target_arch = "wasm32") { ControlFlow::Wait } else { ControlFlow::Poll });
                if let Some(window) = &self.window { window.request_redraw() }
            }
            Message::Failed(problem) => {
                #[cfg(target_arch = "wasm32")]
                crate::web::tell(&problem);
                self.problem = Some(problem);
                target.exit()
            }
        }
    }

    fn device_event(&mut self, _: &ActiveEventLoop, _: DeviceId, event: DeviceEvent) {
        if let (DeviceEvent::MouseMotion { delta: (x, y) }, true) = (event, self.caught) {
            with(|w| { w.input.moved[0] += x; w.input.moved[1] += y });
        }
    }

    fn window_event(&mut self, target: &ActiveEventLoop, _: WindowId, event: WindowEvent) {
        match event {
            WindowEvent::CloseRequested => if with(|w| { w.close_asked = true; !w.asks_close || w.over }) { target.exit() },
            WindowEvent::DroppedFile(path) => with(|w| w.dropped.push(path.to_string_lossy().into_owned())),
            WindowEvent::Resized(size) => if let Some(stage) = &mut self.stage { stage.resize(size.width, size.height) },
            WindowEvent::Focused(front) => {
                self.away = !front;
                if !front {
                    if let Some(reporter) = &mut self.reporter { reporter.forget() }
                    with(|w| w.input.down.clear())
                }
            }
            WindowEvent::CursorMoved { position, .. } => {
                let Some(window) = &self.window else { return };
                let size = window.inner_size();
                let at = with(|w| {
                    let [wide, high] = w.project.size.map(|v| v as f32);
                    let scale = (size.width as f32 / wide).min(size.height as f32 / high);
                    let at = [(position.x as f32 - (size.width as f32 - wide * scale) / 2.0) / scale, (position.y as f32 - (size.height as f32 - high * scale) / 2.0) / scale];
                    w.input.pointer = w.on_glass(at);
                    at
                });
                if let Some(reporter) = &mut self.reporter { reporter.pointer(at) }
            }
            WindowEvent::MouseInput { state, button, .. } => {
                self.touched = true;
                let key = match button { MouseButton::Left => 1, MouseButton::Right => 2, MouseButton::Middle => 4, _ => return };
                if self.reports(key, state == ElementState::Pressed, "") { return }
                with(|w| if state == ElementState::Pressed { w.input.down.insert(key); w.input.tapped.insert(key); } else { w.input.down.remove(&key); });
                #[cfg(target_arch = "wasm32")]
                if let (ElementState::Pressed, true, Some(window)) = (state, with(|w| w.caught) && !self.caught, &self.window) {
                    let _ = window.set_cursor_grab(CursorGrabMode::Locked);
                }
            }
            WindowEvent::MouseWheel { delta, .. } => {
                let up = match delta { MouseScrollDelta::LineDelta(_, y) => y, MouseScrollDelta::PixelDelta(p) => p.y as f32 };
                with(|w| if w.listens && up != 0.0 { w.input.typed += if up > 0.0 { "wheel up\n" } else { "wheel down\n" } });
            }
            WindowEvent::ModifiersChanged(now) => self.ctrl = now.state().control_key() || now.state().super_key(),
            WindowEvent::KeyboardInput { event, .. } => {
                let down = event.state == ElementState::Pressed;
                if self.reporter.is_some() {                                         // Also letters of keys that have no name of their own
                    let code = match event.physical_key { PhysicalKey::Code(code) => Some(code), _ => None };
                    let typed = code.and_then(name_of).map(String::from).or_else(|| event.text.as_ref().filter(|t| !self.ctrl && t.chars().all(|c| !c.is_control())).map(|t| format!("={t}")));
                    if self.reports(code.and_then(number_of).unwrap_or(0), down, &typed.unwrap_or_default()) { return }
                }
                let PhysicalKey::Code(code) = event.physical_key else { return };
                self.touched = true;
                with(|w| {
                    if let Some(key) = number_of(code) {
                        if down {
                            if w.input.down.insert(key) { w.input.tapped.insert(key); }
                        } else {
                            w.input.down.remove(&key);
                        }
                    }
                    if down && w.listens && self.ctrl {                 // Whatever the key for that is on this computer
                        if let Some(name) = match code { KeyCode::KeyA => Some("ctrl a"), KeyCode::KeyC => Some("ctrl c"), KeyCode::KeyV => Some("ctrl v"), KeyCode::KeyX => Some("ctrl x"), _ => None } {
                            w.input.typed += name;
                            w.input.typed.push('\n');
                            return
                        }
                    }
                    if !down || !w.listens || code == KeyCode::Backquote { return }     // The key left of 1 opens consoles: its sign isn't wanted
                    if let Some(name) = name_of(code) {
                        w.input.typed += name;
                        w.input.typed.push('\n');
                    } else if let Some(text) = event.text.as_ref().filter(|t| !self.ctrl && t.chars().all(|c| !c.is_control())) {
                        w.input.typed += &format!("={text}\n");
                    }
                });
            }
            WindowEvent::RedrawRequested => {
                if self.stage.is_none() { return }
                let wanted = self.tick();
                self.obey(target);
                if let (Some(stage), true) = (&mut self.stage, wanted) {
                    let began = Instant::now();
                    stage.draw(&mut self.reporter);
                    count(3, began.elapsed());
                    Catching::learn(&mut self.catching.draw, began.elapsed().as_secs_f32());
                }
                if let Some(window) = &self.window { window.request_redraw() }
            }
            _ => {}
        }
    }
}

/// What typing tells the rules for keys without a letter
fn name_of(code: KeyCode) -> Option<&'static str> {
    Some(match code {
        KeyCode::Backspace => "backspace",
        KeyCode::Delete => "delete",
        KeyCode::Enter | KeyCode::NumpadEnter => "enter",
        KeyCode::Tab => "tab",
        KeyCode::Escape => "escape",
        KeyCode::ArrowLeft => "left",
        KeyCode::ArrowRight => "right",
        KeyCode::ArrowUp => "up",
        KeyCode::ArrowDown => "down",
        KeyCode::Home => "home",
        KeyCode::End => "end",
        KeyCode::PageUp => "page up",
        KeyCode::PageDown => "page down",
        _ => return None,
    })
}

/// The number of a key, as Windows counts them and engine/python/rules.py knows them
fn number_of(code: KeyCode) -> Option<i64> {
    let name = format!("{code:?}");
    if let Some(letter) = name.strip_prefix("Key").or(name.strip_prefix("Digit")) {
        return letter.bytes().next().map(|b| b as i64);
    }
    if let Some(n) = name.strip_prefix('F').and_then(|n| n.parse::<i64>().ok()).filter(|n| *n <= 12) {
        return Some(0x6F + n);
    }
    Some(match code {
        KeyCode::ArrowLeft => 0x25,
        KeyCode::ArrowUp => 0x26,
        KeyCode::ArrowRight => 0x27,
        KeyCode::ArrowDown => 0x28,
        KeyCode::Space => 0x20,
        KeyCode::Enter | KeyCode::NumpadEnter => 0x0D,
        KeyCode::Escape => 0x1B,
        KeyCode::Tab => 0x09,
        KeyCode::Backspace => 0x08,
        KeyCode::ShiftLeft | KeyCode::ShiftRight => 0x10,
        KeyCode::ControlLeft | KeyCode::ControlRight => 0x11,
        KeyCode::AltLeft => 0x12,
        KeyCode::Delete => 0x2E,
        KeyCode::Insert => 0x2D,
        KeyCode::Backquote => 0xC0,
        KeyCode::Home => 0x24,
        KeyCode::End => 0x23,
        KeyCode::PageUp => 0x21,
        KeyCode::PageDown => 0x22,
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn finds_the_screens_rhythm() {
        let mut r = Rhythm::default();
        let late = [0.0, 0.0012, -0.0009, 0.0004, -0.001];                     // Nobody is told exactly on time
        let (mut sum, mut real) = (0.0, 0.0);
        for n in 0..600 {
            let passed = 1.0 / 144.0 + late[n % 5] - late[(n + 4) % 5];
            let even = r.even(passed);
            if n > 100 {
                assert!((even * 144.0 - 1.0).abs() < 0.03, "{even}");
                (sum, real) = (sum + even, real + passed);
            }
        }
        assert!((sum / real - 1.0).abs() < 0.005, "{sum} {real}");
        assert_eq!(r.even(0.5), 0.5);
    }

    #[test]
    fn doesnt_stumble_on_after_a_late_picture() {
        let period = 1.0 / 60.0;
        let mut busy = Catching { tick: 0.006, draw: 0.005, allowed: 3.0 };
        assert_eq!((0..5).filter(|_| busy.leaves_out(period)).count(), 3);              // Then it has to wait until it may again
        for (tick, draw, period) in [(0.002, 0.004, period), (0.015, 0.005, period), (0.006, 0.005, 1.0 / 144.0)] {
            assert!(!Catching { tick, draw, allowed: 3.0 }.leaves_out(period));         // Both fit, not even one does, or the screen is fast
        }
    }
}
