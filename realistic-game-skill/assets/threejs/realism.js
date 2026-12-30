// Realism kit for three.js (WebGLRenderer, written and tested on r188). Units are metres, Y is up.
//   const R = await stage({ hdri: 'sky.hdr' });            // renderer, scene, camera, sun, HDR light, shadows, fog
//   scene.add(new Mesh(geo, surface({ map, normalMap, arm, height })));
//   R.start(dt => { ... });                                // corners, shafts, motion blur, bloom, grade
// Every function is independent: take the ones you need. `quality` 0 phone, 1 laptop, 2 desktop.
import * as THREE from 'three';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const NOISE = /* glsl */`
float hash3(vec3 p){ p = fract(p * .1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float vnoise(vec3 p){ vec3 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(mix(hash3(i), hash3(i+vec3(1,0,0)), f.x), mix(hash3(i+vec3(0,1,0)), hash3(i+vec3(1,1,0)), f.x), f.y),
             mix(mix(hash3(i+vec3(0,0,1)), hash3(i+vec3(1,0,1)), f.x), mix(hash3(i+vec3(0,1,1)), hash3(i+vec3(1,1,1)), f.x), f.y), f.z); }
float fbm(vec3 p){ float v = 0., a = .5; for (int i = 0; i < 4; i++) { v += a * vnoise(p); p = p * 2.03 + 7.1; a *= .5; } return v; }`;

// ---------------------------------------------------------------- random and noise
export const random = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
function lattice(x, y, s) { let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(s, 1274126177) | 0; h = Math.imul(h ^ h >>> 13, 1274126177); return ((h ^ h >>> 16) >>> 0) / 4294967295; }
export function noise(x, y, s = 0) { const i = Math.floor(x), j = Math.floor(y); let f = x - i, g = y - j; f = f * f * (3 - 2 * f); g = g * g * (3 - 2 * g); const a = lattice(i, j, s), b = lattice(i + 1, j, s), c = lattice(i, j + 1, s), d = lattice(i + 1, j + 1, s); return a + (b - a) * f + (c - a) * g + (a - b - c + d) * f * g; }
/** Ridged multifractal noise, 0 to about 1: sharp crests and smooth valleys, like eroded mountains. */
export function ridged(x, y, seed = 0, octaves = 7) {
  x += (noise(x * .7, y * .7, seed + 9) - .5) * .8; y += (noise(x * .7, y * .7, seed + 5) - .5) * .8; // warped so ridges wander
  let v = 0, amp = .5, w = 1;
  for (let i = 0; i < octaves; i++) { let s = 1 - Math.abs(noise(x, y, seed + i) * 2 - 1); s *= s * w; w = Math.min(1, s * 2); v += s * amp; x = x * 2.03 + 3.7; y = y * 2.03 + 1.3; amp *= .5; }
  return v;
}

