//! Letters of font files, as dots, at any size. The pixel font of the library is drawn without this.
use crate::project::Files;
use crate::world::World;
use ab_glyph::{point, Font, FontVec, PxScale, ScaleFont};
use std::cell::RefCell;
use std::collections::HashMap;

thread_local! { static FONTS: RefCell<HashMap<String, Option<FontVec>>> = RefCell::new(HashMap::new()) }

/// "how many rows, how wide, then a word of 0 and 1 for each row". Only the rows if the font hasn't got it, nothing if it is no font
pub fn letter(files: &Files, name: &str, size: f32, letter: char) -> Option<String> {
    FONTS.with(|fonts| {
        let mut fonts = fonts.borrow_mut();
        let font = fonts.entry(name.into()).or_insert_with(|| World::read_file(files, name).and_then(|data| FontVec::try_from_vec(data).ok())).as_ref()?;
        draw(font, size, letter)
    })
}

fn draw(font: &FontVec, size: f32, letter: char) -> Option<String> {
    // The size is that of the em, as everywhere else. This library counts from the highest to the lowest dot instead
    let scale = PxScale::from(size.clamp(4.0, 120.0) * font.height_unscaled() / font.units_per_em()?);
    let scaled = font.as_scaled(scale);
    let above = scaled.ascent().ceil();
    let rows = (above - scaled.descent().floor()).max(1.0) as usize;
    let id = font.glyph_id(letter);
    if id.0 == 0 { return Some(rows.to_string()) }
    let wide = scaled.h_advance(id).round().max(1.0) as usize;
    let mut dots = vec![vec![]; rows];
    if let Some(shape) = font.outline_glyph(id.with_scale_and_position(scale, point(0.0, above))) {
        let from = shape.px_bounds().min;
        shape.draw(|x, y, much| {
            let (x, y) = (x as i32 + from.x as i32, y as i32 + from.y as i32);
            if much < 0.45 || x < 0 || y < 0 || y as usize >= rows { return }
            let row: &mut Vec<u8> = &mut dots[y as usize];
            if row.len() <= x as usize { row.resize(x as usize + 1, b'0') }
            row[x as usize] = b'1';
        });
    }
    let dots: Vec<String> = dots.into_iter().map(|row| if row.is_empty() { "0".into() } else { row.iter().map(|b| *b as char).collect() }).collect();
    Some(format!("{rows} {wide} {}", dots.join(" ")))
}
