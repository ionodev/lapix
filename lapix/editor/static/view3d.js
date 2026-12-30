// Draws a 3D frame as the engine does: left-handed, x right, y up, z away; light is worked out at every dot.
// Matrices have a thing's axes as rows, so a place times a matrix gives where it ends up.
import {picture_address, send, tell} from "/static/common.js";

const rad = Math.PI / 180;
export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const times = (a, n) => [a[0] * n, a[1] * n, a[2] * n], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const long = a => Math.hypot(...a), unit = a => times(a, 1 / (long(a) || 1));

export function turning([x, y, z]) {
  const [cx, sx, cy, sy, cz, sz] = [x, y, z].flatMap(a => [Math.cos(a * rad), Math.sin(a * rad)]);
  return [[cy * cz, cy * sz, -sy], [sx * sy * cz - cx * sz, sx * sy * sz + cx * cz, sx * cy], [cx * sy * cz + sx * sz, cx * sy * sz - sx * cz, cx * cy]];
}
export function angles(rows) {                          // The other way round
  const y = Math.asin(Math.min(1, Math.max(-1, -rows[0][2])));
  const flat = Math.abs(rows[0][2]) > .99999;
  const x = flat ? Math.atan2(-rows[2][1], rows[1][1]) : Math.atan2(rows[1][2], rows[2][2]), z = flat ? 0 : Math.atan2(rows[0][1], rows[0][0]);
  return [x / rad, y / rad, z / rad];
}
export const row_times = (v, rows) => add(add(times(rows[0], v[0]), times(rows[1], v[1])), times(rows[2], v[2]));
export const rows_times = (a, b) => a.map(row => row_times(row, b));
export function around(axis, angle) {                   // Turning around one of the world's axes
  const turned = [0, 0, 0]; turned[axis] = angle; return turning(turned);
}
export function place(at, turned, scale) {
  const [x, y, z] = turning(turned).map((row, n) => times(row, scale[n]));
  return [...x, 0, ...y, 0, ...z, 0, ...at, 1];
}
export const transform = (m, v, w = 1) => [0, 1, 2].map(n => v[0] * m[n] + v[1] * m[n + 4] + v[2] * m[n + 8] + w * m[n + 12]);
export function multiply(a, b) {
  const made = new Array(16).fill(0);
  for (let r = 0; r < 4; ++r) for (let c = 0; c < 4; ++c) for (let n = 0; n < 4; ++n) made[r * 4 + c] += a[r * 4 + n] * b[n * 4 + c];
  return made;
}
function inverse(m) {                                   // Of a place: axes and a position
  const [a, b, c] = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]], size = dot(a, cross(b, c)) || 1e-12;
  const [x, y, z] = [cross(b, c), cross(c, a), cross(a, b)].map(v => times(v, 1 / size));
  const made = [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0], t = [m[12], m[13], m[14]];
  return [...made, -dot(t, x), -dot(t, y), -dot(t, z), 1];
}