// ---------------------------------------------------------------- light, camera, picture
/** The whole picture pipeline. Returns { renderer, scene, camera, sun, composer, start, render }. */
export async function stage({ canvas, hdri, quality = matchMedia('(pointer: coarse)').matches ? 0 : 2, sunColor = 0xfff0dc, sunPower = 4, sunFrom = [.5, .5, .4], shadowSize = 40, fog = .003, bloom = .3, exposure = 1, ao = 1, aoRadius = .55, fogColor, shafts = .5, blur = .5 } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, powerPreference: 'high-performance' }); // the picture is smoothed in the scene target, not here
  if (!canvas) document.body.appendChild(renderer.domElement);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap; // softened by shadow.radius below
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = exposure;
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(45, 1, .1, 600), from = new THREE.Vector3(...sunFrom).normalize();
  if (hdri) { // HDR image-based light; the lamp is aimed from the photo's brightest pixel so shadows agree with the sky
    const tex = await new HDRLoader().setDataType(THREE.FloatType).loadAsync(hdri), { data, width: W, height: H } = tex.image;
    let best = -1, at = 0;
    for (let i = 0; i < W * H / 2; i++) { const l = data[i * 4] + data[i * 4 + 1] + data[i * 4 + 2]; if (l > best) { best = l; at = i; } }
    const row = Math.floor(at / W), th = (row + .5) / H * Math.PI, ph = ((at % W + .5) / W - .5) * 2 * Math.PI;
    from.set(Math.cos(ph) * Math.sin(th), Math.max(.08, Math.cos(th)), Math.sin(ph) * Math.sin(th)).normalize();
    // The lamp carries the sun, so it is taken out of the ambient light; and skies differ tenfold in brightness, so all are set to about a quarter of the lamp.
    const dim = data.slice(); let mean = 0; const hz = new THREE.Color(0, 0, 0), r0 = Math.floor(H * .46), r1 = Math.floor(H * .5);
    for (let i = 0; i < W * H; i++) { const l = (data[i * 4] + data[i * 4 + 1] + data[i * 4 + 2]) / 3, c = Math.min(1, 4 / Math.max(l, 1e-6)); for (let j = 0; j < 3; j++) dim[i * 4 + j] *= c; if (i < W * H / 2) mean += l * c / (W * H / 2); const y = i / W | 0; if (y >= r0 && y < r1) { hz.r += dim[i * 4]; hz.g += dim[i * 4 + 1]; hz.b += dim[i * 4 + 2]; } }
    const level = sunPower / (4 * Math.PI * Math.max(mean, 1e-3)); hz.multiplyScalar(level / (W * (r1 - r0))); fogColor ??= hz; // fog takes the colour of the horizon, so far hills melt into the sky
    tex.image = { data: dim, width: W, height: H }; tex.needsUpdate = true; scene.environmentIntensity = scene.backgroundIntensity = level;
    tex.mapping = THREE.EquirectangularReflectionMapping;
    const pm = new THREE.PMREMGenerator(renderer);
    scene.environment = pm.fromEquirectangular(tex).texture; scene.background = tex; pm.dispose();
  } else {
    scene.background = new THREE.Color(0x9fb8cf);
    scene.add(new THREE.HemisphereLight(0xbcd4ee, 0x5a4c3a, 1.4));
  }
  const sun = new THREE.DirectionalLight(sunColor, sunPower), s = sun.shadow, k = shadowSize / 2;
  sun.position.copy(from).multiplyScalar(80); sun.castShadow = true; scene.add(sun, sun.target);
  s.mapSize.setScalar([1024, 2048, 4096][quality]); s.radius = 2.5; s.bias = -.0003; s.normalBias = .04;
  Object.assign(s.camera, { left: -k, right: k, top: k, bottom: -k, near: 1, far: 200 });
  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType }));
  const pass = new ScenePass(scene, camera, { sun: from, fog, aoRadius, fogColor: new THREE.Color(fogColor ?? 0x9fb8cf), ao: quality ? ao : 0, shafts: quality ? shafts : 0, blur: quality === 2 ? blur : 0, samples: quality ? 4 : 2 });
  const glow = new UnrealBloomPass(new THREE.Vector2(256, 256), bloom, .6, 1); // only what is brighter than white blooms
  composer.addPass(pass); composer.addPass(glow); composer.addPass(new OutputPass()); composer.addPass(new ShaderPass(GRADE));
  const size = () => { const w = innerWidth, h = innerHeight, r = Math.min(devicePixelRatio, [1.25, 1.5, 2][quality]); renderer.setPixelRatio(r); renderer.setSize(w, h); composer.setPixelRatio(r); composer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); };
  size(); addEventListener('resize', size);
  const tick = [], api = { renderer, scene, camera, sun, composer, pass, quality, tick, render(dt) { for (const f of tick) f(dt); composer.render(dt); } };
  api.start = f => { if (f) tick.push(f); let last = 0; renderer.setAnimationLoop(t => { const dt = Math.min(.05, (t - last) / 1000); last = t; api.render(dt); }); };
  return api;
}

