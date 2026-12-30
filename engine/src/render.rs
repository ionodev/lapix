//! Draws the world into a small picture, as the console did, and enlarges it. Only this file knows wgpu.
use crate::figure::Figure;
use crate::model::{read_ply, Corner};
use crate::particles::Cloud;
use crate::project::{Letters, Material, Particles, Water};
use crate::world::{Drawn, Thing, World, CAMERA, TICK};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Vec3, Vec4};
use std::collections::HashMap;
use wgpu::util::DeviceExt;

const PICTURE: wgpu::TextureFormat = wgpu::TextureFormat::Rgba8Unorm;
const DEPTH: wgpu::TextureFormat = wgpu::TextureFormat::Depth32Float;
const BRIGHT: f32 = 1.55;
/// Where the values of a game's own shader begin among the numbers of a material
const OWN: usize = 16;
/// Things in one row of the picture that says where they are, and how many rows it has
const ROW: u32 = 64;
const ROWS: u32 = 256;

#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct WorldNumbers {
    view: [[f32; 4]; 4],
    projection: [[f32; 4]; 4],
    fog_colour: [f32; 4],
    size: [f32; 2],
    near: f32,
    deep: f32,
    most: f32,
    haze: f32,
    bright: f32,
    time: f32,
    ambient: [f32; 4],
    lamps: [[f32; 4]; 32],
    eye: [f32; 4],
    /// A colour over the whole picture, and how much of it
    fade: [f32; 4],
}

#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable, PartialEq)]
struct ThingNumbers {
    place: [[f32; 4]; 4],
    kind: [f32; 4],
    /// How it swings in the wind: around x and z, how fast, and when it begins
    wind: [f32; 4],
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
enum Way {
    Solid,
    Half,
    Added,
    Panel,
    Words,
    /// Shadows on the ground
    Shade,
}

impl Way {
    fn of(m: &Material) -> Result<Way, String> {
        Ok(match (m.flat.as_deref(), m.blend.as_deref()) {
            (Some("panel"), _) => Way::Panel,
            (Some("words"), _) => Way::Words,
            (_, Some("add")) => Way::Added,
            (_, Some("picture")) => Way::Half,
            (_, None | Some("cutout")) => Way::Solid,
            (_, Some(other)) => return Err(format!("the material {} has an unknown blend {other}", m.name)),
        })
    }
    fn is_flat(self) -> bool { matches!(self, Way::Panel | Way::Words) }
}

struct Look {
    numbers: wgpu::Buffer,
    group: wgpu::BindGroup,
    /// Which of the samplers
    dots: usize,
    lit: bool,
    way: Way,
    both_sides: bool,
    /// Which of the game's own shaders draws it
    own: Option<usize>,
    /// Its corners are moved by the game's shader: it may reach further than its model
    moves: bool,
}

/// Models share large buffers, so that the graphics card doesn't have to change from one to another for each. Corners and triangles
type Shelf = (wgpu::Buffer, wgpu::Buffer);
/// How many corners and numbers of triangles are in one, unless a single model has more
const SHELF: (usize, usize) = (240_000, 1_000_000);

struct Mesh {
    shelf: usize,
    /// Where its triangles begin there
    first: u32,
    count: u32,
    /// Its middle and how far it reaches, to leave out what the camera can't see
    middle: Vec3,
    reach: f32,
    /// How far it can reach from where the thing is, however it is turned and whatever it does
    around: f32,
    low: Vec3,
    high: Vec3,
    /// Its triangles by where they are, if there are many: the first, how many, their middle and how far they reach. Only those in the picture are drawn
    pieces: Vec<(u32, u32, Vec3, f32)>,
}

/// Models with more corners of triangles than this are drawn in pieces, each about so many units wide
const MANY: usize = 6000;
const PIECE: f32 = 110.0;

/// Sorts triangles by the place where they are, and says where each piece begins
fn pieces(corners: &[Corner], triangles: &[u32]) -> (Vec<u32>, Vec<(u32, u32, Vec3, f32)>) {
    if triangles.len() < MANY { return (triangles.to_vec(), vec![]) }
    let mut cells: std::collections::BTreeMap<(i32, i32), Vec<u32>> = Default::default();
    for three in triangles.chunks_exact(3) {
        let middle = three.iter().fold(Vec3::ZERO, |a, &n| a + Vec3::from(corners[n as usize].place)) / 3.0;
        cells.entry(((middle.x / PIECE).floor() as i32, (middle.z / PIECE).floor() as i32)).or_default().extend(three);
    }
    let (mut sorted, mut found) = (Vec::with_capacity(triangles.len()), vec![]);
    for mine in cells.into_values() {
        let at = |n: &u32| Vec3::from(corners[*n as usize].place);
        let (low, high) = mine.iter().fold((Vec3::splat(f32::MAX), Vec3::splat(f32::MIN)), |(a, b), n| (a.min(at(n)), b.max(at(n))));
        found.push((sorted.len() as u32, mine.len() as u32, (low + high) / 2.0, (high - low).length() / 2.0 + 8.0));       // The wind moves some a little
        sorted.extend(mine);
    }
    (sorted, found)
}

/// What one of the project's things looks like
enum Shape {
    Mesh(usize),
    Figure(Box<Figure>, usize),
    Billboard(f32, f32),
    /// Squares that are made anew for every picture
    Particles,
    Text,
    Water(usize),
    /// Drawn before everything else, all around
    Sky,
    /// Only a place, or a lamp
    Empty,
}

/// A model's file. In a browser it comes from the page only now, and isn't kept: a city would fill the memory twice
fn take<'a>(files: &'a crate::project::Files, name: &str) -> Option<std::borrow::Cow<'a, [u8]>> {
    if let Some(data) = files.get(name) { return Some(data.as_slice().into()) }
    #[cfg(target_arch = "wasm32")]
    return crate::web::model(name).map(Into::into);
    #[cfg(not(target_arch = "wasm32"))]
    None
}

/// What the graphics card keeps for one thing that has a shape of its own at each moment
struct Seat {
    corners: Vec<Corner>,
    /// Where they begin among those of all things in this picture
    at: u64,
    /// How many squares are in the skin, for what consists of them
    squares: u32,
    /// The frame that the skin shows
    posed: f32,
}

pub struct Renderer {
    pub device: wgpu::Device,
    pub queue: wgpu::Queue,
    size: [u32; 2],
    pub drawn: u32,
    shapes: Vec<Shape>,
    seats: HashMap<i64, Seat>,
    /// Which lamp each shadow falls away from
    lamp_of: HashMap<i64, Vec3>,
    pictures: HashMap<String, wgpu::TextureView>,
    quad: usize,
    /// The triangles of so many squares
    squares: (wgpu::Buffer, u32),
    look_layout: wgpu::BindGroupLayout,
    /// Where all things of this picture are, see placed() in ps1.wgsl
    places: wgpu::Texture,
    shelves: Vec<Shelf>,
    /// The number of the next thing when they were collected, and all things that can shine
    lights: ((i64, usize), Vec<i64>),
    /// The corners of everything that has a shape of its own in this picture: one buffer that is filled once
    skins: wgpu::Buffer,
    /// What the next shelf gets
    open: (Vec<Corner>, Vec<u32>),
    samplers: [wgpu::Sampler; 6],
    /// What is drawn into before the edges are made smooth
    rough: Option<wgpu::TextureView>,
    line_pipeline: wgpu::RenderPipeline,
    fade_pipeline: wgpu::RenderPipeline,
    soft: bool,
    corners: Vec<Corner>,
    meshes: Vec<Mesh>,
    looks: Vec<Look>,
    pipelines: HashMap<(Way, bool, Option<usize>), wgpu::RenderPipeline>,
    /// Of each level
    skies: Vec<Option<(wgpu::RenderPipeline, wgpu::BindGroup)>>,
    world: wgpu::Buffer,
    world_group: wgpu::BindGroup,
    picture: wgpu::Texture,
    picture_view: wgpu::TextureView,
    depth: wgpu::TextureView,
    show: Option<(wgpu::RenderPipeline, wgpu::BindGroup, wgpu::Buffer)>,
    /// A page that is shown instead of the picture, and its size: see reporter.rs
    over: Option<(wgpu::BindGroup, [u32; 2])>,
}

/// A picture that is on its way back from the graphics card
pub struct Reading {
    buffer: wgpu::Buffer,
    done: std::sync::mpsc::Receiver<Result<(), wgpu::BufferAsyncError>>,
}