const LIGHTS = 8;
const CORNERS = `#version 300 es
layout(location=0) in vec3 place; layout(location=1) in vec3 normal; layout(location=2) in vec2 spot; layout(location=3) in vec4 tint;
uniform mat4 world, screen; uniform vec3 eye;
out vec4 painted; out vec3 n, at; out vec2 uv; out float far;
void main() {
  vec4 there = world * vec4(place, 1.); gl_Position = screen * there; at = there.xyz; uv = spot; far = distance(at, eye);
  n = transpose(inverse(mat3(world))) * normal; painted = tint;
}`;
// The same sums as in engine/src/modern.wgsl: the picture, the colour of the material and the colours in the corners, all times the light
const SURFACE = `#version 300 es
precision highp float;
in vec4 painted; in vec3 n, at; in vec2 uv; in float far; out vec4 made;
uniform vec3 eye, ambient, colour, glow; uniform float shiny; uniform bool lit, given; uniform vec3 light_here; uniform int count;
uniform vec4 lamps[${LIGHTS}], ways[${LIGHTS}]; uniform vec3 lampColours[${LIGHTS}]; uniform vec2 edges[${LIGHTS}];
uniform sampler2D picture; uniform bool pictured, cutout; uniform vec3 fogColour; uniform vec2 fog; uniform vec4 mark;
// Where the light of a lamp comes from, and how much of it gets here. ways.w: 0 to all sides, 1 a cone, 2 the sun
vec4 from_lamp(int i) {
  if (ways[i].w > 1.5) return vec4(-ways[i].xyz, 1.);
  vec3 away = lamps[i].xyz - at; float d = max(length(away), .001), reach = lamps[i].w;
  float cone = ways[i].w > .5 ? smoothstep(edges[i].y, edges[i].x, dot(-away / d, ways[i].xyz)) : 1.;
  return vec4(away / d, min(reach / d, 1.5) * clamp((1. - d / reach) * 4., 0., 1.) * cone);
}
void main() {
  vec4 c = vec4(painted.rgb * colour, 1.); if (pictured) c *= texture(picture, uv);
  if (cutout && c.a < .5) discard;
  vec3 light = vec3(1.), shine = vec3(0.);
  // Known for the whole thing. A corner with 254 as its alpha shines by itself
  if (given) { if (abs(painted.a * 255. - 254.) > .5) light = light_here; }
  else if (lit) {
    vec3 up = normalize(n), back = normalize(eye - at); light = ambient;
    for (int i = 0; i < count; ++i) {
      vec4 lamp = from_lamp(i); float facing = max(dot(up, lamp.xyz), 0.);
      light += lampColours[i] * facing * lamp.w;
      if (shiny > 0. && facing > 0.) shine += lampColours[i] * pow(max(dot(up, normalize(lamp.xyz + back)), 0.), shiny) * min(lamp.w, 1.);
    }
    light = min(light, 1.);
  }
  c.rgb = c.rgb * light + shine + glow;
  if (fog.y > 0.) c.rgb = mix(c.rgb, fogColour, clamp((far - fog.x) / (fog.y - fog.x), 0., 1.));
  made = vec4(mix(c.rgb, mark.rgb, mark.a), c.a);
}`;
const LINE = `#version 300 es
layout(location=0) in vec3 place; uniform mat4 screen; uniform vec3 eye; uniform float fade; uniform vec4 colour; out vec4 c;
void main() { gl_Position = screen * vec4(place, 1.); c = colour; if (fade > 0.) c.a *= clamp(1.2 - distance(place, eye) / fade, 0., 1.); }`;
const FLAT = `#version 300 es
precision highp float; in vec4 c; out vec4 made; void main() { made = c; }`;
const SKY = `#version 300 es
out vec2 at; void main() { at = vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.); gl_Position = vec4(at, .99999, 1.); }`;
const SKY_COLOUR = `#version 300 es
precision highp float; in vec2 at; out vec4 made; uniform sampler2D picture; uniform vec3 right, up, ahead;
void main() { vec3 d = normalize(ahead + right * at.x + up * at.y); made = texture(picture, vec2(.5 + atan(d.x, d.z) / 6.2831853, .5 - asin(d.y) / 3.14159265)); }`;

