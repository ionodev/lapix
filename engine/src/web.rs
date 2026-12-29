//! In a browser: web/play.js fetches the files, starts Python (Pyodide) and calls start().
//! Values cross over as text, because JavaScript has only one kind of number: i5, f5.0, stext, n for nothing.
use crate::app::{App, Message};
use crate::project::{Files, Project};
use crate::rules::{give, with, Rules, LIBRARY};
use crate::world::{Value, World};
use wasm_bindgen::prelude::*;
use winit::platform::web::{EventLoopExtWebSys, WindowAttributesExtWebSys};

const SEPARATOR: char = '\x1e';

fn pack(value: &Value) -> String {
    match value {
        Value::Nothing => "n".into(),
        Value::Int(v) => format!("i{v}"),
        Value::Float(v) => format!("f{v}"),
        Value::Text(v) => format!("s{}", v.replace(['\0', SEPARATOR], "")),
    }
}

fn unpack(text: &str) -> Value {
    let rest = text.get(1..).unwrap_or("");
    match text.as_bytes().first() {
        Some(b'i') => rest.parse().map_or(Value::Nothing, Value::Int),
        Some(b'f') => rest.parse().map_or(Value::Nothing, Value::Float),
        Some(b's') => Value::Text(rest.into()),
        _ => Value::Nothing,
    }
}

/// What Python asks
#[wasm_bindgen]
pub fn access(text: &str) -> String {
    let values: Vec<Value> = text.split(SEPARATOR).map(unpack).collect();
    pack(&with(|world| world.access(&values)))
}

/// All moves of a tick, see World::move_all()
#[wasm_bindgen]
pub fn moves(orders: &[f64]) { with(|world| world.move_all(orders)); }

#[wasm_bindgen]
pub fn library() -> String { LIBRARY.into() }

/// How long the rules, the world and drawing took since the last time somebody asked
#[wasm_bindgen]
pub fn times() -> String { crate::app::times() }

/// The files that have to be fetched before start()
#[wasm_bindgen]
pub fn needs(game: &[u8]) -> Result<Vec<String>, String> { Project::read(game).map(|p| p.needs()) }

#[wasm_bindgen]
#[derive(Default)]
pub struct Bag(Files);

#[wasm_bindgen]
impl Bag {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Bag { Bag::default() }
    pub fn put(&mut self, name: String, data: Vec<u8>) { self.0.insert(name, data); }
}

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_name = lapixModel)]
    fn lapix_model(name: &str) -> Option<js_sys::Uint8Array>;
}

/// A model from the page, see web/play.js
pub fn model(name: &str) -> Option<Vec<u8>> { lapix_model(name).map(|data| data.to_vec()) }

/// A picture that the rules made while the game runs
#[wasm_bindgen]
pub fn keep(name: String, data: Vec<u8>) { with(|world| world.files.insert(name, data)); }

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_name = lapixDownload, catch)]
    fn lapix_download(name: &str, data: &[u8]) -> Result<(), JsValue>;
}

/// Offers a file to the player, see web/play.js
pub fn download(name: &str, data: &[u8]) -> Result<(), String> { lapix_download(name, data).map_err(|p| format!("{p:?}")) }

// The bug reports that wait to be downloaded together, see web/play.js
#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = lapixReports, js_name = next)]
    pub fn next_report() -> String;
    #[wasm_bindgen(js_namespace = lapixReports, js_name = waiting)]
    pub fn reports_waiting() -> u32;
    #[wasm_bindgen(js_namespace = lapixReports, js_name = given)]
    pub fn reports_given();
    #[wasm_bindgen(js_namespace = lapixReports, js_name = add, catch)]
    fn lapix_add(name: &str, text: &[u8], picture: &[u8]) -> Result<(), JsValue>;
    #[wasm_bindgen(js_namespace = lapixReports, js_name = all)]
    fn lapix_all() -> js_sys::Array;
}

pub fn add_report(name: &str, text: &[u8], picture: &[u8]) -> Result<(), String> { lapix_add(name, text, picture).map_err(|p| format!("{p:?}")) }

/// Their files: a name and what is in it
pub fn reports() -> Vec<(String, Vec<u8>)> {
    lapix_all().iter().map(|one| {
        let pair = js_sys::Array::from(&one);
        (pair.get(0).as_string().unwrap_or_default(), js_sys::Uint8Array::new(&pair.get(1)).to_vec())
    }).collect()
}

/// The world is there from now on, so that Python can start
#[wasm_bindgen]
pub fn prepare(game: &[u8], files: Bag) -> Result<(), String> {
    give(World::new(Project::read(game)?, files.0)?);
    Ok(())
}

struct Script(js_sys::Function);

impl Rules for Script {
    fn tick(&mut self) {
        if let Err(problem) = self.0.call0(&JsValue::NULL) {
            web_sys::console::error_1(&problem);
        }
    }
}

/// tick: calls the rules, or nothing
#[wasm_bindgen]
pub fn start(tick: Option<js_sys::Function>) -> Result<(), String> {
    console_error_panic_hook::set_once();
    let events = winit::event_loop::EventLoop::<Message>::with_user_event().build().map_err(|p| p.to_string())?;
    let rules = tick.map(|f| Box::new(Script(f)) as Box<dyn Rules>);
    let app = App::new(rules, events.create_proxy());
    events.spawn_app(app);
    Ok(())
}

/// Words on the page, when the game can't go on
pub fn tell(problem: &str) {
    web_sys::console::error_1(&problem.into());
    let Some(page) = web_sys::window().and_then(|w| w.document()) else { return };
    if let (Some(body), Ok(words)) = (page.body(), page.create_element("div")) {
        words.set_id("words");
        words.set_text_content(Some(&format!("The game can't start.\n{problem}")));
        let _ = body.append_child(&words);
    }
}

/// Whether the player did something that the browser counts as a yes to sounds. Escape, Shift and reloading don't
pub fn may_sound() -> bool {
    let of = |thing: &JsValue, name: &str| js_sys::Reflect::get(thing, &name.into()).ok().filter(|v| !v.is_undefined());
    let asked = of(&js_sys::global(), "navigator").and_then(|n| of(&n, "userActivation")).and_then(|a| of(&a, "hasBeenActive"));
    asked.and_then(|v| v.as_bool()).unwrap_or(true)            // Older browsers don't say
}

pub fn has_pointer() -> bool { web_sys::window().and_then(|w| w.document()).is_some_and(|d| d.pointer_lock_element().is_some()) }

pub fn into_page(wanted: winit::window::WindowAttributes) -> winit::window::WindowAttributes {
    let canvas = web_sys::window().and_then(|w| w.document()).and_then(|d| d.get_element_by_id("game")).and_then(|c| c.dyn_into::<web_sys::HtmlCanvasElement>().ok());
    wanted.with_canvas(canvas)
}