fn uniform(binding: u32) -> wgpu::BindGroupLayoutEntry {
    wgpu::BindGroupLayoutEntry {
        binding,
        visibility: wgpu::ShaderStages::VERTEX_FRAGMENT,
        ty: wgpu::BindingType::Buffer { ty: wgpu::BufferBindingType::Uniform, has_dynamic_offset: false, min_binding_size: None },
        count: None,
    }
}

fn texture_and_sampler(first: u32) -> [wgpu::BindGroupLayoutEntry; 2] {
    [
        wgpu::BindGroupLayoutEntry {
            binding: first,
            visibility: wgpu::ShaderStages::FRAGMENT,
            ty: wgpu::BindingType::Texture { sample_type: wgpu::TextureSampleType::Float { filterable: true }, view_dimension: wgpu::TextureViewDimension::D2, multisampled: false },
            count: None,
        },
        wgpu::BindGroupLayoutEntry { binding: first + 1, visibility: wgpu::ShaderStages::FRAGMENT, ty: wgpu::BindingType::Sampler(wgpu::SamplerBindingType::Filtering), count: None },
    ]
}

impl Renderer {
    pub fn new(device: wgpu::Device, queue: wgpu::Queue, world_: &World) -> Result<Renderer, String> {
        let (project, files) = (&world_.project, &world_.files);
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor { label: Some("ps1"), source: wgpu::ShaderSource::Wgsl(include_str!("ps1.wgsl").into()) });
        let layout = |entries: &[wgpu::BindGroupLayoutEntry]| device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor { label: None, entries });
        let world_layout = layout(&[uniform(0), wgpu::BindGroupLayoutEntry { binding: 1, visibility: wgpu::ShaderStages::VERTEX, ty: wgpu::BindingType::Texture { sample_type: wgpu::TextureSampleType::Float { filterable: false }, view_dimension: wgpu::TextureViewDimension::D2, multisampled: false }, count: None }]);
        let [t, s] = texture_and_sampler(1);
        let look_layout = layout(&[uniform(0), t, s]);
        // Once and again, or stretched at the edges. Sharp near, with smaller copies far away. The last two never use a copy, as the console did:
        // for pictures whose dots are chosen for each distance, such as faces
        let (repeat, clamp, sharp, soft) = (wgpu::AddressMode::Repeat, wgpu::AddressMode::ClampToEdge, wgpu::FilterMode::Nearest, wgpu::FilterMode::Linear);
        let samplers = [(repeat, sharp, 32.0), (clamp, sharp, 32.0), (repeat, soft, 32.0), (clamp, soft, 32.0), (repeat, sharp, 0.0), (clamp, sharp, 0.0)].map(|(m, f, most)| {
            let between = if f == soft { wgpu::MipmapFilterMode::Linear } else { wgpu::MipmapFilterMode::Nearest };
            device.create_sampler(&wgpu::SamplerDescriptor { address_mode_u: m, address_mode_v: m, mag_filter: f, min_filter: f, mipmap_filter: between, lod_max_clamp: most, ..Default::default() })
        });
        let plain = match project.look.as_str() {
            "ps1" => false,
            "plain" => true,
            other => return Err(format!("game.json has the unknown look {other}")),
        };
        let plain_shader = device.create_shader_module(wgpu::ShaderModuleDescriptor { label: Some("plain"), source: wgpu::ShaderSource::Wgsl(include_str!("modern.wgsl").into()) });
        let count = if plain && project.smooth > 0 { 4 } else { 1 };
        let multisample = wgpu::MultisampleState { count, ..Default::default() };

        let world = device.create_buffer(&wgpu::BufferDescriptor { label: Some("world"), size: size_of::<WorldNumbers>() as u64, usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST, mapped_at_creation: false });
        let places = device.create_texture(&wgpu::TextureDescriptor {
            label: Some("places"), size: wgpu::Extent3d { width: ROW * 6, height: ROWS, depth_or_array_layers: 1 }, mip_level_count: 1, sample_count: 1, dimension: wgpu::TextureDimension::D2,
            format: wgpu::TextureFormat::Rgba32Float, usage: wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_DST, view_formats: &[], texture_binding_view_dimension: None,
        });
        let world_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: None, layout: &world_layout,
            entries: &[wgpu::BindGroupEntry { binding: 0, resource: world.as_entire_binding() }, wgpu::BindGroupEntry { binding: 1, resource: wgpu::BindingResource::TextureView(&places.create_view(&Default::default())) }],
        });

        // Pictures, each once
        let mut pictures: HashMap<String, wgpu::TextureView> = HashMap::new();
        let read = |name: &str| -> Result<wgpu::TextureView, String> { read_picture(&device, &queue, files.get(name).ok_or_else(|| format!("the picture {name} is missing"))?).map_err(|p| format!("{name}: {p}")) };
        pictures.insert(String::new(), texture(&device, &queue, 1, 1, &[255; 4]));
        for name in project.materials.iter().filter_map(|m| m.picture.as_ref()) {
            if !pictures.contains_key(name) {
                pictures.insert(name.clone(), read(name)?);
            }
        }
        let mut looks = vec![];
        // The game's own shaders, each once. One with a mistake is said and left out: its material looks as it would without
        let (mut texts, mut own_shaders): (Vec<String>, Vec<wgpu::ShaderModule>) = Default::default();
        let mut own_of = |m: &Material| -> (Option<usize>, bool) {
            let Some(own) = crate::own::of(m, files) else { return (None, false) };
            match own.and_then(|own| own.check(crate::own::base(project)).map(|whole| (whole, own.moves()))) {
                Err(problem) => { say(&problem); (None, false) }
                Ok((whole, moves)) => {
                    let n = texts.iter().position(|t| *t == whole).unwrap_or_else(|| {
                        own_shaders.push(device.create_shader_module(wgpu::ShaderModuleDescriptor { label: m.shader.as_deref(), source: wgpu::ShaderSource::Wgsl(whole.as_str().into()) }));
                        texts.push(whole);
                        texts.len() - 1
                    });
                    (Some(n), moves)
                }
            }
        };
        for m in &project.materials {
            let way = Way::of(m)?;
            let cut = match way { Way::Half if plain => 0.0, Way::Added if plain => 0.0, Way::Half => 0.25, _ => 0.5 };
            let [r, g, b] = m.colour.map(|c| c / 255.0);
            let [gr, gg, gb] = m.glow.unwrap_or_default().map(|c| c / 255.0);
            let [fu, fv] = m.flow.unwrap_or_default();
            let mut numbers = [0.0f32; 24];
            numbers[12..14].copy_from_slice(&[fu, fv]);
            numbers[OWN..].copy_from_slice(&crate::own::numbers(&m.values));
            numbers[..12].copy_from_slice(&[r, g, b, if way == Way::Half { 0.5 } else { 1.0 }, cut, m.picture.is_some() as u8 as f32, (way == Way::Added) as u8 as f32, m.fog as u8 as f32, gr, gg, gb, m.shiny]);
            let numbers = device.create_buffer_init(&wgpu::util::BufferInitDescriptor { label: Some(&m.name), contents: bytemuck::cast_slice(&numbers), usage: wgpu::BufferUsages::UNIFORM | if m.shader.is_some() { wgpu::BufferUsages::COPY_DST } else { wgpu::BufferUsages::empty() } });
            let dots = !m.repeat as usize + if m.pixels && !plain { 4 } else { 2 * (plain && !m.pixels && !way.is_flat()) as usize };
            let group = look_group(&device, &look_layout, &numbers, &pictures[m.picture.as_deref().unwrap_or("")], &samplers[dots]);
            let (own, moves) = if way.is_flat() { (None, false) } else { own_of(m) };
            looks.push(Look { numbers, group, dots, lit: m.lit, way, both_sides: m.both_sides, own, moves });
        }
        if project.things.iter().any(|t| t.shadow.is_some()) {   // The last one is for shadows. It only needs to exist
            let numbers = device.create_buffer_init(&wgpu::util::BufferInitDescriptor { label: Some("shade"), contents: bytemuck::cast_slice(&[0.0f32; 24]), usage: wgpu::BufferUsages::UNIFORM });
            let group = look_group(&device, &look_layout, &numbers, &pictures[""], &samplers[0]);
            looks.push(Look { numbers, group, dots: 0, lit: false, way: Way::Shade, both_sides: true, own: None, moves: false });
        }

        // How each kind of surface is drawn
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor { label: None, bind_group_layouts: &[Some(&world_layout), Some(&look_layout)], immediate_size: 0 });
        let mut pipelines = HashMap::new();
        for look in &looks {
            pipelines.entry((look.way, look.both_sides, look.own)).or_insert_with(|| {
                let blend = |src, dst| Some(wgpu::BlendState { color: wgpu::BlendComponent { src_factor: src, dst_factor: dst, operation: wgpu::BlendOperation::Add }, alpha: wgpu::BlendComponent::REPLACE });
                let shader = if let Some(n) = look.own { &own_shaders[n] } else if plain && !look.way.is_flat() && look.way != Way::Shade { &plain_shader } else { &shader };
                device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
                    label: None,
                    layout: Some(&pipeline_layout),
                    vertex: wgpu::VertexState {
                        module: shader,
                        entry_point: Some(if look.way.is_flat() { "flat_corner" } else if look.way == Way::Shade { "shade_corner" } else { "corner" }),
                        compilation_options: Default::default(),
                        buffers: &[
                            Some(wgpu::VertexBufferLayout {
                                array_stride: size_of::<Corner>() as u64,
                                step_mode: wgpu::VertexStepMode::Vertex,
                                attributes: &wgpu::vertex_attr_array![0 => Float32x3, 1 => Float32x3, 2 => Float32x2, 3 => Unorm8x4],
                            }),
                        ],
                    },
                    primitive: wgpu::PrimitiveState { front_face: wgpu::FrontFace::Ccw, cull_mode: (!look.both_sides).then_some(wgpu::Face::Back), ..Default::default() },
                    depth_stencil: Some(wgpu::DepthStencilState { format: DEPTH, depth_write_enabled: Some(matches!(look.way, Way::Solid | Way::Shade)), depth_compare: Some(if look.way.is_flat() { wgpu::CompareFunction::Always } else if look.way == Way::Shade { wgpu::CompareFunction::Less } else { wgpu::CompareFunction::LessEqual }), stencil: Default::default(), bias: Default::default() }),
                    multisample,
                    fragment: Some(wgpu::FragmentState {
                        module: shader,
                        entry_point: Some(match look.way { Way::Panel => "panel_dot", Way::Words => "words_dot", Way::Shade => "shade_dot", _ => "surface_dot" }),
                        compilation_options: Default::default(),
                        targets: &[Some(wgpu::ColorTargetState {
                            format: PICTURE,
                            blend: match look.way {
                                Way::Solid | Way::Words => None,
                                Way::Half | Way::Panel | Way::Shade => blend(wgpu::BlendFactor::SrcAlpha, wgpu::BlendFactor::OneMinusSrcAlpha),
                                Way::Added => blend(wgpu::BlendFactor::One, wgpu::BlendFactor::One),
                            },
                            write_mask: wgpu::ColorWrites::ALL,
                        })],
                    }),
                    multiview_mask: None,
                    cache: None,
                })
            });
        }

        let line_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor { label: None, bind_group_layouts: &[Some(&world_layout)], immediate_size: 0 });
        let line_pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("lines"),
            layout: Some(&line_layout),
            vertex: wgpu::VertexState {
                module: &shader,
                entry_point: Some("line_corner"),
                compilation_options: Default::default(),
                buffers: &[Some(wgpu::VertexBufferLayout { array_stride: 16, step_mode: wgpu::VertexStepMode::Vertex, attributes: &wgpu::vertex_attr_array![0 => Float32x3, 1 => Unorm8x4] })],
            },
            primitive: wgpu::PrimitiveState { topology: wgpu::PrimitiveTopology::LineList, ..Default::default() },
            depth_stencil: Some(wgpu::DepthStencilState { format: DEPTH, depth_write_enabled: Some(false), depth_compare: Some(wgpu::CompareFunction::LessEqual), stencil: Default::default(), bias: Default::default() }),
            multisample,
            fragment: Some(wgpu::FragmentState { module: &shader, entry_point: Some("line_dot"), compilation_options: Default::default(), targets: &[Some(PICTURE.into())] }),
            multiview_mask: None,
            cache: None,
        });

        let fade_pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("fade"),
            layout: Some(&line_layout),
            vertex: wgpu::VertexState { module: &shader, entry_point: Some("fade_corner"), compilation_options: Default::default(), buffers: &[] },
            primitive: Default::default(),
            depth_stencil: Some(wgpu::DepthStencilState { format: DEPTH, depth_write_enabled: Some(false), depth_compare: Some(wgpu::CompareFunction::Always), stencil: Default::default(), bias: Default::default() }),
            multisample,
            fragment: Some(wgpu::FragmentState { module: &shader, entry_point: Some("fade_dot"), compilation_options: Default::default(), targets: &[Some(wgpu::ColorTargetState { format: PICTURE, blend: Some(wgpu::BlendState::ALPHA_BLENDING), write_mask: wgpu::ColorWrites::ALL })] }),
            multiview_mask: None,
            cache: None,
        });

        let skies = std::iter::once(&project.sky).chain(project.levels.iter().map(|l| &l.sky)).map(|sky| Ok(match sky {
            None => None,
            Some(name) => {
                let view = read(name)?;
                let [t, s] = texture_and_sampler(1);
                let sky_layout = layout(&[t, s]);
                let smooth = device.create_sampler(&wgpu::SamplerDescriptor { address_mode_u: wgpu::AddressMode::Repeat, ..Default::default() });
                let group = device.create_bind_group(&wgpu::BindGroupDescriptor {
                    label: None,
                    layout: &sky_layout,
                    entries: &[wgpu::BindGroupEntry { binding: 1, resource: wgpu::BindingResource::TextureView(&view) }, wgpu::BindGroupEntry { binding: 2, resource: wgpu::BindingResource::Sampler(&smooth) }],
                });
                let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor { label: None, bind_group_layouts: &[Some(&world_layout), Some(&sky_layout)], immediate_size: 0 });
                Some((flat(&device, &shader, &layout, "sky_corner", "sky_dot", PICTURE, true, count), group))
            }
        })).collect::<Result<Vec<_>, String>>()?;

        let [wide, high] = project.size;
        let target = |format, usage, sample_count| {
            device.create_texture(&wgpu::TextureDescriptor {
                label: None,
                size: wgpu::Extent3d { width: wide, height: high, depth_or_array_layers: 1 },
                mip_level_count: 1,
                sample_count,
                dimension: wgpu::TextureDimension::D2,
                format,
                usage,
                view_formats: &[],
                texture_binding_view_dimension: None,
            })
        };
        let picture = target(PICTURE, wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_SRC, 1);
        let rough = (count > 1).then(|| target(PICTURE, wgpu::TextureUsages::RENDER_ATTACHMENT, count).create_view(&Default::default()));
        let depth = target(DEPTH, wgpu::TextureUsages::RENDER_ATTACHMENT, count).create_view(&Default::default());

        let squares = squares(&device, 64);
        let mut made = Renderer {
            squares,
            size: project.size,
            drawn: 0,
            shapes: vec![],
            seats: HashMap::new(),
            lamp_of: HashMap::new(),
            pictures,
            quad: 0,
            look_layout,
            places,
            lights: ((-1, 0), vec![]),
            skins: skins(&device, 1 << 18),
            shelves: vec![],
            open: Default::default(),
            samplers,
            rough,
            line_pipeline,
            fade_pipeline,
            soft: plain,
            corners: vec![],
            meshes: vec![],
            looks,
            pipelines,
            skies,
            world,
            world_group,
            picture_view: picture.create_view(&Default::default()),
            picture,
            depth,
            show: None,
            over: None,
            device,
            queue,
        };
        // A square for billboards: 1 to each side of its middle, its front towards the camera
        let corner = |x: f32, y: f32| Corner { place: [x - 0.5, y - 0.5, 0.0], normal: [0.0, 0.0, -1.0], uv: [x, 1.0 - y], colour: [255; 4] };
        made.quad = made.add_mesh(&[corner(0.0, 0.0), corner(0.0, 1.0), corner(1.0, 1.0), corner(1.0, 0.0)], &[0, 2, 1, 0, 3, 2], false);
        let mut known: HashMap<&str, usize> = HashMap::new();
        for thing in &project.things {
            let data = || {
                let name = thing.file.as_deref().ok_or_else(|| format!("{} has no file", thing.name))?;
                take(files, name).map(|data| (name, data)).ok_or_else(|| format!("the model {name} is missing"))
            };
            let shape = match thing.shape.as_str() {
                "model" => {
                    // A file is only asked for once: afterwards a browser doesn't have it any more
                    Shape::Mesh(match thing.file.as_deref().and_then(|name| known.get(name)) {
                        Some(&n) => n,
                        None => {
                            let (name, data) = data()?;
                            let model = read_ply(&data).map_err(|p| format!("{name}: {p}"))?;
                            let n = made.add_mesh(&model.corners, &model.triangles, false);
                            known.insert(name, n);
                            n
                        }
                    })
                }
                "figure" => {
                    let (name, data) = data()?;
                    let figure = Figure::read(&data).map_err(|p| format!("{name}: {p}"))?;
                    let n = made.add_mesh(&figure.corners, &figure.triangles, true);
                    Shape::Figure(Box::new(figure), n)
                }
                "billboard" => {
                    let [wide, high] = thing.size.ok_or_else(|| format!("{} has no size", thing.name))?;
                    Shape::Billboard(wide, high)
                }
                "sky" => Shape::Sky,
                "empty" | "light" => Shape::Empty,
                "particles" => Shape::Particles,
                "text" => Shape::Text,
                "water" => {
                    let how = thing.water.as_ref().unwrap();
                    let (corners, tiles) = (wave(how, thing.size.unwrap_or([100.0; 2]), 0.0), how.tiles.max(1));
                    let triangles: Vec<u32> = (0..tiles * tiles).flat_map(|n| {
                        let (a, row) = (n / tiles * (tiles + 1) + n % tiles, tiles + 1);
                        [a, a + row + 1, a + row, a, a + 1, a + row + 1]
                    }).collect();
                    Shape::Water(made.add_mesh(&corners, &triangles, true))
                }
                other => return Err(format!("{} has the unknown shape {other}", thing.name)),
            };
            made.shapes.push(shape);
        }
        made.fill_shelf();
        Ok(made)
    }

    fn fill_shelf(&mut self) {
        let (corners, triangles) = std::mem::take(&mut self.open);
        if triangles.is_empty() { return }
        let buffer = |contents: &[u8], usage| self.device.create_buffer_init(&wgpu::util::BufferInitDescriptor { label: Some("shelf"), contents, usage });
        self.shelves.push((buffer(bytemuck::cast_slice(&corners), wgpu::BufferUsages::VERTEX), buffer(bytemuck::cast_slice(&triangles), wgpu::BufferUsages::INDEX)));
    }

    /// alone: its corners change while the game runs, so it can't share a shelf
    fn add_mesh(&mut self, corners: &[Corner], triangles: &[u32], alone: bool) -> usize {
        let low = corners.iter().fold(Vec3::splat(f32::MAX), |a, c| a.min(c.place.into()));
        let high = corners.iter().fold(Vec3::splat(f32::MIN), |a, c| a.max(c.place.into()));
        let (triangles, pieces) = pieces(corners, triangles);
        if alone || self.open.0.len() + corners.len() > SHELF.0 || self.open.1.len() + triangles.len() > SHELF.1 { self.fill_shelf() }
        let (before, first) = (self.open.0.len() as u32, self.open.1.len() as u32);
        self.open.0.extend_from_slice(corners);
        self.open.1.extend(triangles.iter().map(|n| n + before));
        let shelf = self.shelves.len();
        if alone { self.fill_shelf() }
        self.meshes.push(Mesh {
            shelf,
            first,
            count: triangles.len() as u32,
            middle: (low + high) / 2.0,
            reach: (high - low).length() / 2.0,
            around: (((low + high) / 2.0).length() + (high - low).length() / 2.0) * 1.5,
            low,
            high,
            pieces,
        });
        self.meshes.len() - 1
    }

    /// Pictures that the rules chose for a material
    fn load(&mut self, world: &mut World) {
        for drawn in std::mem::take(&mut world.drawn) {
            let (n, name) = match drawn {
                Drawn::Picture(n, name) => (n, name),
                Drawn::Values(n) => {
                    if world.project.materials[n].shader.is_some() { self.queue.write_buffer(&self.looks[n].numbers, OWN as u64 * 4, bytemuck::cast_slice(&crate::own::numbers(&world.project.materials[n].values))) }
                    continue;
                }
            };
            let live = drawn_again(&name);
            if live || !self.pictures.contains_key(&name) {
                let read = World::read_file(&world.files, &name).ok_or_else(|| "it is missing".to_string()).and_then(|data| read_picture(&self.device, &self.queue, &data));
                match read {
                    Ok(view) => { self.pictures.insert(name.clone(), view); }
                    Err(problem) => { log::error!("the picture {name} can't be shown: {problem}"); continue }
                }
            }
            let look = &mut self.looks[n];
            look.group = look_group(&self.device, &self.look_layout, &look.numbers, &self.pictures[&name], &self.samplers[look.dots]);
        }
    }

    /// Draws the world into the small picture
    pub fn draw(&mut self, encoder: &mut wgpu::CommandEncoder, world: &mut World) {
        self.load(world);
        let (at, ahead) = world.seen_from();
        crate::mirror::reflect(world, at);
        crate::attach::settle(world);
        let project = &world.project;
        // x to the right, y up, z away from the camera
        let right = Vec3::Y.cross(ahead).try_normalize().unwrap_or(Vec3::X);
        let up = ahead.cross(right);
        let view = Mat4::from_cols_array(&[right.x, up.x, ahead.x, 0.0, right.y, up.y, ahead.y, 0.0, right.z, up.z, ahead.z, 0.0, -right.dot(at), -up.dot(at), -ahead.dot(at), 1.0]);
        // Panels stay where they are on the screen, also while the camera turns
        let with_camera = (world.part < 1.0).then(|| {
            let (at, ahead) = (world.camera().at, (world.target - world.camera().at).try_normalize().unwrap_or(Vec3::Z));
            let right = Vec3::Y.cross(ahead).try_normalize().unwrap_or(Vec3::X);
            view.inverse() * Mat4::from_cols(right.extend(0.0), ahead.cross(right).extend(0.0), ahead.extend(0.0), at.extend(1.0)).inverse()
        });
        let (near, far) = (1.0, world.far);
        let tall = 1.0 / (world.view.to_radians() / 2.0).tan();
        let wide = tall * self.size[1] as f32 / self.size[0] as f32;
        let q = far / (far - near);
        let projection = Mat4::from_cols_array(&[wide, 0.0, 0.0, 0.0, 0.0, tall, 0.0, 0.0, 0.0, 0.0, q, 1.0, 0.0, 0.0, -q * near, 0.0]);
        let [r, g, b] = project.background.map(|c| c / 255.0);
        let [start, end] = project.fog.unwrap_or([0.0, 1.0]);
        // Eight lamps. If there are more, those that reach nearest to the camera
        if self.lights.0 != (world.next_number(), world.level) {           // Only new things can bring new lamps
            self.lights = ((world.next_number(), world.level), world.things.iter().filter(|(_, t)| t.light.is_some()).map(|(id, _)| *id).collect());
        }
        let mut lit: Vec<_> = self.lights.1.iter().filter_map(|id| world.things.get(id)).filter(|t| t.visible).filter_map(|t| t.light.as_ref().map(|l| (t, l))).collect();
        let overhead: Vec<Vec3> = lit.iter().filter(|(_, l)| !l.sun).map(|(t, _)| t.at).collect();
        if lit.len() > 8 {
            let far = |(t, l): &(&Thing, &crate::project::Light)| if l.sun { f32::MIN } else { t.at.distance(at) - l.reach };
            lit.sort_by(|a, b| far(a).total_cmp(&far(b)));
            lit.truncate(8);
        }
        let mut lamps = [[0.0; 4]; 32];
        for (n, (thing, lamp)) in lit.iter().enumerate() {
            let (Vec3 { x, y, z }, [r, g, b]) = (thing.at, lamp.colour.map(|c| c / 255.0));
            let way = thing.matrix().transform_vector3(Vec3::Z).try_normalize().unwrap_or(Vec3::Z);
            let kind = if lamp.sun { 2.0 } else if lamp.cone > 0.0 { 1.0 } else { 0.0 };
            let edge = (lamp.cone.to_radians() / 2.0).cos();
            lamps[n * 4..n * 4 + 4].copy_from_slice(&[[x, y, z, lamp.reach * 1.25], [r, g, b, 0.9], [way.x, way.y, way.z, kind], [(lamp.cone.to_radians() * 0.35).cos().max(edge + 0.001), edge, lamp.moving as u8 as f32, 0.0]]);
        }
        let [ar, ag, ab] = project.ambient.map(|c| c / 255.0);
        let numbers = WorldNumbers {
            view: view.to_cols_array_2d(),
            projection: projection.to_cols_array_2d(),
            fog_colour: [r * 31.0, g * 31.0, b * 31.0, 0.0],
            size: self.size.map(|v| v as f32),
            near: start,
            deep: (end - start).max(1.0),
            most: if project.fog.is_some() { 13.0 } else { 0.0 },
            haze: world.haze(),
            bright: BRIGHT,
            time: (world.time as f32) + (world.part - 1.0) * TICK,
            ambient: [ar, ag, ab, lit.len() as f32],
            lamps,
            eye: [at.x, at.y, at.z, 0.0],
            fade: world.fade,
        };
        self.queue.write_buffer(&self.world, 0, bytemuck::bytes_of(&numbers));
        // What can be seen: solid surfaces first, then what lies over them, the farthest first
        let (side, top) = ((1.0 + 1.0 / (wide * wide)).sqrt(), (1.0 + 1.0 / (tall * tall)).sqrt());
        let mut seen: Vec<(bool, i64, usize, i64, usize, ThingNumbers)> = vec![];
        self.seats.retain(|id, _| world.things.contains_key(id));
        for (&id, thing) in world.things.iter().filter(|(id, t)| t.visible && **id != CAMERA) {
            let (Some(kind), Some(look)) = (thing.kind, thing.material) else { continue };
            // Most of a city can't be seen. A rough look tells that, before anything is worked out exactly
            if let (Shape::Mesh(n) | Shape::Figure(_, n), None) = (&self.shapes[kind], thing.fixed) {
                let mesh = &self.meshes[*n];
                let around = mesh.around * thing.scale.abs().max_element() + 12.0;           // And it may have moved in this tick
                let there = view.transform_point3(thing.at);
                if !self.looks[look].way.is_flat() && (there.z < near - around || there.z > far + around || (there.x.abs() - there.z / wide) / side > around || (there.y.abs() - there.z / tall) / top > around) { continue }
            }
            let place = match with_camera {
                Some(turn) if self.looks[look].way.is_flat() => turn * thing.matrix(),
                _ => thing.matrix_between(world.part),
            };
            let here = place.w_axis.truncate();
            let loose = matches!(self.shapes[kind], Shape::Particles | Shape::Text);
            if loose {
                let (known, dots) = (&project.things[kind], 2.0 / (tall * self.size[1] as f32));
                self.corners.clear();
                if let (Some(cloud), Some(how)) = (&thing.cloud, &known.particles) {
                    fly(cloud, how, self.looks[look].way, self.soft, [right, up, ahead], at, (1.0 - world.part) * TICK, &mut self.corners);
                } else if let (Some(words), Some(letters)) = (&thing.words, &known.text) {
                    let deep = ahead.dot(here - at);
                    if deep > near { write(words, letters, here, right * dots * deep * thing.scale.x, up * dots * deep * thing.scale.y, &mut self.corners) }
                }
                if self.corners.is_empty() { continue }
            }
            let (n, matrix) = match &self.shapes[kind] {
                Shape::Particles | Shape::Text => (self.quad, Mat4::IDENTITY),
                Shape::Water(n) => (*n, place),
                Shape::Mesh(n) | Shape::Figure(_, n) => (*n, place),
                Shape::Sky | Shape::Empty => continue,
                Shape::Billboard(w, h) => (self.quad, Mat4::from_cols((right * *w).extend(0.0), (up * *h).extend(0.0), Vec4::new(ahead.x, ahead.y, ahead.z, 0.0), here.extend(1.0))),
            };
            let (mesh, way) = (&self.meshes[n], self.looks[look].way);
            let deep = if loose { ahead.dot(here - at) } else { 0.0 };
            let big = [matrix.x_axis, matrix.y_axis, matrix.z_axis].map(|a| a.length()).into_iter().fold(0.0, f32::max);
            let wider = if matches!(self.shapes[kind], Shape::Figure(..)) || self.looks[look].moves { 1.5 } else { 1.0 };           // Arms and legs reach out
            let waves = project.things[kind].water.as_ref().map_or(0.0, |w| w.waves);
            let (middle, reach) = (view.transform_point3(matrix.transform_point3(mesh.middle)), (mesh.reach + waves) * big * wider);
            if !loose && !way.is_flat() && (middle.z < near - reach || middle.z > far + reach || (middle.x.abs() - middle.z / wide) / side > reach || (middle.y.abs() - middle.z / tall) / top > reach) {
                continue;
            }
            // Far away and smaller than a dot of the picture
            if !loose && !way.is_flat() && middle.z > reach && reach / middle.z * tall * (self.size[1] as f32) < 0.7 {
                continue;
            }
            let known = &project.things[kind];
            if let Some(within) = known.within {              // From the camera to its nearest side, on the map
                let (low, high) = (mesh.low, mesh.high);
                let away = |at: f32, a: f32, b: f32| (a - at).max(at - b).max(0.0);
                if away(at.x, here.x + low.x, here.x + high.x).hypot(away(at.z, here.z + low.z, here.z + high.z)) > within * world.reach { continue }
            }
            if let (Shape::Water(_), Some(how)) = (&self.shapes[kind], &known.water) {
                self.corners = wave(how, known.size.unwrap_or([100.0; 2]), world.time as f32);
            }
            // Glows and shadows lie on what is there
            let back = if known.scenery || way == Way::Solid { 0.0 } else { -0.0015 };
            let kind_ = [known.scenery, false, !known.bends && !known.scenery, self.looks[look].lit && !known.scenery].map(|v| v as u8 as f32);
            self.sit(id, thing, kind, middle.z);
            let numbers = ThingNumbers { place: matrix.to_cols_array_2d(), kind: [kind_[0], back, kind_[2], kind_[3] + 2.0 * (thing.hidden * 16.0).round()], wind: known.swing.map_or([0.0; 4], |[x, z, seconds]| [x.to_radians(), z.to_radians(), std::f32::consts::TAU / seconds.max(0.1), id as f32 * 0.8]) };
            // Solid surfaces by their look, then what lies over them, the farthest first. Light is added last and in any order,
            // so that the same things can be drawn together. Panels lie over all of it
            let away = (-(if loose { deep } else { middle.z }) * 1024.0) as i64;
            let order = match way { Way::Solid => look as i64, Way::Added => (1 << 40) + look as i64, Way::Panel | Way::Words => (1 << 50) + away, Way::Shade => i64::MIN, Way::Half => away };
            seen.push((way != Way::Solid, order, n, id, look, numbers));
            if let (Some(dark), true) = (known.shadow, middle.z < 320.0) {
                let lamp = world.lamp_near(thing.at, &overhead);
                let kept = self.lamp_of.entry(id).or_insert(lamp);
                *kept = if kept.distance(lamp) > 400.0 { lamp } else { kept.lerp(lamp, 0.08) };        // From one lamp to the next it turns, instead of jumping
                let numbers = ThingNumbers { place: matrix.to_cols_array_2d(), kind: [dark, 0.0, 0.0, 0.0], wind: [kept.x, kept.y, kept.z, here.y + 0.4] };
                seen.push((true, i64::MIN, n, id, self.looks.len() - 1, numbers));
            }
        }
        seen.sort_by(|a, b| (a.0, a.1, a.2, a.3).cmp(&(b.0, b.1, b.2, b.3)));
        self.drawn = seen.len() as u32;
        seen.truncate((ROW * ROWS) as usize);
        let mut all: Vec<ThingNumbers> = seen.iter().map(|s| s.5).collect();
        all.resize(all.len().next_multiple_of(ROW as usize), ThingNumbers::zeroed());
        if !all.is_empty() {
            let rows = all.len() as u32 / ROW;
            let row = ROW * size_of::<ThingNumbers>() as u32;
            self.queue.write_texture(self.places.as_image_copy(), bytemuck::cast_slice(&all), wgpu::TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(row), rows_per_image: None }, wgpu::Extent3d { width: ROW * 6, height: rows, depth_or_array_layers: 1 });
        }
        let mut all: Vec<Corner> = vec![];
        for (.., id, _, _) in &seen {
            let Some(seat) = self.seats.get_mut(id) else { continue };
            if seat.at != u64::MAX { continue }                 // Its shadow came first
            seat.at = (all.len() * size_of::<Corner>()) as u64;
            all.extend_from_slice(&seat.corners);
        }
        let data: &[u8] = bytemuck::cast_slice(&all);
        if data.len() as u64 > self.skins.size() { self.skins = skins(&self.device, (data.len() as u64).next_power_of_two()) }
        if !data.is_empty() { self.queue.write_buffer(&self.skins, 0, data) }
        let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("world"),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                view: self.rough.as_ref().unwrap_or(&self.picture_view),
                depth_slice: None,
                resolve_target: self.rough.as_ref().map(|_| &self.picture_view),
                ops: wgpu::Operations { load: wgpu::LoadOp::Clear(wgpu::Color { r: r as f64, g: g as f64, b: b as f64, a: 1.0 }), store: wgpu::StoreOp::Store },
            })],
            depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment { view: &self.depth, depth_ops: Some(wgpu::Operations { load: wgpu::LoadOp::Clear(1.0), store: wgpu::StoreOp::Discard }), stencil_ops: None }),
            ..Default::default()
        });
        pass.set_bind_group(0, &self.world_group, &[]);
        let sky = world.things.values().any(|t| t.visible && t.kind.is_some_and(|n| matches!(self.shapes[n], Shape::Sky)));
        if let (Some((pipeline, group)), true) = (&self.skies[world.level], sky) {
            pass.set_pipeline(pipeline);
            pass.set_bind_group(1, group, &[]);
            pass.draw(0..3, 0..1);
        }
        let (mut first, mut last) = (0, None);
        let (mut corners_of, mut triangles_of) = (None, None);         // Which buffers the graphics card has in front of it
        while first < seen.len() {
            let (_, _, n, id, look, _) = seen[first];
            let (seat, mesh) = (self.seats.get(&id), &self.meshes[n]);
            // As many of the same model as follow each other
            let mut end = first + 1;
            while seat.is_none() && end < seen.len() && seen[end].2 == n && seen[end].4 == look && !self.seats.contains_key(&seen[end].3) { end += 1 }
            if last != Some(look) {
                let look = &self.looks[look];
                pass.set_pipeline(&self.pipelines[&(look.way, look.both_sides, look.own)]);
                pass.set_bind_group(1, &look.group, &[]);
            }
            last = Some(look);
            let shelf = &self.shelves[mesh.shelf];
            let (skin, from) = match seat { Some(s) => (self.skins.slice(s.at..), (true, id)), None => (shelf.0.slice(..), (false, mesh.shelf as i64)) };
            if corners_of != Some(from) { pass.set_vertex_buffer(0, skin); corners_of = Some(from) }
            let (triangles, from, start, count) = match seat { Some(s) if s.squares > 0 => (&self.squares.0, None, 0, s.squares * 6), _ => (&shelf.1, Some(mesh.shelf), mesh.first, mesh.count) };
            if triangles_of != Some(from) { pass.set_index_buffer(triangles.slice(..), wgpu::IndexFormat::Uint32); triangles_of = Some(from) }
            if end == first + 1 && seat.is_none() && !mesh.pieces.is_empty() {
                // One large model, such as a part of a city: only its pieces in the picture, and those beside each other in the file at once
                let (matrix, mut open) = (Mat4::from_cols_array_2d(&seen[first].5.place), 0..0u32);
                let big = [matrix.x_axis, matrix.y_axis, matrix.z_axis].map(|a| a.length()).into_iter().fold(0.0, f32::max) * if self.looks[look].moves { 1.5 } else { 1.0 };
                for &(begins, many, middle, reach) in &mesh.pieces {
                    let begins = start + begins;
                    let (at, reach) = (view.transform_point3(matrix.transform_point3(middle)), reach * big);
                    if at.z < near - reach || at.z > far + reach || (at.x.abs() - at.z / wide) / side > reach || (at.y.abs() - at.z / tall) / top > reach { continue }
                    if begins == open.end { open.end += many; continue }
                    if !open.is_empty() { pass.draw_indexed(open, 0, first as u32..end as u32) }
                    open = begins..begins + many;
                }
                if !open.is_empty() { pass.draw_indexed(open, 0, first as u32..end as u32) }
            } else {
                pass.draw_indexed(start..start + count, 0, first as u32..end as u32);
            }
            first = end;
        }
        if !world.lines.is_empty() {
            let mut data: Vec<u8> = vec![];
            for (a, b, colour) in &world.lines {
                for end in [a, b] {
                    data.extend_from_slice(bytemuck::cast_slice(end));
                    data.extend([(colour >> 16) as u8, (colour >> 8) as u8, *colour as u8, 255]);
                }
            }
            let buffer = self.device.create_buffer_init(&wgpu::util::BufferInitDescriptor { label: Some("lines"), contents: &data, usage: wgpu::BufferUsages::VERTEX });
            pass.set_pipeline(&self.line_pipeline);
            pass.set_vertex_buffer(0, buffer.slice(..));
            pass.draw(0..world.lines.len() as u32 * 2, 0..1);
        }
        if world.fade[3] > 0.0 {
            pass.set_pipeline(&self.fade_pipeline);
            pass.draw(0..3, 0..1);
        }
    }

    /// Tells the graphics card what a figure does now, or where particles, letters and waves are
    /// deep: how far it is away
    fn sit(&mut self, id: i64, thing: &Thing, kind: usize, deep: f32) {
        if !matches!(self.shapes[kind], Shape::Particles | Shape::Text | Shape::Water(_) | Shape::Figure(..)) { return }
        let seat = self.seats.entry(id).or_insert(Seat { corners: vec![], at: 0, squares: 0, posed: f32::NAN });
        seat.at = u64::MAX;
        if matches!(self.shapes[kind], Shape::Particles | Shape::Text | Shape::Water(_)) {
            std::mem::swap(&mut seat.corners, &mut self.corners);
            if !matches!(self.shapes[kind], Shape::Water(_)) {
                seat.squares = seat.corners.len() as u32 / 4;
                if seat.squares > self.squares.1 { self.squares = squares(&self.device, seat.squares.next_power_of_two()) }
            }
        }
        if let Shape::Figure(figure, _) = &self.shapes[kind] {
            // Far away nobody sees every small step of a movement
            let late = (seat.posed - thing.frame).abs();
            if late.is_nan() || late > if deep > 160.0 { 0.8 } else { 0.0 } {
                figure.pose(thing.frame, &mut seat.corners);
                seat.posed = thing.frame;
            }
        }
    }

    /// Enlarges the picture into a window, with black edges where the shape differs
    pub fn show(&mut self, encoder: &mut wgpu::CommandEncoder, window: &wgpu::TextureView, format: wgpu::TextureFormat, [wide, high]: [u32; 2], crt: f32) {
        if self.show.is_none() {
            let shader = self.device.create_shader_module(wgpu::ShaderModuleDescriptor { label: Some("show"), source: wgpu::ShaderSource::Wgsl(include_str!("ps1.wgsl").into()) });
            let group_layout = self.device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor { label: None, entries: &[&texture_and_sampler(0)[..], &[uniform(2)]].concat() });
            let how = self.device.create_buffer(&wgpu::BufferDescriptor { label: Some("show"), size: 16, usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST, mapped_at_creation: false });
            let sharp = &self.samplers[if self.soft { 3 } else { 1 }];
            let group = self.device.create_bind_group(&wgpu::BindGroupDescriptor {
                label: None,
                layout: &group_layout,
                entries: &[wgpu::BindGroupEntry { binding: 0, resource: wgpu::BindingResource::TextureView(&self.picture_view) }, wgpu::BindGroupEntry { binding: 1, resource: wgpu::BindingResource::Sampler(sharp) }, wgpu::BindGroupEntry { binding: 2, resource: how.as_entire_binding() }],
            });
            let layout = self.device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor { label: None, bind_group_layouts: &[Some(&group_layout)], immediate_size: 0 });
            self.show = Some((flat(&self.device, &shader, &layout, "show_corner", "show_dot", format, false, 1), group, how));
        }
        let (pipeline, group, how) = self.show.as_ref().unwrap();
        let (group, size) = self.over.as_ref().map_or((group, self.size), |(group, size)| (group, *size));
        let scale = (wide as f32 / size[0] as f32).min(high as f32 / size[1] as f32);
        let (w, h) = (size[0] as f32 * scale, size[1] as f32 * scale);
        self.queue.write_buffer(how, 0, bytemuck::cast_slice(&[if self.over.is_some() { 0.0 } else { crt }, w, h, 0.0f32]));       // A page of the reporter is flat
        let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("show"),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment { view: window, depth_slice: None, resolve_target: None, ops: wgpu::Operations { load: wgpu::LoadOp::Clear(wgpu::Color::BLACK), store: wgpu::StoreOp::Store } })],
            ..Default::default()
        });
        pass.set_viewport((wide as f32 - w) / 2.0, (high as f32 - h) / 2.0, w, h, 0.0, 1.0);
        pass.set_pipeline(pipeline);
        pass.set_bind_group(0, group, &[]);
        pass.draw(0..3, 0..1);
    }

    /// Shows this page in the window from now on, or the game's picture again. Only after show() was called once
    pub fn lay_over(&mut self, page: Option<(&[u8], [u32; 2])>) {
        let (Some((dots, [width, height])), Some((pipeline, _, shown))) = (page, &self.show) else { return self.over = None };
        let how = wgpu::TextureDescriptor {
            label: Some("page"), size: wgpu::Extent3d { width, height, depth_or_array_layers: 1 }, mip_level_count: 1, sample_count: 1, dimension: wgpu::TextureDimension::D2,
            format: PICTURE, usage: wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_DST, view_formats: &[], texture_binding_view_dimension: None,
        };
        let view = self.device.create_texture_with_data(&self.queue, &how, wgpu::util::TextureDataOrder::LayerMajor, dots).create_view(&Default::default());
        let group = self.device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("page"),
            layout: &pipeline.get_bind_group_layout(0),
            entries: &[wgpu::BindGroupEntry { binding: 0, resource: wgpu::BindingResource::TextureView(&view) }, wgpu::BindGroupEntry { binding: 1, resource: wgpu::BindingResource::Sampler(&self.samplers[3]) }, wgpu::BindGroupEntry { binding: 2, resource: shown.as_entire_binding() }],
        });
        self.over = Some((group, [width, height]));
    }

    /// If the rules asked for one: width, height, then red, green and blue from the bottom row up, as engine/python/rules.py wants it
    #[cfg(not(target_arch = "wasm32"))]
    pub fn keep_screenshot(&self) {
        let Some(path) = crate::rules::with(|world| world.screenshot.take()) else { return };
        let [wide, high] = self.size;
        let done = self.read_picture().and_then(|data| {
            let mut out: Vec<u8> = [wide.to_le_bytes(), high.to_le_bytes()].concat();
            out.extend(data.chunks(wide as usize * 4).rev().flat_map(|row| row.chunks(4)).flat_map(|c| [c[0], c[1], c[2]]));
            std::fs::write(&path, out).map_err(|p| p.to_string())
        });
        if let Err(problem) = done { log::error!("no screenshot in {path}: {problem}") }
    }

    /// The finished small picture as rows of red, green, blue and alpha. Not in a browser, where nobody can wait for it
    #[cfg(not(target_arch = "wasm32"))]
    pub fn read_picture(&self) -> Result<Vec<u8>, String> {
        let reading = self.start_reading();
        self.finish_reading(&reading).unwrap_or(Err("the graphics card didn't answer".into()))
    }

    /// Asks for the small picture as it is now
    pub fn start_reading(&self) -> Reading {
        let [wide, high] = self.size;
        let row = (wide * 4).div_ceil(256) * 256;
        let buffer = self.device.create_buffer(&wgpu::BufferDescriptor { label: None, size: (row * high) as u64, usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ, mapped_at_creation: false });
        let mut encoder = self.device.create_command_encoder(&Default::default());
        encoder.copy_texture_to_buffer(
            self.picture.as_image_copy(),
            wgpu::TexelCopyBufferInfo { buffer: &buffer, layout: wgpu::TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(row), rows_per_image: None } },
            wgpu::Extent3d { width: wide, height: high, depth_or_array_layers: 1 },
        );
        self.queue.submit([encoder.finish()]);
        let (tell, done) = std::sync::mpsc::channel();
        buffer.slice(..).map_async(wgpu::MapMode::Read, move |how| { let _ = tell.send(how); });
        Reading { buffer, done }
    }

    /// The same as rows, or None if it isn't there yet, which only happens in a browser
    pub fn finish_reading(&self, reading: &Reading) -> Option<Result<Vec<u8>, String>> {
        let wait = if cfg!(target_arch = "wasm32") { wgpu::PollType::Poll } else { wgpu::PollType::wait_indefinitely() };
        if let Err(problem) = self.device.poll(wait) { return Some(Err(problem.to_string())) }
        if let Err(problem) = reading.done.try_recv().ok()? { return Some(Err(problem.to_string())) }
        let [wide, high] = self.size.map(|v| v as usize);
        let row = (wide * 4).div_ceil(256) * 256;
        Some(reading.buffer.slice(..).get_mapped_range().map_err(|p| p.to_string()).map(|data| (0..high).flat_map(|y| data[y * row..][..wide * 4].to_vec()).collect()))
    }
}