export class Renderer {
  constructor(canvas, redraw) {
    this.canvas = canvas; this.redraw = redraw; this.meshes = new Map(); this.pictures = new Map();
    const gl = this.gl = canvas.getContext("webgl2", {antialias: true, alpha: false, preserveDrawingBuffer: true});
    if (!gl) throw new Error("This browser has no WebGL 2, which the 3D view needs");
    this.surface = this.program(CORNERS, SURFACE); this.line = this.program(LINE, FLAT); this.sky = this.program(SKY, SKY_COLOUR);
    this.line_corners = gl.createVertexArray(); this.line_data = gl.createBuffer(); this.nothing = gl.createVertexArray();
    gl.bindVertexArray(this.line_corners); gl.bindBuffer(gl.ARRAY_BUFFER, this.line_data); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.SCISSOR_TEST); gl.depthFunc(gl.LEQUAL); gl.frontFace(gl.CW);
    this.board = this.upload([{count: 6, picture: null}], new Float32Array([[-.5, -.5, 0, 1], [-.5, .5, 0, 0], [.5, .5, 1, 0], [-.5, -.5, 0, 1], [.5, .5, 1, 0], [.5, -.5, 1, 1]]
      .flatMap(([x, y, u, v]) => [x, y, 0, 0, 0, -1, u, v])), [-.5, -.5, 0, .5, .5, 0]);
  }

  program(...sources) {
    const gl = this.gl, made = gl.createProgram();
    sources.forEach((source, n) => {
      const part = gl.createShader(n ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
      gl.shaderSource(part, source); gl.compileShader(part);
      if (!gl.getShaderParameter(part, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(part));
      gl.attachShader(made, part);
    });
    gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(made));
    const at = {};
    for (let n = 0; n < gl.getProgramParameter(made, gl.ACTIVE_UNIFORMS); ++n) { const name = gl.getActiveUniform(made, n).name.replace("[0]", ""); at[name] = gl.getUniformLocation(made, name); }
    return {made, at};
  }

  upload(parts, numbers, box, tints = null) {          // 8 numbers for each corner: place, normal, picture
    const gl = this.gl, corners = gl.createVertexArray(), count = numbers.length / 8;
    const buffers = [gl.createBuffer(), ...(tints ? [gl.createBuffer()] : [])];
    gl.bindVertexArray(corners);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffers[0]); gl.bufferData(gl.ARRAY_BUFFER, numbers, gl.STATIC_DRAW);
    [[0, 3, 0], [1, 3, 12], [2, 2, 24]].forEach(([n, size, from]) => { gl.enableVertexAttribArray(n); gl.vertexAttribPointer(n, size, gl.FLOAT, false, 32, from); });
    if (tints) { gl.bindBuffer(gl.ARRAY_BUFFER, buffers[1]); gl.bufferData(gl.ARRAY_BUFFER, tints, gl.STATIC_DRAW); gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, true, 0, 0); }
    else { gl.disableVertexAttribArray(3); }
    gl.bindVertexArray(null);
    return {corners, parts, numbers, count, box, buffers, plain: !tints};
  }

  // The shape of an object: at once if it is known, otherwise null and the frame is drawn again when it is here
  mesh(object) {
    if (object.kind === "billboard") return this.board;
    const {material, solid, colour, animated, waves, ...rest} = object;
    if (rest.kind === "box") delete rest.size;
    const key = JSON.stringify(rest);
    if (!this.meshes.has(key)) {
      this.meshes.set(key, null);
      if ("file" in rest && !rest.file) return null;
      this.fetch(key, rest);
    }
    const found = this.meshes.get(key);
    return found?.problem ? null : found;
  }
  fetch(key, rest) {                                    // The old shape stays until the new one is here
      send("shape", {thing: rest}).then(r => r.arrayBuffer()).then(data => {
        const bytes = new Uint8Array(data), end = bytes.indexOf(10), head = JSON.parse(new TextDecoder().decode(bytes.subarray(0, end)));
        const body = new DataView(data, end + 1), count = body.byteLength / 36, numbers = new Float32Array(count * 8), tints = new Uint8Array(count * 4);
        for (let n = 0; n < count; ++n) {
          for (let k = 0; k < 8; ++k) numbers[n * 8 + k] = body.getFloat32(n * 36 + k * 4, true);
          for (let k = 0; k < 4; ++k) tints[n * 4 + k] = body.getUint8(n * 36 + 32 + k);
        }
        const old = this.meshes.get(key), made = this.upload(head.parts, numbers, head.box, tints); made.frames = head.frames;
        this.meshes.set(key, made); if (old?.corners) this.drop(old); this.redraw(!old);
      }).catch(problem => { if (this.meshes.get(key)?.corners) return; this.meshes.set(key, {problem: problem.message}); tell(problem.message, true); });
  }
  drop(mesh) { for (const b of mesh.buffers) this.gl.deleteBuffer(b); this.gl.deleteVertexArray(mesh.corners); }
  changed(path) {                                       // A model or picture is another one now
    for (const key of this.meshes.keys()) if (JSON.parse(key).file === path) this.fetch(key, JSON.parse(key));
    for (const [key, known] of this.pictures) if (known.path === path) known.load();
  }

  picture(path, {pixels = false, repeat = true} = {}) {
    const key = path + pixels + repeat, gl = this.gl;
    if (!this.pictures.has(key)) {
      const made = gl.createTexture(), known = {made, path, ready: false};
      this.pictures.set(key, known);
      known.load = () => { const image = new Image();
      image.onload = () => {
        gl.bindTexture(gl.TEXTURE_2D, made); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, pixels ? gl.NEAREST : gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, pixels ? gl.NEAREST_MIPMAP_NEAREST : gl.LINEAR_MIPMAP_LINEAR);
        for (const way of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, way, repeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
        gl.generateMipmap(gl.TEXTURE_2D); known.ready = true; this.redraw();
      };
      image.onerror = () => tell("Can't show the picture " + path, true);
      image.src = picture_address(path) + "&" + Date.now(); };
      known.load();
    }
    const known = this.pictures.get(key);
    return known.ready ? known.made : null;
  }
  forget_pictures() { this.pictures.clear(); }

  start(view, world, bright) {                          // view: {rect, screen, eye, right, up, ahead}
    const gl = this.gl, [x, y, w, h] = view.rect, scale = this.canvas.width / this.canvas.clientWidth;
    const box = [x * scale, this.canvas.height - (y + h) * scale, w * scale, h * scale].map(Math.round);
    gl.viewport(...box); gl.scissor(...box);
    const back = view.flat ? [.13, .14, .155] : world.background.map(n => n / 255);
    gl.depthMask(true); gl.clearColor(...back, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    this.view = view; this.world = world; this.bright = bright;
    if (world.sky && !view.flat) {
      const texture = this.picture(world.sky);
      if (texture) {
        gl.useProgram(this.sky.made); gl.bindVertexArray(this.nothing); gl.bindTexture(gl.TEXTURE_2D, texture); gl.disable(gl.CULL_FACE); gl.depthMask(false);
        gl.uniform3fv(this.sky.at.right, times(view.right, view.wide)); gl.uniform3fv(this.sky.at.up, times(view.up, view.high)); gl.uniform3fv(this.sky.at.ahead, view.ahead);
        gl.drawArrays(gl.TRIANGLES, 0, 3); gl.depthMask(true);
      }
    }
  }

  surfaces(items, lamps) {                              // items: {mesh, matrix, material, mark}
    const gl = this.gl, {at, made} = this.surface, view = this.view, world = this.world;
    gl.useProgram(made); gl.uniformMatrix4fv(at.screen, false, view.screen); gl.uniform3fv(at.eye, view.eye);
    gl.uniform3fv(at.fogColour, world.background.map(n => n / 255)); gl.uniform2fv(at.fog, world.fog && !view.flat && !this.bright ? world.fog : [0, 0]);
    const near = this.bright ? [] : [...lamps].sort((a, b) => long(sub(a.at, view.eye)) - long(sub(b.at, view.eye))).slice(0, LIGHTS);
    // Without lights there is one next to the eye
    const all = this.bright ? [{at: add(view.eye, times(view.up, 1e4)).map((n, k) => n - view.ahead[k] * 6e3), reach: 1e9, colour: [255, 255, 255], strong: .45}] : near;
    gl.uniform1i(at.count, all.length);
    if (all.length) {
      gl.uniform4fv(at.lamps, all.flatMap(l => [...l.at, l.reach])); gl.uniform3fv(at.lampColours, all.flatMap(l => l.colour.map(n => n / 255 * (l.strong || 1))));
      // A cone and the sun shine down until somebody turns them
      gl.uniform4fv(at.ways, all.flatMap(l => l.sun || l.cone ? [...unit(place([0, 0, 0], [(l.turned?.[0] ?? 0) + 90, l.turned?.[1] ?? 0, l.turned?.[2] ?? 0], [1, 1, 1]).slice(8, 11)), l.sun ? 2 : 1] : [0, 0, 1, 0]));
      gl.uniform2fv(at.edges, all.flatMap(l => { const wide = (l.cone || 0) * Math.PI / 180, edge = Math.cos(wide / 2); return [Math.max(Math.cos(wide * .35), edge + .001), edge]; }));
    }
    gl.uniform3fv(at.ambient, this.bright ? [.5, .5, .5] : world.ambient.map(n => n / 255));
    const depth = item => dot(sub(item.matrix.slice(12, 15), view.eye), view.ahead);
    const solid = items.filter(i => !["add", "picture"].includes(i.material?.blend)), clear = items.filter(i => !solid.includes(i)).sort((a, b) => depth(b) - depth(a));
    for (const item of [...solid, ...clear]) {
      const m = item.material, blend = m?.blend;
      gl.uniformMatrix4fv(at.world, false, item.matrix); gl.uniform4fv(at.mark, item.mark || [0, 0, 0, 0]);
      if (m && !m.both_sides || !m) gl.enable(gl.CULL_FACE); else gl.disable(gl.CULL_FACE);
      const x = item.matrix; gl.frontFace(dot([x[0], x[1], x[2]], cross([x[4], x[5], x[6]], [x[8], x[9], x[10]])) < 0 ? gl.CCW : gl.CW);
      if (blend === "add" || blend === "picture") { gl.enable(gl.BLEND); gl.depthMask(false); blend === "add" ? gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_COLOR) : gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); }
      else { gl.disable(gl.BLEND); gl.depthMask(true); }
      gl.uniform1i(at.cutout, blend === "cutout" || !m && item.mesh.parts.some(p => p.picture)); gl.uniform1i(at.lit, m ? m.lit : 1);
      gl.uniform1i(at.given, !!item.light); gl.uniform3fv(at.light_here, !item.light || this.bright ? [1, 1, 1] : item.light);
      gl.uniform3fv(at.colour, (m?.colour || [255, 255, 255]).map(n => n / 255)); gl.uniform3fv(at.glow, (m?.glow || [0, 0, 0]).map(n => n / 255)); gl.uniform1f(at.shiny, m?.shiny || 0);
      gl.bindVertexArray(item.mesh.corners);
      if (item.mesh.plain) gl.vertexAttrib4f(3, 1, 1, 1, 1);
      let from = 0;
      for (const part of item.mesh.parts) {
        const path = m ? m.picture : part.picture, texture = path && this.picture(path, m || {});
        gl.uniform1i(at.pictured, !!texture); if (texture) gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.drawArrays(gl.TRIANGLES, from, part.count); from += part.count;
      }
    }
    gl.disable(gl.BLEND); gl.depthMask(true); gl.frontFace(gl.CW);
  }

  lines(points, colour, fade = 0, on_top = false) {
    if (!points.length) return;
    const gl = this.gl, {at, made} = this.line;
    gl.useProgram(made); gl.uniformMatrix4fv(at.screen, false, this.view.screen); gl.uniform3fv(at.eye, this.view.eye); gl.uniform1f(at.fade, fade); gl.uniform4fv(at.colour, colour);
    gl.bindVertexArray(this.line_corners); gl.bindBuffer(gl.ARRAY_BUFFER, this.line_data); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points.flat()), gl.DYNAMIC_DRAW);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); if (on_top) gl.disable(gl.DEPTH_TEST);
    gl.drawArrays(gl.LINES, 0, points.length); gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.disable(gl.BLEND);
  }
}

