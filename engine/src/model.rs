//! Models from .ply files. In them z goes up, here y does.
use bytemuck::{Pod, Zeroable};

#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable, Debug, PartialEq)]
pub struct Corner {
    pub place: [f32; 3],
    /// In scenery: the way to the middle of its surface, plus 1000 upwards for each step it is sorted further back
    pub normal: [f32; 3],
    pub uv: [f32; 2],
    pub colour: [u8; 4],
}

pub struct Model {
    pub corners: Vec<Corner>,
    pub triangles: Vec<u32>,
}

fn size_of(kind: &str) -> Option<usize> {
    Some(match kind {
        "char" | "uchar" | "int8" | "uint8" => 1,
        "short" | "ushort" | "int16" | "uint16" => 2,
        "int" | "uint" | "int32" | "uint32" | "float" | "float32" => 4,
        "double" | "float64" => 8,
        _ => return None,
    })
}

pub fn read_ply(data: &[u8]) -> Result<Model, String> {
    let end = data.windows(11).position(|w| w == b"end_header\n").ok_or("not a .ply file")? + 11;
    let head = std::str::from_utf8(&data[..end]).map_err(|_| "a broken header")?;
    if !head.contains("format binary_little_endian") {
        return Err("only binary .ply files can be read".into());
    }
    let (mut corners, mut faces, mut part) = (0usize, 0usize, "");
    let (mut fields, mut stride): (Vec<(&str, usize)>, usize) = (vec![], 0);
    for line in head.lines() {
        let words: Vec<&str> = line.split_whitespace().collect();
        match words[..] {
            ["element", name, count] => {
                part = name;
                let count = count.parse().map_err(|_| "a broken header")?;
                if name == "vertex" { corners = count } else if name == "face" { faces = count }
            }
            ["property", kind, name] if part == "vertex" => {
                fields.push((name, stride));
                stride += size_of(kind).ok_or_else(|| format!("unknown kind {kind}"))?;
            }
            _ => {}
        }
    }
    let at = |name: &str| fields.iter().find(|f| f.0 == name).map(|f| f.1);
    let whole = end + corners * stride;
    if whole > data.len() {
        return Err("the file ends too early".into());
    }
    let number = |row: usize, field: Option<usize>, usual: f32| match field {
        Some(f) => f32::from_le_bytes(data[row + f..row + f + 4].try_into().unwrap()),
        None => usual,
    };
    let (x, y, z) = (at("x"), at("y"), at("z"));
    let (nx, ny, nz) = (at("nx"), at("ny"), at("nz"));
    let (u, v) = (at("u"), at("v"));
    let (r, g, b, soft) = (at("red"), at("green"), at("blue"), at("alpha"));
    let tone = |row: usize, field: Option<usize>| field.map_or(255, |f| data[row + f]);
    let made = (0..corners)
        .map(|n| {
            let row = end + n * stride;
            Corner {
                place: [number(row, x, 0.0), number(row, z, 0.0), number(row, y, 0.0)],
                normal: [number(row, nx, 0.0), number(row, nz, 1.0), number(row, ny, 0.0)],
                uv: [number(row, u, 0.0), number(row, v, 0.0)],
                colour: [tone(row, r), tone(row, g), tone(row, b), tone(row, soft)],
            }
        })
        .collect();
    let (mut triangles, mut here) = (Vec::with_capacity(faces * 3), whole);
    for _ in 0..faces {
        let count = *data.get(here).ok_or("the file ends too early")? as usize;
        let next = here + 1 + count * 4;
        let face = data.get(here + 1..next).ok_or("the file ends too early")?;
        let of = |k: usize| u32::from_le_bytes(face[k * 4..k * 4 + 4].try_into().unwrap());
        for k in 2..count {
            for one in [of(0), of(k - 1), of(k)] {
                if one as usize >= corners { return Err("a face without its corners".into()); }
                triangles.push(one);
            }
        }
        here = next;
    }
    Ok(Model { corners: made, triangles })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_triangle() {
        let mut data = b"ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n".to_vec();
        for n in 0..3u8 {
            for v in [n as f32, 10.0, 20.0] { data.extend(v.to_le_bytes()) }
            data.push(n);
        }
        data.push(3);
        for n in 0..3i32 { data.extend(n.to_le_bytes()) }
        let model = read_ply(&data).unwrap();
        assert_eq!(model.corners[2].place, [2.0, 20.0, 10.0]);
        assert_eq!(model.corners[2].colour, [2, 255, 255, 255]);
        assert_eq!(model.triangles, [0, 1, 2]);
        assert!(read_ply(&data[..data.len() - 1]).is_err());
    }
}