/** Draws the scene once with its depth, then adds corner shading, height fog, light shafts and camera motion blur in one go. */
class ScenePass extends Pass {
  constructor(scene, camera, o) {
    super(); Object.assign(this, { scene, camera, o }); this.needsSwap = true; this.first = true;
    this.rt = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: o.samples, depthTexture: new THREE.DepthTexture(1, 1, THREE.FloatType) });
    this.half = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType });
    this.u = { tColor: { value: this.rt.texture }, tDepth: { value: this.rt.depthTexture }, tAo: { value: this.half.texture }, inv: { value: new THREE.Matrix4() }, vp: { value: new THREE.Matrix4() }, prev: { value: new THREE.Matrix4() }, eye: { value: new THREE.Vector3() },
      sun: { value: o.sun }, sunUv: { value: new THREE.Vector3() }, sunColor: { value: new THREE.Color(1, .82, .6) }, fogColor: { value: o.fogColor }, aoR: { value: o.aoRadius }, k: { value: new THREE.Vector4(o.ao, o.fog, o.shafts, o.blur) }, px: { value: new THREE.Vector2() } };
    const quad = fragmentShader => new FullScreenQuad(new THREE.ShaderMaterial({ uniforms: this.u, depthTest: false, depthWrite: false, vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader }));
    this.aoQuad = quad(HEAD + AO); this.mixQuad = quad(HEAD + MIX);
  }
  setSize(w, h) { this.rt.setSize(w, h); this.half.setSize(w >> 1, h >> 1); this.u.px.value.set(1 / w, 1 / h); }
  render(renderer, write) {
    const u = this.u, c = this.camera;
    renderer.setRenderTarget(this.rt); renderer.clear(); renderer.render(this.scene, c);
    u.vp.value.multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse); u.inv.value.copy(u.vp.value).invert(); c.getWorldPosition(u.eye.value);
    if (this.first) { u.prev.value.copy(u.vp.value); this.first = false; }
    const v = new THREE.Vector4().copy(u.sun.value).setW(0).applyMatrix4(u.vp.value); u.sunUv.value.set(v.x / v.w * .5 + .5, v.y / v.w * .5 + .5, v.w > 0 ? 1 : 0);
    if (u.k.value.x > 0) { renderer.setRenderTarget(this.half); this.aoQuad.render(renderer); }
    renderer.setRenderTarget(this.renderToScreen ? null : write); this.mixQuad.render(renderer);
    u.prev.value.copy(u.vp.value);
  }
  dispose() { this.rt.dispose(); this.half.dispose(); this.aoQuad.dispose(); this.mixQuad.dispose(); }
}
const HEAD = /* glsl */`varying vec2 vUv; uniform sampler2D tColor, tDepth, tAo; uniform mat4 inv, vp, prev; uniform vec3 eye, sun, sunUv, sunColor, fogColor; uniform float aoR; uniform vec4 k; uniform vec2 px;
vec3 world(vec2 uv, float d){ vec4 p = inv * vec4(uv * 2. - 1., d * 2. - 1., 1.); return p.xyz / p.w; }
float ign(vec2 p){ return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }`;
const AO = /* glsl */`void main(){ float d = texture2D(tDepth, vUv).r; if (d >= 1.) { gl_FragColor = vec4(1); return; }
  vec3 p = world(vUv, d), px1 = world(vUv + vec2(px.x*2., 0), texture2D(tDepth, vUv + vec2(px.x*2., 0)).r) - p, px0 = p - world(vUv - vec2(px.x*2., 0), texture2D(tDepth, vUv - vec2(px.x*2., 0)).r);
  vec3 py1 = world(vUv + vec2(0, px.y*2.), texture2D(tDepth, vUv + vec2(0, px.y*2.)).r) - p, py0 = p - world(vUv - vec2(0, px.y*2.), texture2D(tDepth, vUv - vec2(0, px.y*2.)).r);
  vec3 n = normalize(cross(dot(px1,px1) < dot(px0,px0) ? px1 : px0, dot(py1,py1) < dot(py0,py0) ? py1 : py0)); // the shorter side, so outlines keep clean normals
  float far = distance(p, eye), r = aoR, a = ign(gl_FragCoord.xy) * 6.283, o = 0.; vec4 c = vp * vec4(p, 1.); float sr = r * vp[1][1] / c.w * .5; sr = min(sr, .12);
  for (int i = 0; i < 12; i++) { float t = (float(i) + .5) / 12.; vec2 uv = vUv + vec2(cos(a + t * 15.7) * px.x / px.y, sin(a + t * 15.7)) * t * sr; vec3 q = world(uv, texture2D(tDepth, uv).r) - p; float l = length(q); o += max(0., dot(q, n) / (l + .001) - .08 - far * .0006) * smoothstep(r * 2., 0., l); }
  gl_FragColor = vec4(vec3(clamp(1. - o / 12. * 3.2, 0., 1.)), 1); }`;
const MIX = /* glsl */`void main(){ float d = texture2D(tDepth, vUv).r, g = ign(gl_FragCoord.xy); vec3 p = world(vUv, d), c;
  if (k.w > 0.) { vec4 q = prev * vec4(p, 1.); vec2 vel = clamp((vUv - (q.xy / q.w * .5 + .5)) * k.w, -.03, .03); vec3 s = vec3(0); for (int i = 0; i < 8; i++) s += texture2D(tColor, vUv + vel * ((float(i) + g) / 8. - .5)).rgb; c = s / 8.; } else c = texture2D(tColor, vUv).rgb;
  if (k.x > 0. && d < 1.) { float a = 0.; for (int x = 0; x < 4; x++) for (int y = 0; y < 4; y++) a += texture2D(tAo, vUv + (vec2(x, y) - 1.5) * px * 2.).r; c *= mix(1., a / 16., k.x * .85); }
  vec3 ray = p - eye; float l = length(ray), toSun = max(0., dot(ray / l, sun));
  if (d < 1.) { float h = max(.001, abs(ray.y)) * sign(ray.y + 1e-6) * .06, t = k.y * exp(-eye.y * .06) * l * (1. - exp(-h)) / h; c = mix(c, mix(fogColor, sunColor, pow(toSun, 6.)) * .9, 1. - exp(-max(0., t))); } // thicker near the ground, warmer towards the sun
  if (k.z > 0. && sunUv.z > 0.) { float s = 0.; vec2 st = (sunUv.xy - vUv) / 28.; for (int i = 0; i < 28; i++) { vec2 u = vUv + st * (float(i) + g); s += (u == clamp(u, 0., 1.) ? step(1., texture2D(tDepth, u).r) : .5) * (1. - float(i) / 28.); } c += sunColor * s / 14. * pow(toSun, 9.) * k.z * .3; }
  gl_FragColor = vec4(c, 1); }`;
const GRADE = { uniforms: { tDiffuse: { value: null }, time: { value: 0 } }, vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: /* glsl */`varying vec2 vUv; uniform sampler2D tDiffuse;
  void main(){ vec3 c = texture2D(tDiffuse, vUv).rgb; float l = dot(c, vec3(.2126, .7152, .0722)); c = mix(vec3(l), c, 1.08); c = mix(c, c * c * (3. - 2. * c), .35); c *= mix(vec3(.97, 1., 1.05), vec3(1.04, 1., .95), smoothstep(.1, .8, l)); vec2 q = vUv - .5; c *= 1. - dot(q, q) * .35;
  gl_FragColor = vec4(c + (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5) - .5) / 255., 1); }` };