// One way of looking: through a flying camera, or flat from above, the front or the side
export const SIDES = {top: [[0, -1, 0], [0, 0, 1]], front: [[0, 0, 1], [0, 1, 0]], side: [[-1, 0, 0], [0, 1, 0]]};
export class View {
  constructor(kind) { this.kind = kind; this.at = [0, 60, -140]; this.turned = [-18, 0]; this.middle = [0, 0, 0]; this.size = 250; this.rect = [0, 0, 1, 1]; }
  get flat() { return this.kind !== "3d"; }
  setup(far) {
    const [, , w, h] = this.rect, angle = 72 * rad;                             // As wide as the game's camera
    if (this.flat) {
      const [ahead, up] = SIDES[this.kind]; this.ahead = ahead; this.up = up; this.high = this.size / 2; this.wide = this.high * w / h;
      this.eye = sub(this.middle, times(ahead, 1e4));
    } else {
      const [pitch, yaw] = this.turned.map(a => a * rad);
      this.ahead = [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)]; this.up = [-Math.sin(yaw) * Math.sin(pitch), Math.cos(pitch), -Math.cos(yaw) * Math.sin(pitch)];
      this.high = Math.tan(angle / 2); this.wide = this.high * w / h; this.eye = this.at;
    }
    this.right = cross(this.up, this.ahead);
    const [x, y, z, e] = [this.right, this.up, this.ahead, this.eye], look = [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, e), -dot(y, e), -dot(z, e), 1];
    const n = this.flat ? 1 : .5, f = this.flat ? 2e4 : Math.max(far * 2, 2000), a = 1 / this.wide, b = 1 / this.high;
    this.screen = multiply(look, this.flat ? [a, 0, 0, 0, 0, b, 0, 0, 0, 0, 2 / (f - n), 0, 0, 0, -(f + n) / (f - n), 1] : [a, 0, 0, 0, 0, b, 0, 0, 0, 0, (f + n) / (f - n), 1, 0, 0, -2 * n * f / (f - n), 0]);
  }
  ray(px, py) {                                         // From a point of the page's canvas into the world
    const [x, y, w, h] = this.rect, a = ((px - x) / w * 2 - 1) * this.wide, b = (1 - (py - y) / h * 2) * this.high, side = add(times(this.right, a), times(this.up, b));
    return this.flat ? {from: add(this.eye, side), way: this.ahead} : {from: this.eye, way: unit(add(this.ahead, side))};
  }
  point(p) {                                            // Where a place is on the canvas, or null behind the camera
    const d = sub(p, this.eye), z = dot(d, this.ahead), n = this.flat ? 1 : z; if (n < .05) return null;
    const [x, y, w, h] = this.rect;
    return [x + (dot(d, this.right) / n / this.wide + 1) / 2 * w, y + (1 - dot(d, this.up) / n / this.high) / 2 * h, z];
  }
  unit_at(p) { const h = this.rect[3]; return this.flat ? this.size / h : Math.max(dot(sub(p, this.eye), this.ahead), .5) * this.high * 2 / h; }      // How much one pixel is there
}

