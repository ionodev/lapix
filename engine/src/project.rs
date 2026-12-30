//! The project file, game.json: what a game consists of, in our own terms.
use serde::Deserialize;
use std::collections::HashMap;

pub const FORMAT: u32 = 1;

#[derive(Deserialize, Clone)]
pub struct Project {
    pub format: u32,
    pub name: String,
    /// Of the picture, which is enlarged to fill the window
    pub size: [u32; 2],
    #[serde(default)]
    pub window: Option<[u32; 2]>,
    /// How the window is: "fixed" size, "maximized", "bare" without a title bar, and the file of its picture
    #[serde(default)]
    pub window_is: Vec<String>,
    #[serde(default)]
    pub icon: Option<String>,
    /// "ps1", or "plain": every dot is lit by itself
    #[serde(default = "ps1")]
    pub look: String,
    /// 4: smooth edges, in the plain look
    #[serde(default)]
    pub smooth: u32,
    pub background: [f32; 3],
    #[serde(default = "grey")]
    pub ambient: [f32; 3],
    /// Where the fog begins and where it is full
    #[serde(default)]
    pub fog: Option<[f32; 2]>,
    pub camera: Camera,
    #[serde(default)]
    pub sky: Option<String>,
    #[serde(default)]
    pub materials: Vec<Material>,
    #[serde(default)]
    pub things: Vec<Thing>,
    #[serde(default)]
    pub sounds: Vec<Sound>,
    /// Lamps that show on wet ground
    #[serde(default)]
    pub mirror: Option<crate::mirror::Mirror>,
    /// Things that fall and push each other
    #[serde(default)]
    pub physics: Option<Physics>,
    /// What the first level is called. All above belongs to it
    #[serde(default)]
    pub level: String,
    /// The other levels
    #[serde(default)]
    pub levels: Vec<Level>,
    /// The file with the rules in Python
    #[serde(default)]
    pub rules: Option<String>,
    /// The key that opens the bug reporter, see reporter.rs. Finished games have none unless they ask for it
    #[serde(default)]
    pub reporter: Option<Reports>,
    /// Other files that the rules read
    #[serde(default)]
    pub files: Vec<String>,
}

/// What a level has of its own, besides its things. See Project for what each of it means
#[derive(Deserialize, Clone)]
pub struct Level {
    pub name: String,
    pub background: [f32; 3],
    #[serde(default = "grey")]
    pub ambient: [f32; 3],
    #[serde(default)]
    pub fog: Option<[f32; 2]>,
    pub camera: Camera,
    #[serde(default)]
    pub sky: Option<String>,
    #[serde(default)]
    pub mirror: Option<crate::mirror::Mirror>,
    #[serde(default)]
    pub physics: Option<Physics>,
}

#[derive(Deserialize, Clone)]
pub struct Camera {
    pub at: [f32; 3],
    pub target: [f32; 3],
    /// From the top of the picture to its bottom, in degrees
    #[serde(default = "view")]
    pub view: f32,
    pub far: f32,
}

/// A lamp. It shines where its thing looks: along z, turned
#[derive(Deserialize, Clone)]
pub struct Light {
    pub colour: [f32; 3],
    pub reach: f32,
    /// How wide its light opens, in degrees. 0 shines all around
    #[serde(default)]
    pub cone: f32,
    /// Everything gets it from the same direction, wherever it is
    #[serde(default)]
    pub sun: bool,
    /// In the ps1 look: lights scenery too, whose own light is baked in
    #[serde(default)]
    pub moving: bool,
}

/// What particles come from
#[derive(Deserialize, Clone, Default)]
#[serde(rename_all = "lowercase")]
pub enum Source {
    #[default]
    Point,
    /// Width, height and depth
    Box([f32; 3]),
    /// Its radius, and how wide the ring is
    Ring([f32; 2]),
    Ball(f32),
    /// Its radius and height. It stands on the place
    Cylinder([f32; 2]),
    /// Places on a model
    Points(Vec<[f32; 3]>),
}