/// Whether the game draws this picture itself, again and again under the same name, as Panel.draw() and Text._store() in rules.py call it:
/// live-7.tga in a folder on the desktop, /textlive-7.tga in a browser
fn drawn_again(name: &str) -> bool {
    name.rsplit('/').next().is_some_and(|n| n.trim_start_matches("text").starts_with("live-"))
}

/// Why a shader is left out: in the terminal, or in the browser's console
fn say(problem: &str) {
    #[cfg(not(target_arch = "wasm32"))]
    log::error!("a shader is left out. {problem}");
    #[cfg(target_arch = "wasm32")]
    web_sys::console::error_1(&format!("a shader is left out. {problem}").into());
}

/// The game's own shaders, tried by the graphics card itself: a browser's own checker can be stricter than ours, and one bad shader would
/// leave the whole picture black. Those that it refuses are taken from their materials. Games without any don't wait
pub async fn try_shaders(device: &wgpu::Device) {
    let all: Vec<(usize, String)> = crate::rules::with(|w| {
        let base = crate::own::base(&w.project);
        w.project.materials.iter().enumerate().filter_map(|(n, m)| Some((n, crate::own::of(m, &w.files)?.ok()?.check(base).ok()?))).collect()
    });
    for (n, whole) in all {
        let scope = device.push_error_scope(wgpu::ErrorFilter::Validation);
        let _ = device.create_shader_module(wgpu::ShaderModuleDescriptor { label: None, source: wgpu::ShaderSource::Wgsl(whole.into()) });
        if let Some(problem) = scope.pop().await {
            let file = crate::rules::with(|w| w.project.materials[n].shader.take()).unwrap_or_default();
            say(&format!("{file}: {problem}"));
        }
    }
}