// ---------------------------------------------------------------- surfaces
/** MeshStandardMaterial with parallax displacement, worn edges, dirt and large-scale variation.
 *  arm = occlusion/roughness/metal texture, height = grey height map (white is high), depth in UV units, wear 0..1.
 *  reach = metres at which displacement and wear begin to fade; raise it to 60 or more for landscapes seen from afar.
 *  Worn edges need rounded corners: use RoundedBoxGeometry or bevels exported from Blender. */
export function surface({ map, normalMap, arm, height, depth = .04, wear = .7, dirt = .5, wearColor = 0xd8cfc0, reach = 25, steps = 20, ...rest } = {}) {
  for (const t of [map, normalMap, arm, height]) if (t) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; }
  if (map) map.colorSpace = THREE.SRGBColorSpace;
  const m = new THREE.MeshStandardMaterial({ map, normalMap, roughnessMap: arm, metalnessMap: rest.metalness ? arm : null, roughness: 1, metalness: 0, ...rest });
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, { hMap: { value: height }, kit: { value: new THREE.Vector4(depth, wear, dirt, reach) }, wornC: { value: new THREE.Color(wearColor) } });
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 wPos, wNor;').replace('#include <begin_vertex>', `#include <begin_vertex>
      vec4 wp_ = vec4(position, 1.); vec3 wn_ = normal;
      #ifdef USE_INSTANCING
        wp_ = instanceMatrix * wp_; wn_ = mat3(instanceMatrix) * wn_;
      #endif
      wPos = (modelMatrix * wp_).xyz; wNor = mat3(modelMatrix) * wn_;`);
    let f = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 wPos, wNor; uniform sampler2D hMap; uniform vec4 kit; uniform vec3 wornC;\n${NOISE}
      vec2 displace(vec2 uv, vec3 V, vec3 n){ // march the view ray into the height map; the slope of the UVs gives the direction, so no tangents are needed
        vec3 a1 = dFdx(wPos), a2 = dFdy(wPos); vec2 dx = dFdx(uv), dy = dFdy(uv); vec3 a = cross(a2, n), b = cross(n, a1); float det = dot(a1, a), fade = clamp(2. - length(cameraPosition - wPos) / kit.w, 0., 1.); if (abs(det) < 1e-12 || fade <= 0.) return uv;
        vec3 gu = (a * dx.x + b * dy.x) / det, gv = (a * dx.y + b * dy.y) / det; float scale = 1. / max(1e-5, length(gu)); vec2 slide = -vec2(dot(V, gu), dot(V, gv)) * scale / max(dot(V, n), .35) * kit.x * fade;
        float z = 0., gap = 0., last = 0.; const float st = 1. / ${steps}.; for (int i = 0; i <= ${steps}; i++) { gap = 1. - textureGrad(hMap, uv + slide * z, dx, dy).r - z; if (gap <= 0.) break; last = gap; z += st; }
        return uv + slide * clamp(z - st * clamp(-gap / max(last - gap, 1e-4), 0., 1.), 0., 1.); }`);
    const chunk = n => THREE.ShaderChunk[n].replace(/v(Map|NormalMap|RoughnessMap|MetalnessMap)Uv/g, 'kUv');
    f = f.replace('#include <map_fragment>', `vec3 kN = normalize(wNor); ${map ? `vec2 kUv = ${height ? 'displace(vMapUv, normalize(cameraPosition - wPos), kN)' : 'vMapUv'};` : 'vec2 kUv = vec2(0);'}\n${chunk('map_fragment')}
      float kBig = fbm(wPos * .35), kFine = fbm(wPos * 5.); diffuseColor.rgb *= mix(.78, 1.2, kBig);
      ${arm ? 'diffuseColor.rgb *= mix(1., texture2D(roughnessMap, kUv).r, .7);' : ''}
      float kCurve = length(fwidth(kN)) / max(length(fwidth(wPos)), 1e-5); // a rounded corner turns quickly, a flat face does not
      float kWorn = smoothstep(4., 16., kCurve) * smoothstep(.32, .6, kFine + .12) * kit.y * clamp(2. - length(cameraPosition - wPos) / kit.w, 0., 1.); diffuseColor.rgb = mix(diffuseColor.rgb, wornC, kWorn);
      diffuseColor.rgb *= 1. - kit.z * smoothstep(.5, .8, fbm(wPos * vec3(1.6, .5, 1.6) + 9.)) * .6;`);
    for (const n of ['normal_fragment_maps', 'roughnessmap_fragment', 'metalnessmap_fragment']) f = f.replace(`#include <${n}>`, chunk(n));
    s.fragmentShader = f;
  };
  m.customProgramCacheKey = () => ['kit', !!map, !!height, !!arm, steps].join();
  return m;
}
/** Tileable procedural stone or earth: { map, normalMap, arm, height } to hand to surface(). For when there is no photo scan. */
export function proceduralTextures({ size = 512, color = [120, 108, 92], bump = 3, cells = 5, seed = 1 } = {}) {
  const wrap = (x, y, n, s) => { const f = v => ((v % n) + n) % n, i = Math.floor(x), j = Math.floor(y); let a = x - i, b = y - j; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b); const q = (u, v) => lattice(f(u), f(v), s); return (q(i, j) * (1 - a) + q(i + 1, j) * a) * (1 - b) + (q(i, j + 1) * (1 - a) + q(i + 1, j + 1) * a) * b; };
  const H = new Float32Array(size * size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) { let v = 0, a = .5, n = cells; for (let o = 0; o < 6; o++) { v += a * wrap(x / size * n, y / size * n, n, seed + o); a *= .5; n *= 2; } H[y * size + x] = v; }
  const at = (x, y) => H[(y + size) % size * size + (x + size) % size], make = f => { const d = new Uint8Array(size * size * 4); for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) d.set([...f(x, y), 255], (y * size + x) * 4); const t = new THREE.DataTexture(d, size, size); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t; }, c = v => Math.max(0, Math.min(255, v));
  return { map: make((x, y) => { const k = .55 + at(x, y) * .9; return color.map(v => c(v * k)); }), height: make((x, y) => Array(3).fill(c(at(x, y) * 255))),
    normalMap: make((x, y) => { const n = new THREE.Vector3((at(x - 1, y) - at(x + 1, y)) * bump * 8, (at(x, y - 1) - at(x, y + 1)) * bump * 8, 1).normalize(); return [n.x, n.y, n.z].map(v => c(v * 127.5 + 127.5)); }),
    arm: make((x, y) => [c(150 + at(x, y) * 200), c(255 - at(x, y) * 90), 0]) };
}

