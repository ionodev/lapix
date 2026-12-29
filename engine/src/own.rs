//! A game's own shaders: a piece of WGSL that changes the colour of each dot, moves the corners, or both. It is put into the shader of the
//! game's look, at the places marked //own. Games without one never get here.
use crate::project::{Material, Project};
use wgpu::naga;

/// How many numbers a material has for its shader
pub const ROOM: usize = 8;
const FIRST: &str = "diagnostic(off, derivative_uniformity);\n";

/// What a game's own shader can use beside the engine's `world`
const PRELUDE: &str = "
struct Here {
    colour: vec4f,      // The picture's dot with the material's colour. With an alpha below a half, or a quarter for blend='picture', the PS1 look leaves it out
    light: vec3f,       // The light here. 1 shows the colour as it is
    uv: vec2f,          // Where in the picture: across, down
    at: vec3f,          // Where in the world
    away: f32,          // How far from the camera
    time: f32,          // Seconds since the game began
}
struct Corner {
    at: vec3f,          // Where in the world. own_corner() gives another place
    inside: vec3f,      // Where in the model, before it was turned and sized
    normal: vec3f,      // Away from the surface. Straight up in scenery of the PS1 look
    uv: vec2f,
    time: f32,
}
fn picture_at(uv: vec2f) -> vec4f { return textureSampleLevel(picture, dots, uv, 0.0); }
";

pub struct Own<'a> {
    pub file: &'a str,
    pub text: &'a str,
    pub values: &'a [(String, Vec<f32>)],
}

/// The text without comments, as long as before, so that only code is looked at
fn bare(text: &str) -> String {
    let (mut out, mut deep, mut line, mut rest) = (String::new(), 0, false, text.chars().peekable());
    while let Some(c) = rest.next() {
        let next = rest.peek().copied();
        match (c, next) {
            ('\n', _) => { line = false; out.push(c); continue }
            ('/', Some('/')) if deep == 0 => line = true,
            ('/', Some('*')) if !line => { deep += 1; rest.next(); out.push_str("  "); continue }
            ('*', Some('/')) if deep > 0 => { deep -= 1; rest.next(); out.push_str("  "); continue }
            _ => {}
        }
        out.push(if line || deep > 0 { ' ' } else { c });
    }
    out
}

fn has(text: &str, function: &str) -> bool {
    let words: Vec<&str> = text.split(|c: char| !c.is_alphanumeric() && c != '_').filter(|w| !w.is_empty()).collect();
    words.windows(2).any(|w| w == ["fn", function])
}