/// Room for the corners of what has a shape of its own
fn skins(device: &wgpu::Device, size: u64) -> wgpu::Buffer {
    device.create_buffer(&wgpu::BufferDescriptor { label: Some("skins"), size, usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST, mapped_at_creation: false })
}

/// Four corners each: left below, left above, right above, right below, as seen from the front
fn squares(device: &wgpu::Device, count: u32) -> (wgpu::Buffer, u32) {
    let all: Vec<u32> = (0..count).flat_map(|n| [0, 2, 1, 0, 3, 2].map(|c| n * 4 + c)).collect();
    (device.create_buffer_init(&wgpu::util::BufferInitDescriptor { label: Some("squares"), contents: bytemuck::cast_slice(&all), usage: wgpu::BufferUsages::INDEX }), count)
}

/// The squares of particles, as they were some seconds ago. What is right, up and ahead for the camera
fn fly(cloud: &Cloud, how: &Particles, way: Way, soft: bool, [right, up, ahead]: [Vec3; 3], camera: Vec3, ago: f32, out: &mut Vec<Corner>) {
    let mut all: Vec<_> = cloud.all.iter().map(|p| (ahead.dot(p.at - camera), p)).filter(|(deep, _)| *deep > 1.0).collect();
    if way != Way::Added { all.sort_by(|a, b| b.0.total_cmp(&a.0)) }
    for (_, p) in all {
        let left = p.left(how);
        // Light gets darker. What lies over the world gets more transparent, or smaller where the console couldn't do that
        let (dark, clear, small) = match way { Way::Added => (left, 1.0, 1.0), Way::Half if soft => (1.0, left, 1.0), _ => (1.0, 1.0, left) };
        let half = p.width(how) / 2.0 * small;
        let (a, b) = ((right * p.angle.cos() + up * p.angle.sin()) * half, (up * p.angle.cos() - right * p.angle.sin()) * half);
        let [r, g, b_] = p.colour.map(|c| (c * dark).clamp(0.0, 255.0) as u8);
        for (x, y) in [(-1.0, -1.0), (-1.0, 1.0), (1.0, 1.0), (1.0, -1.0)] {
            out.push(Corner { place: (p.before(ago) + a * x + b * y).into(), normal: (-ahead).into(), uv: [x / 2.0 + 0.5, 0.5 - y / 2.0], colour: [r, g, b_, (clear * 255.0) as u8] });
        }
    }
}