/** Gives a box-like geometry texture coordinates in metres, so a scan is never stretched. metres = world size of one tile. */
export function boxUv(g, metres = 2) {
  const p = g.attributes.position, n = g.attributes.normal, t = new Float32Array(p.count * 2);
  for (let i = 0; i < p.count; i += g.index ? 1 : 3) { const k = g.index ? 1 : 3; let x = 0, y = 0, z = 0; for (let j = 0; j < k; j++) { x += Math.abs(n.getX(i + j)); y += Math.abs(n.getY(i + j)); z += Math.abs(n.getZ(i + j)); }
    for (let j = i; j < i + k; j++) { const u = x >= y && x >= z ? p.getZ(j) : p.getX(j), v = y > x && y > z ? p.getZ(j) : p.getY(j); t[j * 2] = u / metres; t[j * 2 + 1] = v / metres; } }
  g.setAttribute('uv', new THREE.BufferAttribute(t, 2)); return g;
}
// ---------------------------------------------------------------- landscape
/** Ridged-noise mountains round a level clearing. heightAt(x, z) is on geometry.userData. */
export function terrain({ size = 160, res = 220, height = 30, flat = 22, seed = 0, uv = 40 } = {}) {
  const g = new THREE.PlaneGeometry(size, size, res, res).rotateX(-Math.PI / 2), p = g.attributes.position, t = g.attributes.uv;
  const heightAt = (x, z) => { let k = Math.min(1, Math.max(0, (Math.hypot(x, z) - flat) / (size * .3))); k = k * k * (3 - 2 * k); return ridged(x / size * 5, z / size * 5, seed) * height * k + (noise(x * .35, z * .35, seed) - .5) * .25; };
  for (let i = 0; i < p.count; i++) { p.setY(i, heightAt(p.getX(i), p.getZ(i))); t.setXY(i, t.getX(i) * uv, t.getY(i) * uv); }
  g.computeVertexNormals(); g.userData.heightAt = heightAt; return g;
}
/** One leaf-cluster texture with an alpha mask, drawn in code. */
export function leafTexture(color = '#4f7d2b', seed = 3) {
  const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d'), r = random(seed), col = new THREE.Color(color);
  x.fillStyle = `#${col.getHexString()}00`; x.clearRect(0, 0, 256, 256);
  for (let i = 0; i < 46; i++) { const a = r() * 6.283, d = Math.sqrt(r()) * 96, k = .6 + r() * .8, w = col.clone().multiplyScalar(k); x.save(); x.translate(128 + Math.cos(a) * d, 128 + Math.sin(a) * d); x.rotate(r() * 6.283); x.fillStyle = `rgb(${[w.r, w.g, w.b].map(v => Math.min(255, Math.sqrt(v) * 255) | 0)})`; x.beginPath(); x.ellipse(0, 0, 24, 9, 0, 0, 6.283); x.fill(); x.restore(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
/** Fractal tree: each branch is a smaller copy of its parent and leaves with the parent's full cross-section. Returns { bark, leaves } geometries. */
export function fractalTree({ seed = 1, height = 7, depth = 4, leaves = 420, leafSize = 1 } = {}) {
  const r = random(seed), V = [], N = [], I = [], U = [], tips = [], v3 = (x, y, z) => new THREE.Vector3(x, y, z), gauss = () => (r() + r() + r() - 1.5) * 1.15, side = d => (Math.abs(d.y) < .9 ? v3(0, 1, 0) : v3(1, 0, 0)).cross(d).normalize();
  const tube = (P, R, q) => { let u = null, L = 0; const base = V.length / 3; P.forEach((p, i) => { const d = P[Math.min(i + 1, P.length - 1)].clone().sub(P[Math.max(i - 1, 0)]).normalize(); u = u ? u.addScaledVector(d, -u.dot(d)).normalize() : side(d); /* carried along, so the tube never twists */ const w = d.clone().cross(u); if (i) L += p.distanceTo(P[i - 1]); for (let j = 0; j <= q; j++) { const a = j / q * 6.28319, n = u.clone().multiplyScalar(Math.cos(a)).addScaledVector(w, Math.sin(a)); V.push(p.x + n.x * R[i], p.y + n.y * R[i], p.z + n.z * R[i]); N.push(n.x, n.y, n.z); U.push(j / q * 2, L * .7); } });
    for (let i = 0; i < P.length - 1; i++) for (let j = 0; j < q; j++) { const a = base + i * (q + 1) + j, b = a + q + 1; I.push(a, a + 1, b + 1, a, b + 1, b); } };
  const grow = (p, d, L, R, k, D, W) => { const P = [p]; let e = d; for (let i = 0; i < 3; i++) { e = e.clone().add(v3(gauss() * .13, gauss() * .07 + .06, gauss() * .13)).normalize(); P.push(P[P.length - 1].clone().addScaledVector(e, L / 3)); }
    const end = P[3], path = P.slice(), rad = [1, .907, .813, .72].map(x => x * R);
    if (D) { const c = P[1].clone().sub(P[0]).normalize(), bend = D.clone().multiplyScalar(.6).addScaledVector(c, .4).normalize(); path.splice(0, 1, p.clone().addScaledVector(D, -W * .3), p, p.clone().addScaledVector(bend, Math.min(W * .9, L * .15))); rad.splice(0, 1, W * .9, W * 1.02, W * .4 + R * .6); }
    if (!k) { path.push(end.clone().addScaledVector(e, R * 1.5)); rad.push(R * .1); }
    tube(path, rad, Math.max(4, 3 + 2 * k)); if (!k) { tips.push(end); return; }
    const c = r() < .7 ? 3 : 2, roll = r() * 6.283, u = side(e), w = e.clone().cross(u);
    for (let i = 0; i < c; i++) { const a = roll + i / c * 6.283 + (r() - .5) * .7, t = .42 + r() * .43; grow(end, e.clone().multiplyScalar(Math.cos(t)).addScaledVector(u, Math.cos(a) * Math.sin(t)).addScaledVector(w, Math.sin(a) * Math.sin(t)).normalize(), L * (.68 + r() * .18), R * .72 * c ** (-1 / 2.4), k - 1, e, R * .72); } };
  grow(v3(0, -.2, 0), v3(0, 1, 0), height * .27, height * .036, depth);
  const bark = new THREE.BufferGeometry(); bark.setAttribute('position', new THREE.Float32BufferAttribute(V, 3)); bark.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); bark.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); bark.setIndex(I);
  const mid = tips.reduce((a, b) => a.add(b), v3(0, 0, 0)).divideScalar(tips.length), cards = [];
  for (let i = 0; i < leaves; i++) { const p = tips[i % tips.length].clone().add(v3(gauss(), gauss() * .7, gauss()).multiplyScalar(leafSize * .45)), g = new THREE.PlaneGeometry(leafSize, leafSize), out = p.clone().sub(mid).normalize(); g.lookAt(out.clone().add(v3(r() - .5, r() * .8, r() - .5).multiplyScalar(1.6))); g.rotateY(0); g.translate(p.x, p.y, p.z);
    const n = g.attributes.normal, q = g.attributes.position; for (let j = 0; j < 4; j++) { const o = v3(q.getX(j), q.getY(j), q.getZ(j)).sub(mid).normalize(); n.setXYZ(j, o.x, o.y + .25, o.z); } cards.push(g); } // the crown is lit as one round shape, not as loose cards
  return { bark, leaves: mergeGeometries(cards) };
}
/** Alpha-masked leaf material whose shadows have holes too, and that sways. Call material.userData.time.value += dt. */
export function leafMaterial(map = leafTexture()) {
  const time = { value: 0 }, m = new THREE.MeshStandardMaterial({ map, alphaTest: .45, side: THREE.DoubleSide, roughness: .75 }); m.userData.time = time;
  m.onBeforeCompile = s => { s.uniforms.time = time; s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nuniform float time;').replace('#include <begin_vertex>', '#include <begin_vertex>\ntransformed += vec3(sin(time * 1.7 + position.y * 1.3 + position.x), 0., cos(time * 1.3 + position.x * 1.1)) * .035 * smoothstep(1., 5., position.y);');
    s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>', '#include <normal_fragment_begin>\nnormal = normalize(vNormal);').replace('#include <lights_fragment_end>', '#include <lights_fragment_end>\n#if NUM_DIR_LIGHTS > 0\nreflectedLight.directDiffuse += diffuseColor.rgb * directionalLights[0].color * pow(max(0., dot(-normalize(vViewPosition), -directionalLights[0].direction)), 3.) * .12;\n#endif'); }; // light through the leaf when looking at the sun
  return m;
}
/** Any number of copies in one draw call. places: [x, y, z][] */
export function scatter(geometry, material, places, { seed = 1, scale = [.8, 1.25], lean = .05 } = {}) {
  const r = random(seed), m = new THREE.InstancedMesh(geometry, material, places.length), o = new THREE.Object3D();
  places.forEach((p, i) => { o.position.set(...p); o.rotation.set((r() - .5) * lean, r() * 6.283, (r() - .5) * lean); o.scale.setScalar(scale[0] + r() * (scale[1] - scale[0])); o.updateMatrix(); m.setMatrixAt(i, o.matrix); });
  m.castShadow = m.receiveShadow = true; m.computeBoundingSphere(); return m;
}
/** Direction and speed of a current as a texture: flow(x, z) returns [vx, vz], each -1..1. */
export function flowMap(flow, size, res = 128) {
  const d = new Uint8Array(res * res * 4); for (let j = 0; j < res; j++) for (let i = 0; i < res; i++) { const [x, z] = flow(((i + .5) / res - .5) * size, ((j + .5) / res - .5) * size); d.set([x * 127 + 128, z * 127 + 128, 0, 255], (j * res + i) * 4); }
  const t = new THREE.DataTexture(d, res, res); t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
}
/** Water with a true planar reflection, its ripples carried by a flow map. Call water.userData.tick(dt). */
export function water({ size = 40, flow = () => [.4, 0], color = 0x0b2a2c, resolution = 1024, sun = new THREE.Vector3(.5, .5, .4) } = {}) {
  const w = new Reflector(new THREE.PlaneGeometry(size, size), { textureWidth: resolution, textureHeight: resolution, clipBias: .003, multisample: 0, color, shader: { name: 'FlowWater', uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null }, tFlow: { value: null }, time: { value: 0 }, size: { value: size }, sun: { value: sun } },
    vertexShader: 'uniform mat4 textureMatrix; varying vec4 vR; varying vec3 vP; void main(){ vR = textureMatrix * vec4(position, 1.); vec4 p = modelMatrix * vec4(position, 1.); vP = p.xyz; gl_Position = projectionMatrix * viewMatrix * p; }',
    fragmentShader: NOISE + /* glsl */`uniform vec3 color, sun; uniform sampler2D tDiffuse, tFlow; uniform float time, size; varying vec4 vR; varying vec3 vP;
      float h(vec2 p){ return fbm(vec3(p * 1.7, time * .25)); } vec2 slope(vec2 p){ float e = .06, a = h(p); return vec2(h(p + vec2(e, 0)) - a, h(p + vec2(0, e)) - a) / e; }
      void main(){ vec2 f = texture2D(tFlow, vP.xz / size + .5).xy * 2. - 1.; float a = fract(time * .3), b = fract(a + .5); // two copies half a cycle apart; each is hidden while it jumps back
        vec2 s = mix(slope(vP.xz - f * a * 3.3), slope(vP.xz - f * b * 3.3 + 17.3), abs(a * 2. - 1.)) * .22; vec3 V = normalize(cameraPosition - vP), n = normalize(vec3(-s.x, 1., -s.y));
        vec4 q = vR; q.xy += n.xz * .35 * q.w * .4; vec3 r = texture2DProj(tDiffuse, q).rgb; float F = .02 + .98 * pow(1. - max(dot(n, V), 0.), 5.); vec3 c = mix(color, r, clamp(F * 1.4 + .06, 0., 1.));
        c += vec3(1., .85, .65) * pow(max(dot(reflect(-V, n), normalize(sun)), 0.), 400.) * 12.; gl_FragColor = vec4(c, 1.); }` } });
  w.rotation.x = -Math.PI / 2; w.material.uniforms.tFlow.value = flowMap(flow, size); w.userData.tick = dt => { w.material.uniforms.time.value += dt; }; return w;
}