#[derive(Deserialize, Clone)]
pub struct Particles {
    /// New ones per second
    pub amount: f32,
    pub seconds: [f32; 2],
    pub speed: f32,
    pub direction: [f32; 3],
    /// Degrees away from the direction
    pub spread: f32,
    pub size: [f32; 2],
    pub colours: [[f32; 3]; 2],
    #[serde(default)]
    pub source: Source,
    /// How much faster they fall each second
    #[serde(default)]
    pub gravity: f32,
    /// Seconds of fading out
    #[serde(default)]
    pub fade: f32,
    /// How large they are in the end, compared to the beginning
    #[serde(default = "same")]
    pub grow: f32,
    /// Degrees a second
    #[serde(default)]
    pub turn: f32,
    /// A place beside the thing that draws them near, and how strongly. Less than 0 pushes them away
    #[serde(default)]
    pub pull: Option<[f32; 4]>,
}

#[derive(Deserialize, Clone)]
pub struct Water {
    /// How high the waves are, how long, and how many seconds one takes to pass
    pub waves: f32,
    pub length: f32,
    pub seconds: f32,
    pub tiles: u32,
    /// How often its picture is repeated
    pub repeat: f32,
}

/// Letters of world text in the picture of its material: x, y, width, height and how far it is to the next one
#[derive(Deserialize, Clone)]
pub struct Letters {
    pub words: String,
    pub line: f32,
    pub sheet: [f32; 2],
    pub letters: HashMap<char, [f32; 5]>,
}

#[derive(Deserialize, Clone)]
pub struct Material {
    pub name: String,
    #[serde(default)]
    pub picture: Option<String>,
    #[serde(default = "white")]
    pub colour: [f32; 3],
    /// None, "cutout", "add" or "picture"
    #[serde(default)]
    pub blend: Option<String>,
    #[serde(default)]
    pub lit: bool,
    /// 0 to 128
    #[serde(default)]
    pub shiny: f32,
    /// A colour it gives by itself
    #[serde(default)]
    pub glow: Option<[f32; 3]>,
    /// How much of its picture runs by in a second, across and down
    #[serde(default)]
    pub flow: Option<[f32; 2]>,
    /// Shows the dots of its picture sharply
    #[serde(default)]
    pub pixels: bool,
    #[serde(default)]
    pub both_sides: bool,
    #[serde(default = "yes")]
    pub fog: bool,
    #[serde(default = "yes")]
    pub repeat: bool,
    /// A file with a shader of the game's own, see own.rs, and its values by their names: at most eight numbers together
    #[serde(default)]
    pub shader: Option<String>,
    #[serde(default)]
    pub values: Vec<(String, Vec<f32>)>,
    /// "panel": in front of the world. "words": the same, and its letters come one by one
    #[serde(default)]
    pub flat: Option<String>,
}

#[derive(Deserialize, Clone)]
pub struct Place {
    pub at: [f32; 3],
    #[serde(default)]
    pub turned: [f32; 3],
    #[serde(default = "one")]
    pub scale: [f32; 3],
}