/// The squares of words around this place. dot: as long as one dot of the letters' picture
fn write(words: &str, how: &Letters, at: Vec3, dot_right: Vec3, dot_up: Vec3, out: &mut Vec<Corner>) {
    let known = |c: char| how.letters.get(&c).or(how.letters.get(&'?'));
    let lines: Vec<&str> = words.split('\n').collect();
    for (row, line) in lines.iter().enumerate() {
        let mut x = -line.chars().filter_map(known).map(|l| l[4]).sum::<f32>() / 2.0;
        let y = (lines.len() as f32 / 2.0 - row as f32) * how.line;
        for [u, v, wide, high, next] in line.chars().filter_map(known) {
            for (a, b) in [(0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 1.0)] {
                out.push(Corner { place: (at + dot_right * (x + wide * a) + dot_up * (y - high * b)).into(), normal: dot_up.cross(dot_right).normalize_or_zero().into(), uv: [(u + wide * a) / how.sheet[0], (v + high * b) / how.sheet[1]], colour: [255; 4] });
            }
            x += next;
        }
    }
}

/// The corners of water at this time: waves from two sides
fn wave(how: &Water, [wide, deep]: [f32; 2], time: f32) -> Vec<Corner> {
    let (tiles, turn) = (how.tiles.max(1), std::f32::consts::TAU);
    let (k, t) = (turn / how.length.max(0.001), time / how.seconds.max(0.001) % 10.0 * turn);
    let mut made = Vec::with_capacity(((tiles + 1) * (tiles + 1)) as usize);
    for row in 0..=tiles {
        for column in 0..=tiles {
            let (u, v) = (column as f32 / tiles as f32, row as f32 / tiles as f32);
            let (x, z) = ((u - 0.5) * wide, (v - 0.5) * deep);
            let (a, b, half) = (x * k + t, z * k + t * 0.8, how.waves / 2.0);
            let normal = Vec3::new(-a.cos() * half * k, 1.0, b.sin() * half * k).normalize();
            made.push(Corner { place: [x, (a.sin() + b.cos()) * half, z], normal: normal.into(), uv: [u * how.repeat, (1.0 - v) * how.repeat], colour: [255; 4] });
        }
    }
    made
}

