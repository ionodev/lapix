// lapix FOLDER                                     plays the game in this folder
// lapix FOLDER  --pictures OUT TICK [TICK ...]     plays it without a window and keeps pictures: OUT_60.png after 60 ticks
// lapix FOLDER  --speed [TICKS]                    how long the rules and the pictures take, one by one
// lapix FOLDER  --shaders                          looks for mistakes in its own shaders
// lapix FOLDER  --drive FD                         plays it without a window as told: orders come in on the input, answers go out to FD
#[cfg(not(target_arch = "wasm32"))]
include!("desktop.rs");

/// In a browser everything starts in web.rs
#[cfg(target_arch = "wasm32")]
fn main() {}