/// A kind of thing, and where the first of them are. The rules can create more
#[derive(Deserialize, Clone)]
pub struct Thing {
    pub name: String,
    /// "model", "figure" (it moves by itself), "billboard", "sky", "empty" (only a place),
    /// "light", "particles", "water" or "text" (it faces the camera and keeps its size on the screen)
    pub shape: String,
    #[serde(default)]
    pub file: Option<String>,
    #[serde(default)]
    pub material: Option<String>,
    /// Width and height of a billboard, width and depth of water
    #[serde(default)]
    pub size: Option<[f32; 2]>,
    #[serde(default)]
    pub places: Vec<Place>,
    /// How new ones begin
    #[serde(default)]
    pub turned: [f32; 3],
    #[serde(default = "one")]
    pub scale: [f32; 3],
    #[serde(rename = "box", default)]
    pub extent: [f32; 3],
    /// The file with its floors and walls
    #[serde(default)]
    pub solid: Option<String>,
    #[serde(default)]
    pub hidden: bool,
    #[serde(default)]
    pub light: Option<Light>,
    #[serde(default)]
    pub particles: Option<Particles>,
    #[serde(default)]
    pub water: Option<Water>,
    #[serde(default)]
    pub text: Option<Letters>,
    /// Its light is baked in and its surfaces are cut and sorted, see scenery.py
    #[serde(default)]
    pub scenery: bool,
    /// Pictures on it bend, as on everything that was cut into small parts
    #[serde(default)]
    pub bends: bool,
    /// How far it swings in the wind around x and z, in degrees, and how many seconds one swing takes
    #[serde(default)]
    pub swing: Option<[f32; 3]>,
    /// Only drawn when the camera is this near to it, beside it on the map. The rules can change it for all at once
    #[serde(default)]
    pub within: Option<f32>,
    /// How dark its own shadow is that lies on the ground, 0 to 1
    #[serde(default)]
    pub shadow: Option<f32>,
    /// In which level it is, from 0
    #[serde(default)]
    pub level: usize,
    /// It is in all levels, such as a panel
    #[serde(default)]
    pub everywhere: bool,
    /// The line or the level that it comes from, for bug reports: game.py:12
    #[serde(default)]
    pub made: Option<String>,
}

/// See reporter.rs
#[derive(Deserialize, Clone)]
pub struct Reports {
    /// Its number, as in Windows
    pub key: i64,
    /// Where reports are kept. None is "reports" beside the game
    #[serde(default)]
    pub folder: Option<String>,
}

#[derive(Deserialize, Clone)]
pub struct Sound {
    pub name: String,
    pub file: String,
}

/// See bodies.rs
#[derive(Deserialize, Clone)]
pub struct Physics {
    /// How much faster everything falls each second
    pub gravity: [f32; 3],
    /// Half the width and the height of the player, who pushes what is in the way
    #[serde(default)]
    pub player: Option<[f32; 2]>,
    pub bodies: Vec<BodyKind>,
}

#[derive(Deserialize, Clone)]
pub struct BodyKind {
    pub things: String,
    /// "still", "moved" (by the rules), "falls" or "touch" (it only notices what is in it)
    pub kind: String,
    /// "box", "ball", "capsule", "cylinder", "hull" or "mesh"
    #[serde(default)]
    pub shape: String,
    /// Other than its model's: width, height and depth, or a radius, or width and height
    #[serde(default)]
    pub size: Vec<f32>,
    #[serde(default = "same")]
    pub weight: f32,
    #[serde(default)]
    pub bounce: f32,
    #[serde(default = "half")]
    pub grip: f32,
}

fn half() -> f32 { 0.5 }
fn white() -> [f32; 3] { [255.0; 3] }
fn grey() -> [f32; 3] { [110.0; 3] }
fn one() -> [f32; 3] { [1.0; 3] }
fn same() -> f32 { 1.0 }
fn yes() -> bool { true }
fn view() -> f32 { 72.0 }
fn ps1() -> String { "ps1".into() }

/// The files of a game by their names. In a browser they are fetched before it starts
pub type Files = HashMap<String, Vec<u8>>;

impl Project {
    pub fn read(text: &[u8]) -> Result<Project, String> {
        let made: Project = serde_json::from_slice(text).map_err(|problem| format!("game.json: {problem}"))?;
        if made.format != FORMAT {
            return Err(format!("game.json has the format {}, and this Lapix reads {FORMAT}: build the game again", made.format));
        }
        Ok(made)
    }

    /// The files that have to be there before it starts
    pub fn needs(&self) -> Vec<String> {
        let mut all: Vec<String> = self.things.iter().filter_map(|t| t.file.clone()).collect();
        all.extend(self.materials.iter().filter_map(|m| m.picture.clone()));
        all.extend(self.materials.iter().filter_map(|m| m.shader.clone()));
        all.extend(self.sounds.iter().map(|s| s.file.clone()));
        all.extend(self.sky.clone());
        all.extend(self.levels.iter().filter_map(|l| l.sky.clone()));
        all.extend(self.rules.clone());
        all.sort();
        all.dedup();
        all
    }
}