/// A pipeline that covers the whole picture
fn flat(device: &wgpu::Device, shader: &wgpu::ShaderModule, layout: &wgpu::PipelineLayout, corner: &str, dot: &str, format: wgpu::TextureFormat, deep: bool, count: u32) -> wgpu::RenderPipeline {
    device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
        label: Some(corner),
        layout: Some(layout),
        vertex: wgpu::VertexState { module: shader, entry_point: Some(corner), compilation_options: Default::default(), buffers: &[] },
        primitive: Default::default(),
        depth_stencil: deep.then(|| wgpu::DepthStencilState { format: DEPTH, depth_write_enabled: Some(false), depth_compare: Some(wgpu::CompareFunction::Always), stencil: Default::default(), bias: Default::default() }),
        multisample: wgpu::MultisampleState { count, ..Default::default() },
        fragment: Some(wgpu::FragmentState { module: shader, entry_point: Some(dot), compilation_options: Default::default(), targets: &[Some(format.into())] }),
        multiview_mask: None,
        cache: None,
    })
}

fn look_group(device: &wgpu::Device, layout: &wgpu::BindGroupLayout, numbers: &wgpu::Buffer, view: &wgpu::TextureView, dots: &wgpu::Sampler) -> wgpu::BindGroup {
    device.create_bind_group(&wgpu::BindGroupDescriptor {
        label: None,
        layout,
        entries: &[
            wgpu::BindGroupEntry { binding: 0, resource: numbers.as_entire_binding() },
            wgpu::BindGroupEntry { binding: 1, resource: wgpu::BindingResource::TextureView(view) },
            wgpu::BindGroupEntry { binding: 2, resource: wgpu::BindingResource::Sampler(dots) },
        ],
    })
}