// The nearest surface that a ray meets: {far, normal}
export function hit(ray, mesh, matrix, both = false) {
  const back = inverse(matrix), from = transform(back, ray.from), way = transform(back, ray.way, 0), box = mesh.box;
  let near = 0, far = Infinity;
  for (let n = 0; n < 3; ++n) {
    const a = (box[n] - 1e-3 - from[n]) / way[n], b = (box[n + 3] + 1e-3 - from[n]) / way[n];
    if (Number.isNaN(a) || Number.isNaN(b)) continue;
    near = Math.max(near, Math.min(a, b)); far = Math.min(far, Math.max(a, b));
  }
  if (near > far) return null;
  const c = mesh.numbers, flipped = dot(matrix.slice(0, 3), cross(matrix.slice(4, 7), matrix.slice(8, 11))) < 0;
  let best = null;
  for (let n = 0; n < c.length; n += 24) {
    const ax = c[n], ay = c[n + 1], az = c[n + 2], ux = c[n + 8] - ax, uy = c[n + 9] - ay, uz = c[n + 10] - az, vx = c[n + 16] - ax, vy = c[n + 17] - ay, vz = c[n + 18] - az;
    const px = way[1] * vz - way[2] * vy, py = way[2] * vx - way[0] * vz, pz = way[0] * vy - way[1] * vx, size = ux * px + uy * py + uz * pz;
    if (Math.abs(size) < 1e-12 || !both && size < 0) continue;               // Its back
    const tx = from[0] - ax, ty = from[1] - ay, tz = from[2] - az, u = (tx * px + ty * py + tz * pz) / size; if (u < 0 || u > 1) continue;
    const qx = ty * uz - tz * uy, qy = tz * ux - tx * uz, qz = tx * uy - ty * ux, v = (way[0] * qx + way[1] * qy + way[2] * qz) / size; if (v < 0 || u + v > 1) continue;
    const t = (vx * qx + vy * qy + vz * qz) / size;
    if (t > 1e-4 && (!best || t < best.far)) best = {far: t, n};
  }
  if (!best) return null;
  const [a, b, d] = [0, 8, 16].map(k => transform(matrix, [c[best.n + k], c[best.n + k + 1], c[best.n + k + 2]]));
  best.normal = times(unit(cross(sub(b, a), sub(d, a))), flipped ? -1 : 1);
  return best;
}