impl Own<'_> {
    /// Whether it moves corners: the engine then can't know exactly how far a model reaches
    pub fn moves(&self) -> bool { has(&bare(self.text), "own_corner") }

    /// The whole shader, and in which line the game's part begins
    pub fn join(&self, base: &str) -> (String, usize) {
        let code = bare(self.text);
        let (mut names, mut given, mut n) = (String::new(), vec![], 0);
        let place = |n: usize| format!("material.own[{}].{}", n / 4, ["x", "y", "z", "w"][n % 4]);
        for (name, numbers) in self.values {
            let kind = ["f32", "vec2f", "vec3f", "vec4f"][numbers.len().clamp(1, 4) - 1];
            names += &format!("{name}: {kind}, ");
            given.push(format!("{kind}({})", (n..n + numbers.len()).map(place).collect::<Vec<_>>().join(", ")));
            n += numbers.len();
        }
        if given.is_empty() { (names, given) = ("nothing: f32, ".into(), vec!["0.0".into()]) }
        let set = format!("value = Values({});", given.join(", "));
        let mut whole = String::from(FIRST);
        for line in base.lines() {
            let mark = line.trim_start();
            match mark.strip_prefix("//own ").map(|m| m.split_once(": ").unwrap_or((m, ""))) {
                Some(("dot", code_)) => if has(&code, "own") { whole += &format!("{set} {code_}") },
                Some(("corner", code_)) => if has(&code, "own_corner") { whole += &format!("{set} {code_}") },
                _ => whole += line,
            }
            whole.push('\n');
        }
        whole += &format!("struct Values {{ {names}}}\nvar<private> value: Values;\n");
        whole += PRELUDE;
        let first = whole.lines().count();
        whole += self.text;
        whole.push('\n');
        (whole, first)
    }

    /// In plain words what is wrong with it, or the whole shader
    pub fn check(&self, base: &str) -> Result<String, String> {
        let code = bare(self.text);
        if !has(&code, "own") && !has(&code, "own_corner") {
            return Err(format!("{}: it needs  fn own(here: Here) -> Here  for the colour of each dot, or  fn own_corner(corner: Corner) -> vec3f  to move corners", self.file));
        }
        for word in ["@fragment", "@vertex", "@compute", "@group"] {
            if let Some(n) = code.lines().position(|l| l.contains(word)) {
                return Err(self.at(n + 1, &format!("{word} belongs to a whole shader. Here only the functions own and own_corner are written, and what they need")));
            }
        }
        let (whole, first) = self.join(base);
        let mine = |spans: &mut dyn Iterator<Item = naga::Span>| spans.filter(|s| s.is_defined()).map(|s| s.location(&whole).line_number as usize).find(|n| *n > first).map(|n| n - first);
        let module = naga::front::wgsl::parse_str(&whole).map_err(|p| {
            let line = mine(&mut p.labels().map(|l| l.0));
            self.told(line, p.message(), p.notes().next().map(String::from).as_deref())
        })?;
        let info = naga::valid::Validator::new(Default::default(), Default::default()).validate(&module).map_err(|p| {
            use std::error::Error;
            let (mut words, mut why) = (p.as_inner().to_string(), p.as_inner().source());
            while let Some(more) = why { words += &format!(": {more}"); why = more.source() }
            // The inmost place says most
            let line = mine(&mut p.spans().map(|s| s.0).collect::<Vec<_>>().into_iter().rev());
            self.told(line, &words, None)
        })?;
        self.for_browsers(&module, &info)?;
        Ok(whole)
    }

    /// Browsers without WebGPU get another language, which can do less
    #[cfg(not(target_arch = "wasm32"))]
    fn for_browsers(&self, module: &naga::Module, info: &naga::valid::ModuleInfo) -> Result<(), String> {
        use naga::back::glsl::{Options, PipelineOptions, Version, Writer};
        let options = Options { version: Version::new_gles(300), ..Default::default() };
        for (entry, stage) in [("corner", naga::ShaderStage::Vertex), ("surface_dot", naga::ShaderStage::Fragment)] {
            let mut out = String::new();
            let how = PipelineOptions { shader_stage: stage, entry_point: entry.into(), multiview: None };
            Writer::new(&mut out, module, info, &options, &how, Default::default()).and_then(|mut w| w.write())
                .map_err(|p| format!("{}: it uses something that browsers can't do with WebGL: {p}", self.file))?;
        }
        Ok(())
    }
    #[cfg(target_arch = "wasm32")]
    fn for_browsers(&self, _: &naga::Module, _: &naga::valid::ModuleInfo) -> Result<(), String> { Ok(()) }

    fn at(&self, line: usize, words: &str) -> String {
        let shown = self.text.lines().nth(line.saturating_sub(1)).unwrap_or("").trim();
        format!("{}, line {line}: {words}\n    {shown}", self.file)
    }

    fn told(&self, line: Option<usize>, words: &str, more: Option<&str>) -> String {
        let Some(line) = line else {
            // The mistake shows where the engine calls it
            return format!("{}: own and own_corner have to begin like this:  fn own(here: Here) -> Here   fn own_corner(corner: Corner) -> vec3f   ({words})", self.file);
        };
        let quoted = words.split('`').nth(1);
        let plain = match quoted {
            Some(name) if words.contains("no definition in scope") => {
                let values: Vec<&str> = self.values.iter().map(|v| v.0.as_str()).collect();
                if values.contains(&name) { format!("write value.{name} for the material's {name}") } else { format!("there is nothing called {name}") }
            }
            Some(name) if words.contains("redefinition") => format!("the name {name} is there already, in this file or in the engine. Choose another"),
            Some(name) if words.contains("invalid field accessor") => {
                let values: Vec<&str> = self.values.iter().map(|v| v.0.as_str()).collect();
                format!("there is no .{name} here. Here has colour, light, uv, at, away and time, Corner has at, inside, normal, uv and time{}", if values.is_empty() { String::new() } else { format!(", and value has {}", values.join(", ")) })
            }
            _ if words.contains("assign") && words.contains("let") => format!("this can't be changed: make it with var instead of let, as in  var h = here;  ({words})"),
            _ if words.contains("match the type stored") => "both sides of = have to be of the same kind, such as vec4f and vec4f".into(),
            // The checker numbers functions and pieces of code. Nobody can look those up
            _ => words.split_once("' is invalid: ").map_or(words, |w| w.1).to_string(),
        };
        self.at(line, &(plain + &more.map_or(String::new(), |m| format!(". {m}"))))
    }
}