/// A .png file, or the plain .tga files that the rules draw
fn read_picture(device: &wgpu::Device, queue: &wgpu::Queue, data: &[u8]) -> Result<wgpu::TextureView, String> {
    if data.len() > 18 && data[..3] == [0, 0, 2] && data[16] == 32 {
        let (wide, high) = (data[12] as usize | (data[13] as usize) << 8, data[14] as usize | (data[15] as usize) << 8);
        let dots = data.get(18..18 + wide * high * 4).filter(|d| !d.is_empty()).ok_or("the file ends too early")?;
        let rows: Box<dyn Iterator<Item = &[u8]>> = if data[17] & 0x20 != 0 { Box::new(dots.chunks(wide * 4)) } else { Box::new(dots.chunks(wide * 4).rev()) };
        let turned: Vec<u8> = rows.flat_map(|row| row.chunks(4)).flat_map(|c| [c[2], c[1], c[0], c[3]]).collect();
        return Ok(texture(device, queue, wide as u32, high as u32, &turned));
    }
    let image = image::load_from_memory(data).map_err(|p| p.to_string())?.to_rgba8();
    Ok(texture(device, queue, image.width(), image.height(), &image))
}

/// A picture with smaller copies of itself for what is far away, each half as large as the one before
fn texture(device: &wgpu::Device, queue: &wgpu::Queue, width: u32, height: u32, data: &[u8]) -> wgpu::TextureView {
    let levels = width.max(height).ilog2() + 1;
    let (mut all, mut last, mut wide, mut high) = (data.to_vec(), data.to_vec(), width as usize, height as usize);
    for _ in 1..levels {
        let (w, h) = ((wide / 2).max(1), (high / 2).max(1));
        let mut next = Vec::with_capacity(w * h * 4);
        for y in 0..h {
            for x in 0..w {
                for c in 0..4 {
                    let one = |i: usize, j: usize| last[((y * 2 + j).min(high - 1) * wide + (x * 2 + i).min(wide - 1)) * 4 + c] as u32;
                    next.push(((one(0, 0) + one(1, 0) + one(0, 1) + one(1, 1) + 2) / 4) as u8);
                }
            }
        }
        all.extend(&next);
        (last, wide, high) = (next, w, h);
    }
    device
        .create_texture_with_data(
            queue,
            &wgpu::TextureDescriptor {
                label: None,
                size: wgpu::Extent3d { width, height, depth_or_array_layers: 1 },
                mip_level_count: levels,
                sample_count: 1,
                dimension: wgpu::TextureDimension::D2,
                format: PICTURE,
                usage: wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_DST,
                view_formats: &[],
                texture_binding_view_dimension: None,
            },
            wgpu::util::TextureDataOrder::LayerMajor,
            &all,
        )
        .create_view(&Default::default())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn large_models_come_in_pieces() {
        let corner = |x: f32, z: f32| Corner { place: [x, 0.0, z], normal: [0.0; 3], uv: [0.0; 2], colour: [255; 4] };
        let corners: Vec<Corner> = (0..3000).flat_map(|n| { let (x, z) = ((n % 60) as f32 * 20.0, (n / 60) as f32 * 20.0); [corner(x, z), corner(x, z + 1.0), corner(x + 1.0, z)] }).collect();
        let triangles: Vec<u32> = (0..9000).collect();
        let (sorted, found) = pieces(&corners, &triangles);
        assert!(found.len() > 50 && found.iter().all(|p| p.3 < 100.0));
        assert_eq!(found.iter().map(|p| p.1).sum::<u32>(), 9000);
        let mut all = sorted.clone();
        all.sort();
        assert_eq!(all, triangles);
        assert!(pieces(&corners[..30], &triangles[..30]).1.is_empty());
    }

    #[test]
    fn letters_and_waves() {
        let how: Letters = serde_json::from_str(r#"{"words": "", "line": 10, "sheet": [100, 50], "letters": {"a": [0, 0, 5, 10, 6], "?": [5, 0, 5, 10, 6]}}"#).unwrap();
        let mut out = vec![];
        write("aa\n\u{4e00}", &how, Vec3::new(0.0, 100.0, 0.0), Vec3::X, Vec3::Y, &mut out);
        assert_eq!((out.len(), out[0].place, out[2].place), (12, [-6.0, 100.0, 0.0], [-1.0, 110.0, 0.0]));
        let how = Water { waves: 2.0, length: 50.0, seconds: 2.0, tiles: 10, repeat: 1.0 };
        let made = wave(&how, [100.0, 60.0], 0.3);
        assert!(made.len() == 121 && made.iter().all(|c| c.place[1].abs() <= 2.0 && c.normal[1] > 0.5));
    }

    #[test]
    fn drawn_pictures_change() {
        assert!(drawn_again("/textlive-12.tga") && drawn_again("/tmp/lapix1/live-12.tga") && drawn_again("live-3.tga"));
        assert!(!drawn_again("art/texture.png") && !drawn_again("art/deliver-1.png") && !drawn_again("/text5-2.tga"));
    }

    #[test]
    fn the_shader_is_right() {
        for text in [include_str!("ps1.wgsl"), include_str!("modern.wgsl")] {
            let module = wgpu::naga::front::wgsl::parse_str(text).unwrap_or_else(|p| panic!("{}", p.emit_to_string(text)));
            wgpu::naga::valid::Validator::new(Default::default(), Default::default()).validate(&module).unwrap_or_else(|p| panic!("{}", p.emit_to_string(text)));
        }
    }
}