// ---------------------------------------------------------------- effects
/** A column of ray-marched volumetric smoke with an optional burning foot. Call smoke.userData.tick(dt). */
export function smoke({ radius = .6, height = 6, density = 2.5, color = 0x4a4744, fire = 1, steps = 40, sun = new THREE.Vector3(.5, .5, .4) } = {}) {
  const S = new THREE.Vector3(radius * 5, height, radius * 5), u = { time: { value: 0 }, S: { value: S }, k: { value: new THREE.Vector4(radius, height, density, fire) }, color: { value: new THREE.Color(color) }, sun: { value: sun }, ex: { value: new THREE.Vector3() } };
  const m = new THREE.Mesh(new THREE.BoxGeometry(S.x, S.y, S.z).translate(0, height / 2, 0), new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, side: THREE.BackSide, premultipliedAlpha: true,
    vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: NOISE + /* glsl */`varying vec3 vP; uniform float time; uniform vec3 S, color, sun, ex; uniform vec4 k;
      float dens(vec3 p){ float y = p.y / k.y; if (y < 0. || y > 1.) return 0.; float n = fbm(vec3(p.x, p.y - time * 1.1, p.z) * 1.3 / k.x); vec2 c = p.xz + (vec2(vnoise(vec3(1., p.y * .8 - time * .7, 3.)), vnoise(vec3(7., p.y * .8 - time * .7, 9.))) - .5) * y * k.x * 2.6; return clamp(1. - length(c) / (k.x * (.45 + 1.4 * y)) - (.95 - n * 1.9), 0., 1.) * (1. - y * y); }
      void main(){ vec3 d = normalize(vP - ex), i = 1. / d, lo = vec3(-S.x * .5, 0., -S.z * .5), hi = lo + S, a = (lo - ex) * i, b = (hi - ex) * i; vec3 mn = min(a, b), mx = max(a, b); float t0 = max(0., max(mn.x, max(mn.y, mn.z))), t1 = min(mx.x, min(mx.y, mx.z)), st = (t1 - t0) / ${steps}.;
        float t = t0 + st * fract(52.98 * fract(dot(gl_FragCoord.xy, vec2(.0671, .00584)))), T = 1.; vec3 L = vec3(0);
        for (int j = 0; j < ${steps}; j++) { vec3 p = ex + d * t; float q = dens(p); if (q > .001) { float sh = exp(-dens(p + sun * k.x * .5) * k.z * 1.6), al = 1. - exp(-q * k.z * 3. * st), heat = q * clamp(1. - p.y / k.y * 3.5, 0., 1.) * k.w; L += T * al * (color * (.35 + sh * .9) + mix(vec3(1., .12, .02), vec3(1., .6, .2), clamp(heat * 2.5, 0., 1.)) * heat * 14.); T *= 1. - al; if (T < .02) break; } t += st; }
        gl_FragColor = vec4(L, 1. - T); }` }));
  const inv = new THREE.Matrix4(); m.onBeforeRender = (_, __, cam) => { u.ex.value.setFromMatrixPosition(cam.matrixWorld).applyMatrix4(inv.copy(m.matrixWorld).invert()); }; m.userData.tick = dt => { u.time.value += dt; }; return m;
}
/** GPU particles: embers that climb, drift and shrink. One draw call. Call sparks.userData.tick(dt). */
export function sparks({ count = 150, spread = .6, rise = 3.5, life = 2.2, size = .03, color = [6, 2.2, .5], seed = 5 } = {}) {
  const r = random(seed), g = new THREE.InstancedBufferGeometry(), u = { time: { value: 0 }, k: { value: new THREE.Vector4(spread, rise, life, size) }, color: { value: new THREE.Color(...color) } }; g.index = new THREE.PlaneGeometry(1, 1).index; g.attributes = { ...new THREE.PlaneGeometry(1, 1).attributes }; g.instanceCount = count;
  g.setAttribute('rnd', new THREE.InstancedBufferAttribute(Float32Array.from({ length: count * 4 }, r), 4));
  const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexShader: 'attribute vec4 rnd; uniform float time; uniform vec4 k; varying vec2 vU; varying float vA; void main(){ vU = uv - .5; float a = fract(time / k.z + rnd.x); vA = 1. - a; vec3 p = vec3((rnd.y - .5) * k.x * 2. + sin(a * 9. + rnd.w * 6.) * .18, pow(a, .8) * k.y * (.4 + rnd.z * .6), (rnd.w - .5) * k.x * 2. + cos(a * 7. + rnd.y * 6.) * .18); vec4 q = modelViewMatrix * vec4(p, 1.); q.xy += position.xy * k.w * (1. - a) * 2.; gl_Position = projectionMatrix * q; }', fragmentShader: 'uniform vec3 color; varying vec2 vU; varying float vA; void main(){ gl_FragColor = vec4(color, smoothstep(.5, .1, length(vU)) * vA); }' }));
  m.frustumCulled = false; m.userData.tick = dt => { u.time.value += dt; }; return m;
}
/** Skid marks, tyre tracks or footprints: a ring of decals in one draw call; the oldest makes room for the newest. add(position, yaw, width, length) */
export function tracks({ max = 400, color = 0x120d09, opacity = .8 } = {}) {
  const c = document.createElement('canvas'); c.width = 64; c.height = 128; const x = c.getContext('2d'), r = random(8), d = x.createImageData(64, 128);
  for (let j = 0; j < 128; j++) for (let i = 0; i < 64; i++) { const e = Math.min(1, Math.min(i, 63 - i) / 7), t = (j + Math.abs(i - 32) * .6) % 16 < 9 ? 1 : .45; d.data.set([255, 255, 255, 255 * e * t * (.55 + .45 * r())], (j * 64 + i) * 4); } x.putImageData(d, 0, 0);
  const m = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color, alphaMap: null, map: new THREE.CanvasTexture(c), transparent: true, opacity, depthWrite: false, roughness: .95, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }), max), o = new THREE.Object3D(); let n = 0; m.count = 0; m.receiveShadow = true; m.frustumCulled = false;
  m.userData.add = (p, yaw, w = .28, l = .6) => { o.position.copy(p); o.position.y += .02; o.rotation.set(0, yaw, 0); o.scale.set(w, 1, l); o.updateMatrix(); m.setMatrixAt(n++ % max, o.matrix); m.count = Math.min(n, max); m.instanceMatrix.needsUpdate = true; }; return m;
}
/** Material that glows; power above 1 blooms. */
export const glow = (color = 0xff7a20, power = 6) => new THREE.MeshStandardMaterial({ color: 0, emissive: color, emissiveIntensity: power });