/// The shader of a material, if it has one
pub fn of<'a>(material: &'a Material, files: &'a crate::project::Files) -> Option<Result<Own<'a>, String>> {
    let file = material.shader.as_deref()?;
    Some(match files.get(file).map(|data| std::str::from_utf8(data)) {
        Some(Ok(text)) => Ok(Own { file, text, values: &material.values }),
        Some(Err(_)) => Err(format!("{file} isn't a text")),
        None => Err(format!("the shader {file} is missing")),
    })
}

/// The shader of the engine that a game's own one is put into
pub fn base(project: &Project) -> &'static str { if project.look == "plain" { include_str!("modern.wgsl") } else { include_str!("ps1.wgsl") } }

/// The numbers of a material as the graphics card gets them
pub fn numbers(values: &[(String, Vec<f32>)]) -> [f32; ROOM] {
    let mut out = [0.0; ROOM];
    for (to, from) in out.iter_mut().zip(values.iter().flat_map(|v| &v.1)) { *to = *from }
    out
}

/// Everything that is wrong with the shaders of a game. Used when the game is made
pub fn mistakes(project: &Project, files: &crate::project::Files) -> Vec<String> {
    let mut found: Vec<String> = project.materials.iter().filter_map(|m| of(m, files)).filter_map(|own| own.and_then(|o| o.check(base(project)).map(|_| ())).err()).collect();
    found.sort();
    found.dedup();
    found
}

#[cfg(test)]
mod tests {
    use super::*;

    const BASES: [&str; 2] = [include_str!("ps1.wgsl"), include_str!("modern.wgsl")];
    fn values() -> Vec<(String, Vec<f32>)> { vec![("speed".into(), vec![2.0]), ("tint".into(), vec![1.0, 0.5, 0.2]), ("edge".into(), vec![0.1, 0.2])] }
    fn check(text: &str) -> Vec<Result<String, String>> { BASES.map(|base| Own { file: "a.wgsl", text, values: &values() }.check(base)).into() }

    #[test]
    fn fits_into_both_looks() {
        for text in [
            "fn own(here: Here) -> Here {\n    var h = here;\n    h.colour = vec4f(picture_at(h.uv + sin(h.time * value.speed)).rgb * value.tint, value.edge.y);\n    h.light = vec3f(1.0);\n    return h;\n}",
            "fn own_corner(corner: Corner) -> vec3f { return corner.at + corner.normal * sin(corner.inside.x + corner.time); }",
            "// fn own_corner is only said\nfn wave(a: f32) -> f32 { return sin(a); }\nfn own_corner(c: Corner) -> vec3f { return c.at + wave(c.uv.x); }\nfn own(here: Here) -> Here { if (here.uv.x > 0.5) { discard; } return here; }",
        ] {
            for made in check(text) { made.unwrap(); }
        }
        assert_eq!(numbers(&values()), [2.0, 1.0, 0.5, 0.2, 0.1, 0.2, 0.0, 0.0]);
    }

    #[test]
    fn says_what_is_wrong_and_where() {
        for (text, line, words) in [
            ("\nfn own(here: Here) -> Here {\n    var h = here;\n    h.colour.r = sped;\n    return h;\n}", "line 4", "nothing called sped"),
            ("fn own(here: Here) -> Here {\n    var h = here;\n    h.colour.r = speed;\n    return h;\n}", "line 3", "value.speed"),
            ("fn own(here: Here) -> Here {\n    var h = here\n    return h;\n}", "line 3", ";"),
            ("fn own(here: Here) -> Here {\n    var h = here;\n    h.colour = vec3f(1.0);\n    return h;\n}", "line 3", "same kind"),
            ("fn own(here: Here) -> Here {\n    let h = here;\n    h.uv.x = 1.0;\n    return h;\n}", "line 3", "var"),
            ("fn own(here: Here) -> Here { return here; }\n\nfn gust() -> f32 { return 1.0; }", "line 3", "gust"),
            ("fn own(here: Here) -> Here {\n    var h = here;\n    h.color.r = 1.0;\n    return h;\n}", "line 3", "colour"),
            ("fn own(uv: vec2f) -> vec4f { return vec4f(uv, 0.0, 1.0); }", "a.wgsl", "fn own(here: Here) -> Here"),
            ("fn mine() {}", "a.wgsl", "needs"),
            ("@fragment fn own() {}", "line 1", "whole shader"),
        ] {
            for made in check(text) {
                let said = made.expect_err(text);
                assert!(said.contains(line) && said.contains(words), "{text}\n{said}");
                println!("{said}\n");
            }
        }
    }
}
