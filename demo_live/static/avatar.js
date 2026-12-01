// Avatar de MONIKA (README §4.8): holograma procedural en Three.js o un modelo .vrm (VRoid).
// Recibe EmotionEvent ya filtrados por min_hold_ms (setEmotion), el nivel de la voz para la boca
// (setLevel) y el estado de la conversación (escuchando / pensando / hablando). Todo es local.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '../vendor/three-vrm/three-vrm.module.min.js';

// Parámetros visuales por emoción: color, turbulencia del núcleo, velocidad de partículas y anillos.
export const EMO = {
  neutral:    { color: '#8fd8ff', turb: 0.10, swirl: 0.25, rings: 0.20, bob: 0.05 },
  joy:        { color: '#ffd166', turb: 0.16, swirl: 0.70, rings: 0.55, bob: 0.10 },
  love:       { color: '#ff7eb6', turb: 0.14, swirl: 0.35, rings: 0.25, bob: 0.07 },
  admiration: { color: '#5ad1ff', turb: 0.16, swirl: 0.45, rings: 0.40, bob: 0.07 },
  optimism:   { color: '#6ee7a8', turb: 0.16, swirl: 0.45, rings: 0.35, bob: 0.08 },
  curiosity:  { color: '#8f9bff', turb: 0.18, swirl: 0.50, rings: 0.60, bob: 0.06 },
  sadness:    { color: '#4f7df0', turb: 0.06, swirl: 0.12, rings: 0.08, bob: 0.03 },
  anger:      { color: '#ff4d4d', turb: 0.26, swirl: 0.95, rings: 0.90, bob: 0.04 },
  disgust:    { color: '#9bd65a', turb: 0.20, swirl: 0.30, rings: 0.30, bob: 0.04 },
  fear:       { color: '#c39bff', turb: 0.22, swirl: 0.80, rings: 0.70, bob: 0.02 },
};

// Rostro por preset de avatar (config/emotions.json → "avatar"), en un lienzo de 200×200.
const FACES = {
  neutral:   { bl: [72, 72], br: [72, 72], eye: 1.0,  mw: 28, mc: 2 },
  smile:     { bl: [68, 66], br: [66, 68], eye: 0.45, mw: 36, mc: 20 },
  warm:      { bl: [70, 66], br: [66, 70], eye: 0.55, mw: 30, mc: 13 },
  impressed: { bl: [62, 60], br: [60, 62], eye: 1.25, mw: 18, mc: 12 },
  hopeful:   { bl: [70, 64], br: [64, 70], eye: 0.9,  mw: 26, mc: 9 },
  curious:   { bl: [72, 72], br: [62, 58], eye: 1.15, mw: 20, mc: 4 },
  sad:       { bl: [78, 66], br: [66, 78], eye: 0.75, mw: 28, mc: -12 },
  angry:     { bl: [66, 82], br: [82, 66], eye: 0.65, mw: 26, mc: -8 },
  disgust:   { bl: [70, 80], br: [70, 66], eye: 0.55, mw: 26, mc: -6 },
  worried:   { bl: [76, 64], br: [64, 76], eye: 1.1,  mw: 22, mc: -6 },
};

// Expresiones VRM (estándar 1.0) por emoción del asistente.
const VRM_EXPR = {
  neutral: {}, joy: { happy: 1 }, love: { relaxed: 0.8, happy: 0.3 }, admiration: { happy: 0.5, surprised: 0.35 },
  optimism: { happy: 0.6 }, curiosity: { surprised: 0.55 }, sadness: { sad: 1 }, anger: { angry: 0.9 },
  disgust: { angry: 0.45, sad: 0.3 }, fear: { sad: 0.4, surprised: 0.6 },
};
const VRM_NAMES = ['happy', 'angry', 'sad', 'relaxed', 'surprised'];

// Postura por emoción (radianes, se suavizan): cabeza x (asentir +) / z (inclinar), torso x (hacia adelante +),
// brazos (separación extra), rebote al hablar.
const POSE = {
  neutral:    { hx: 0.00, hz: 0.00, sx: 0.00, arm: 0.00, bounce: 0.3 },
  joy:        { hx: -0.04, hz: 0.07, sx: -0.03, arm: 0.12, bounce: 1.0 },
  love:       { hx: 0.04, hz: -0.10, sx: 0.02, arm: -0.04, bounce: 0.4 },
  admiration: { hx: -0.07, hz: 0.05, sx: -0.02, arm: 0.06, bounce: 0.6 },
  optimism:   { hx: -0.05, hz: 0.04, sx: -0.02, arm: 0.06, bounce: 0.7 },
  curiosity:  { hx: -0.02, hz: 0.16, sx: 0.03, arm: 0.00, bounce: 0.4 },
  sadness:    { hx: 0.20, hz: -0.04, sx: 0.08, arm: -0.07, bounce: 0.1 },
  anger:      { hx: 0.08, hz: 0.00, sx: 0.07, arm: 0.08, bounce: 0.2 },
  disgust:    { hx: -0.03, hz: -0.10, sx: -0.04, arm: -0.03, bounce: 0.1 },
  fear:       { hx: 0.10, hz: 0.03, sx: 0.05, arm: -0.10, bounce: 0.1 },
};

// Gestos de brazos sobre huesos normalizados (Euler XYZ, radianes). Brazo derecho: z+ lo baja desde la pose T,
// x− lo lleva hacia delante; antebrazo derecho: y+ dobla el codo hacia delante, z+ lo cierra hacia el cuerpo,
// z− lo levanta cuando el brazo está en horizontal. El izquierdo es el espejo (y, z con signo contrario).
const mirror = ([x, y, z]) => [x, -y, -z];
const sym = (U, Lo, H = [0, 0, 0]) => ({ rightUpperArm: U, rightLowerArm: Lo, rightHand: H,
                                         leftUpperArm: mirror(U), leftLowerArm: mirror(Lo), leftHand: mirror(H) });
export const GESTURES = {
  // saludo con la mano derecha
  wave:  { dur: 2.8, pose: t => ({ rightUpperArm: [0, 0.45, 0.45], rightLowerArm: [0, 0.2, -1.95 + 0.3 * Math.sin(t * 10)],
                                   rightHand: [0, 0, -0.15], head: [0, 0, -0.07] }) },
  heart: { dur: 2.6, pose: () => ({ ...sym([-0.45, 0, 1.2], [0, 1.95, 0.55]), head: [0.05, 0, -0.08] }) },   // manos al pecho
  open:  { dur: 2.2, pose: () => ({ ...sym([-0.2, 0, 0.7], [0, 0.55, 0]), head: [-0.04, 0, 0] }) },         // brazos abiertos
  shrug: { dur: 1.9, pose: () => ({ ...sym([-0.15, 0, 0.95], [0, 1.2, -0.3]), rightShoulder: [0, 0, -0.16],
                                    leftShoulder: [0, 0, 0.16], head: [0, 0, 0.1] }) },                       // ¿?
  hug:   { dur: 2.6, pose: () => ({ ...sym([-0.35, 0, 1.3], [0, 1.75, 0.95]), head: [0.08, 0, 0] }) },          // se abraza
  cross: { dur: 2.4, pose: () => ({ ...sym([-0.55, 0, 1.15], [0, 2.2, 1.15]), head: [-0.03, 0, 0] }) },           // brazos cruzados
  think: { hold: true, pose: t => ({ rightUpperArm: [-0.95, 0, 1.15], rightLowerArm: [0, 2.55, 0.55], rightHand: [0, 0, 0.3],
                                     leftUpperArm: [-0.3, 0, -1.3], leftLowerArm: [0, -1.5, -0.7],
                                     head: [-0.06, 0.15, 0.1] }) },                                             // mano al mentón
  beatR: { dur: 1.5, pose: () => ({ rightUpperArm: [-0.35, 0, 1.1], rightLowerArm: [0, 1.0, 0.15] }) },          // apoya lo que dice
  beatL: { dur: 1.5, pose: () => ({ leftUpperArm: [-0.35, 0, -1.1], leftLowerArm: [0, -1.0, -0.15] }) },
};
const EMO_GESTURE = { joy: 'open', admiration: 'open', optimism: 'open', love: 'heart', curiosity: 'shrug',
                      sadness: 'hug', fear: 'hug', anger: 'cross', disgust: 'shrug' };
const ARM_BONES = ['rightUpperArm', 'rightLowerArm', 'rightHand', 'leftUpperArm', 'leftLowerArm', 'leftHand',
                   'rightShoulder', 'leftShoulder'];
const FINGERS = ['Index', 'Middle', 'Ring', 'Little'].flatMap(f => ['Proximal', 'Intermediate', 'Distal'].map(j => f + j));
const smooth = x => x * x * (3 - 2 * x);
const easeInOut = x => x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2;

// Material holográfico para el VRM: MeshBasicMaterial (conserva esqueleto y expresiones) con brillo de borde,
// líneas de escaneo, una banda que recorre el cuerpo y un leve corte de señal. uKeep mezcla los colores
// originales del modelo con el color de la emoción.
function holoMaterial(orig, U) {
  const m = new THREE.MeshBasicMaterial({
    map: orig.map ?? null, color: 0xffffff, transparent: true, depthWrite: true,
    side: orig.side ?? THREE.FrontSide, alphaTest: orig.alphaTest || (orig.transparent ? 0.25 : 0),
  });
  m.customProgramCacheKey = () => 'monika-holo';
  m.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, { uTime: U.uTime, uHoloColor: U.uHoloColor, uKeep: U.uKeep, uHoloAlpha: U.uHoloAlpha, uGlitch: U.uGlitch, uGain: U.uGain,
                                 uReveal: U.uReveal, uRevealW: U.uRevealW });
    sh.vertexShader = 'uniform float uTime, uGlitch;\nvarying vec3 vHoloN; varying vec3 vHoloV; varying float vHoloY;\n' + sh.vertexShader
      .replace('#if defined ( USE_ENVMAP ) || defined ( USE_SKINNING )', '#if 1')
      .replace('#include <skinning_vertex>', `#include <skinning_vertex>
        float hBand = floor(transformed.y * 30.0 + floor(uTime * 12.0) * 7.0);
        transformed.x += uGlitch * 0.025 * step(0.985, fract(sin(hBand) * 43758.5453));`)
      .replace('#include <project_vertex>', `#include <project_vertex>
        vHoloN = normalize(transformedNormal); vHoloV = normalize(-mvPosition.xyz);
        vHoloY = (modelMatrix * vec4(transformed, 1.0)).y;`);
    sh.fragmentShader = 'uniform vec3 uHoloColor; uniform float uTime, uKeep, uHoloAlpha, uGain, uReveal, uRevealW;\nvarying vec3 vHoloN; varying vec3 vHoloV; varying float vHoloY;\n' + sh.fragmentShader
      .replace('#include <opaque_fragment>', `
        if (vHoloY > uReveal) discard;                       // aparición: lo que está sobre la línea aún no existe
        float edge = uReveal > 1e3 ? 0.0 : 1.0 - smoothstep(0.0, uRevealW, uReveal - vHoloY);
        float fres = pow(1.0 - abs(dot(normalize(vHoloN), normalize(vHoloV))), 2.2);
        float lum = dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114));
        vec3 tint = uHoloColor * (0.08 + 0.62 * lum);
        vec3 col = mix(tint, diffuseColor.rgb * 0.62, uKeep);
        float scan = 0.86 + 0.14 * sin(vHoloY * 480.0 - uTime * 5.0);
        float sweep = 1.0 - smoothstep(0.0, 0.035, abs(fract(vHoloY * 0.45 - uTime * 0.22) - 0.5));
        col = (col * scan + uHoloColor * (fres * 0.75 + sweep * 0.22)) * uGain + uHoloColor * edge * 1.8;
        gl_FragColor = vec4(col, clamp(uHoloAlpha + fres * 0.35 + sweep * 0.2 + edge, 0.0, 1.0) * diffuseColor.a);`);
  };
  return m;
}

const NOISE_GLSL = /* glsl */`
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z); vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}`;

const lerp = (a, b, k) => a + (b - a) * k;
const damp = (a, b, rate, dt) => lerp(a, b, 1 - Math.exp(-rate * dt));

export class AvatarStage {
  constructor(container) {
    this.el = container;
    this.mode = 'holo';          // 'holo' | 'vrm'
    this.view = 'normal';        // 'normal' | 'pyramid'
    this.level = 0; this.levelS = 0;
    this.state = { listening: 0, thinking: 0, speaking: 0 };
    this.target = { ...EMO.neutral, intensity: 1, face: FACES.neutral, emotion: 'neutral' };
    this.cur = { turb: 0.1, swirl: 0.25, rings: 0.2, bob: 0.05, intensity: 1, color: new THREE.Color(EMO.neutral.color),
                 face: { ...FACES.neutral, bl: [...FACES.neutral.bl], br: [...FACES.neutral.br] } };
    this.blink = { t: 0, next: 2.5, v: 1 };
    this.vrm = null; this.vrmWeights = {};
    this.vrmStyle = 'holo';      // 'holo' | 'natural'
    this.framing = 'medium';     // 'close' | 'medium' | 'full'
    this.pose = { hx: 0, hz: 0, sx: 0, arm: 0, bounce: 0.3 };
    this.holoU = { uTime: { value: 0 }, uHoloColor: { value: new THREE.Color(EMO.neutral.color) },
                   uKeep: { value: 0.4 }, uHoloAlpha: { value: 0.72 }, uGlitch: { value: 0 }, uGain: { value: 1 },
                   uReveal: { value: 1e4 }, uRevealW: { value: 0.08 } };
    this.reveal = { p: 1, dur: 2.6, running: false };   // aparición: p 0 → 1
    this.userLevel = 0; this.userLevelS = 0;             // voz del usuario mientras graba
    this.gest = null; this.lastGest = -1e9; this.nodT = 1e9;
    this.armCur = {};
    this.glitch = { t: 0, next: 4 };
    this.timer = new THREE.Timer(); this.elapsed = 0;

    const r = this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' });
    r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    r.setClearColor(0x000000, 1);
    r.outputColorSpace = THREE.SRGBColorSpace;
    container.append(r.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(32, 1, 0.05, 100);
    this.focus = { target: new THREE.Vector3(0, -0.3, 0), dist: 8.2 };

    this.composer = new EffectComposer(r);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 1.1, 0.55, 0.12);
    this.composer.addPass(this.bloom);
    this.composer.addPass(new OutputPass());

    this._buildHolo();
    this.lights = new THREE.Group();
    const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(1, 1.5, 2.5);
    const rim = new THREE.DirectionalLight(0x9fdcff, 0.9); rim.position.set(-1.5, 1, -2);
    this.lights.add(key, rim);
    this.lights.visible = false;
    this.scene.add(this.lights);

    new ResizeObserver(() => this._resize()).observe(container);
    this._resize();
    r.setAnimationLoop(() => this._frame());
  }

  // ── API ───────────────────────────────────────────────────────────────
  setEmotion({ emotion, intensity = 1, avatar }) {
    const p = EMO[emotion] || EMO.neutral, prev = this.target.emotion;
    this.target = { ...p, intensity, face: FACES[avatar] || FACES.neutral, emotion };
    // Al cambiar de emoción, un gesto que la acompaña (no más de uno cada 2.5 s).
    if (emotion !== prev && EMO_GESTURE[emotion] && this.elapsed - this.lastGest > 2.5) this.gesture(EMO_GESTURE[emotion]);
  }
  setLevel(x) { this.level = Math.max(0, Math.min(1, x)); }
  setUserLevel(x) { this.userLevel = Math.max(0, Math.min(1, x)); }
  setState(name, on) {
    const was = this.state[name]; this.state[name] = on ? 1 : 0;
    if (name === 'thinking' && on && !was) this.gesture('think');
    if (name === 'thinking' && !on && was) this.release('think');
  }
  // Aparición: el holograma se dibuja de abajo arriba desde el proyector (en estilo natural, al terminar se solidifica).
  hide() { this.reveal = { p: 0, dur: 2.6, running: false }; this._revealLook(); }
  materialize(dur = 2.6) {   // devuelve una promesa que se cumple al terminar de aparecer
    this.reveal.done?.();
    return new Promise(done => { this.reveal = { p: 0, dur, running: true, done }; this._revealLook(); });
  }
  get revealed() { return this.reveal.p >= 1; }
  nod() { this.nodT = 0; }
  gesture(name, { force = false } = {}) {
    const g = GESTURES[name];
    if (!g || (!force && this.gest && !this.gest.done && this.gest.name === 'wave')) return false;
    this.gest = { name, t: 0, rt: 0, release: false, done: false, ...g };
    if (name !== 'think') this.lastGest = this.elapsed;    // pensar no retrasa el gesto de la respuesta
    return true;
  }
  release(name) { if (this.gest?.name === name) this.gest.release = true; }
  setView(view) { this.view = view; this._resize(); }
  setVRMStyle(style) { this.vrmStyle = style; if (this.vrm) this._applyVRMStyle(); }
  cycleFraming() {
    this.framing = { close: 'medium', medium: 'full', full: 'close' }[this.framing];
    if (this.mode === 'vrm') this.focus = this._vrmFocus();
    return this.framing;
  }

  async loadVRM(source) {
    const loader = new GLTFLoader();
    loader.register(p => new VRMLoaderPlugin(p));
    const gltf = typeof source === 'string' ? await loader.loadAsync(source)
                                            : await new Promise((ok, err) => loader.parse(source, '', ok, err));
    const vrm = gltf.userData.vrm;
    if (!vrm) throw new Error('el archivo no es un modelo VRM');
    VRMUtils.removeUnnecessaryVertices(gltf.scene);
    VRMUtils.combineSkeletons?.(gltf.scene);
    VRMUtils.rotateVRM0(vrm);                         // los VRM 0.x miran hacia -Z
    vrm.scene.traverse(o => { o.frustumCulled = false; });
    if (this.vrm) { this.scene.remove(this.vrm.scene); VRMUtils.deepDispose(this.vrm.scene); }
    this.vrm = vrm;
    this.scene.add(vrm.scene);
    const h = vrm.humanoid;
    const arm = (n, z) => { const b = h.getNormalizedBoneNode(n); if (b) b.rotation.z = z; };
    arm('leftUpperArm', -1.2); arm('rightUpperArm', 1.2);    // de pose T a brazos abajo
    arm('leftLowerArm', -0.15); arm('rightLowerArm', 0.15);
    vrm.update(0);
    const head = h.getNormalizedBoneNode('head') || h.getNormalizedBoneNode('neck');
    const hp = new THREE.Vector3(); head.getWorldPosition(hp);
    this.headY = hp.y;                                 // ≈ estatura del modelo, para encuadrar cualquier tamaño
    this.topY = Math.max(hp.y, new THREE.Box3().setFromObject(vrm.scene).max.y);  // coronilla/pelo
    this.hipsRestY = h.getNormalizedBoneNode('hips')?.position.y ?? 0;
    if (vrm.lookAt) vrm.lookAt.target = this.camera;   // los ojos siguen a la cámara
    vrm.scene.traverse(o => {
      if (!o.isMesh) return;
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      o.userData.natural = o.material;
      const holo = mats.map(mt => {
        if (mt.isOutline) { const inv = new THREE.MeshBasicMaterial(); inv.visible = false; return inv; }
        return holoMaterial(mt, this.holoU);
      });
      o.userData.holo = Array.isArray(o.material) ? holo : holo[0];
    });
    this._applyVRMStyle();
    this.useMode('vrm');
  }

  _holoLook() { return this.vrmStyle === 'holo' || this.reveal.p < 1; }
  _revealLook() { if (this.vrm) this._applyVRMStyle(); else if (this.mode === 'vrm') this.useMode('vrm'); }

  _applyVRMStyle() {
    const holo = this._holoLook();
    this.vrm.scene.traverse(o => { if (o.isMesh) o.material = holo ? o.userData.holo : o.userData.natural; });
    if (this.mode === 'vrm') this.useMode('vrm');
  }

  _vrmFocus() {
    const H = this.headY || 1.4;
    if (this.view === 'pyramid' || this.framing === 'full') {
      // Cuerpo entero: del proyector (≈ −0.06 H) a la coronilla real, con margen; fov vertical 32°.
      const lo = -0.06 * H, hi = (this.topY || H * 1.15) + 0.04 * H;
      return { target: new THREE.Vector3(0, (lo + hi) / 2, 0), dist: (hi - lo) * 1.08 / (2 * Math.tan(THREE.MathUtils.degToRad(16))) };
    }
    if (this.framing === 'close') return { target: new THREE.Vector3(0, H - 0.12 * H / 1.4, 0), dist: 1.55 * H / 1.4 };
    return { target: new THREE.Vector3(0, H * 0.86, 0), dist: H * 1.12 };
  }

  useMode(mode) {
    if (mode === 'vrm' && !this.vrm) return;
    this.mode = mode;
    const vrm = mode === 'vrm', holoStyle = vrm && this._holoLook();
    if (this.vrm) this.vrm.scene.visible = vrm;
    // Con VRM se quedan el proyector, el haz y las partículas, escalados a la estatura del modelo.
    for (const o of [this.core, this.lattice, this.face, ...this.rings]) o.visible = !vrm;
    this.base.visible = this.particles.visible = !vrm || holoStyle;
    const s = vrm ? (this.headY || 1.4) / 3.0 : 1;
    this.holo.scale.setScalar(s);
    this.fxY = vrm ? 2.15 * s : 0;
    this.lights.visible = vrm && !holoStyle;
    this.focus = vrm ? this._vrmFocus() : { target: new THREE.Vector3(0, -0.3, 0), dist: 8.2 };
    this.bloom.strength = holoStyle ? 0.45 : vrm ? 0.18 : 0.9;
    this.bloom.threshold = holoStyle ? 0.55 : vrm ? 0.92 : 0.12;
    this.particles.material.uniforms.uFade.value = vrm ? 0.3 : 1;
    this._resize();
  }

  // ── Holograma procedural ──────────────────────────────────────────────
  _buildHolo() {
    const g = this.holo = new THREE.Group();
    this.scene.add(g);
    this.uniforms = {
      uTime: { value: 0 }, uColor: { value: new THREE.Color(EMO.neutral.color) },
      uTurb: { value: 0.1 }, uLevel: { value: 0 }, uSwirl: { value: 0.25 }, uGlow: { value: 1 },
    };
    const U = this.uniforms;

    // Núcleo: esfera deformada por ruido (más con la voz), con brillo de borde (fresnel).
    const coreMat = new THREE.ShaderMaterial({
      uniforms: U, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: NOISE_GLSL + /* glsl */`
        uniform float uTime, uTurb, uLevel; varying vec3 vN; varying vec3 vV; varying float vD;
        void main(){
          float n = snoise(normal * 1.6 + vec3(0.0, uTime * 0.35, 0.0));
          float d = n * (uTurb + uLevel * 0.10);
          vec3 p = position + normal * d; vD = d;
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: /* glsl */`
        uniform vec3 uColor; uniform float uGlow, uTime; varying vec3 vN; varying vec3 vV; varying float vD;
        void main(){
          float f = pow(1.0 - abs(dot(vN, vV)), 2.2);
          float bands = 0.5 + 0.5 * sin(vD * 40.0 + uTime * 2.0);
          vec3 c = uColor * (0.05 + 1.25 * f + 0.10 * bands) * uGlow;
          gl_FragColor = vec4(c, 0.55 * f + 0.06);
        }`,
    });
    this.core = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 48), coreMat);
    g.add(this.core);

    // Malla de alambre interior que gira despacio.
    this.lattice = new THREE.LineSegments(
      new THREE.WireframeGeometry(new THREE.IcosahedronGeometry(0.82, 2)),
      new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.10, blending: THREE.AdditiveBlending, depthWrite: false }));
    g.add(this.lattice);

    // Rostro: lienzo 2D con trazos luminosos, como textura delante del núcleo.
    this.faceCanvas = document.createElement('canvas');
    this.faceCanvas.width = this.faceCanvas.height = 512;
    this.faceCtx = this.faceCanvas.getContext('2d');
    this.faceTex = new THREE.CanvasTexture(this.faceCanvas);
    this.faceTex.colorSpace = THREE.SRGBColorSpace;
    this.face = new THREE.Mesh(new THREE.PlaneGeometry(1.7, 1.7),
      new THREE.MeshBasicMaterial({ map: this.faceTex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
    this.face.position.z = 1.02;
    g.add(this.face);

    // Partículas en una capa esférica que giran alrededor del núcleo.
    const N = 2600, pos = new Float32Array(N * 3), seed = new Float32Array(N);
    for (let i = 0; i < N; i++) {
      const u = Math.random() * 2 - 1, th = Math.random() * Math.PI * 2, rr = 1.35 + Math.pow(Math.random(), 1.8) * 1.6;
      const s = Math.sqrt(1 - u * u);
      pos.set([rr * s * Math.cos(th), rr * u * 0.85, rr * s * Math.sin(th)], i * 3);
      seed[i] = Math.random();
    }
    const pg = new THREE.BufferGeometry();
    pg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    pg.setAttribute('seed', new THREE.BufferAttribute(seed, 1));
    this.particles = new THREE.Points(pg, new THREE.ShaderMaterial({
      uniforms: { ...U, uSpin: { value: 0 }, uPix: { value: 1 }, uFade: { value: 1 } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: /* glsl */`
        uniform float uTime, uSpin, uLevel, uPix; attribute float seed; varying float vA;
        void main(){
          float a = uSpin * (0.6 + seed * 0.8);
          float c = cos(a), s = sin(a);
          vec3 p = vec3(c * position.x - s * position.z, position.y, s * position.x + c * position.z);
          p *= 1.0 + 0.06 * sin(uTime * 1.3 + seed * 30.0) + uLevel * 0.10 * seed;
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          gl_PointSize = (1.2 + seed * 2.6) * uPix * (5.0 / -mv.z);
          vA = 0.35 + 0.65 * fract(seed * 7.0 + uTime * 0.15);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: /* glsl */`
        uniform vec3 uColor; uniform float uGlow, uFade; varying float vA;
        void main(){ float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard;
          gl_FragColor = vec4(uColor * 1.2 * uGlow, (1.0 - d * 2.0) * vA * 0.75 * uFade); }`,
    }));
    g.add(this.particles);

    // Anillos orbitales.
    this.rings = [];
    for (const [r, tilt, w] of [[1.55, 1.2, 0.012], [1.85, -0.9, 0.008], [2.2, 0.3, 0.006]]) {
      const m = new THREE.Mesh(new THREE.RingGeometry(r - w, r + w, 160),
        new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.5, side: THREE.DoubleSide,
                                       blending: THREE.AdditiveBlending, depthWrite: false }));
      m.rotation.x = Math.PI / 2 + tilt * 0.35; m.rotation.y = tilt;
      this.rings.push(m); g.add(m);
    }

    // Proyector: disco en el piso y haz de luz hacia el núcleo.
    this.base = new THREE.Group(); this.base.position.y = -2.15; g.add(this.base);
    const baseRing = new THREE.Mesh(new THREE.RingGeometry(0.85, 1.0, 96),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }));
    baseRing.rotation.x = -Math.PI / 2;
    const inner = new THREE.Mesh(new THREE.CircleGeometry(0.7, 64),
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.12, blending: THREE.AdditiveBlending }));
    inner.rotation.x = -Math.PI / 2;
    const beam = new THREE.Mesh(new THREE.CylinderGeometry(1.3, 0.75, 2.2, 64, 1, true),
      new THREE.ShaderMaterial({
        uniforms: U, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
        vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
        fragmentShader: /* glsl */`
          uniform vec3 uColor; uniform float uTime; varying vec2 vUv;
          void main(){ float a = (1.0 - vUv.y) * 0.10 * (0.75 + 0.25 * sin(vUv.x * 60.0 + uTime * 3.0));
            gl_FragColor = vec4(uColor, a); }`,
      }));
    beam.position.y = 1.1;
    this.baseMats = [baseRing.material, inner.material];
    this.base.add(baseRing, inner, beam);
  }

  _drawFace(dt, t) {
    const ctx = this.faceCtx, S = 512 / 200, f = this.cur.face, col = '#' + this.cur.color.getHexString();
    ctx.clearRect(0, 0, 512, 512);
    ctx.save(); ctx.scale(S, S);
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.strokeStyle = ctx.fillStyle = col;
    ctx.shadowColor = col; ctx.shadowBlur = 6;
    const look = Math.sin(t * 0.37) * 2.5 + this.state.thinking * Math.sin(t * 2.1) * 3;
    // cejas
    ctx.lineWidth = 4.2;
    for (const [x0, x1, b] of [[60, 88, f.bl], [112, 140, f.br]]) {
      ctx.beginPath(); ctx.moveTo(x0, b[0] - 2); ctx.lineTo(x1, b[1] - 2); ctx.stroke();
    }
    // ojos (parpadeo y apertura por emoción; más abiertos al escuchar)
    const open = Math.max(0.08, this.blink.v * f.eye * (1 + 0.15 * this.state.listening));
    for (const cx of [74, 126]) {
      ctx.beginPath(); ctx.ellipse(cx + look, 96, 7.5, 9 * open, 0, 0, Math.PI * 2); ctx.fill();
    }
    // boca: curva superior fija + inferior que se abre con la voz
    const w = f.mw, c = f.mc, y = 138, o = this.levelS * 22;
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(100 - w, y - c * 0.25);
    ctx.quadraticCurveTo(100, y + c * 0.75, 100 + w, y - c * 0.25);
    if (o > 0.8) {
      ctx.quadraticCurveTo(100, y + c * 0.75 + o * 2, 100 - w, y - c * 0.25);
      ctx.globalAlpha = 0.25; ctx.fill(); ctx.globalAlpha = 1;
    }
    ctx.stroke();
    ctx.restore();
    this.faceTex.needsUpdate = true;
  }

  // ── Animación ──────────────────────────────────────────────────────────
  _frame() {
    this.timer.update(); const dt = Math.min(0.05, this.timer.getDelta()); this.elapsed += dt;
    const t = this.elapsed, T = this.target, C = this.cur;
    this.levelS = damp(this.levelS, this.level, this.level > this.levelS ? 30 : 12, dt);
    this.userLevelS = damp(this.userLevelS, this.userLevel, this.userLevel > this.userLevelS ? 25 : 6, dt);
    const R = this.reveal;
    if (R.running) { R.p = Math.min(1, R.p + dt / R.dur); if (R.p >= 1) { R.running = false; this._revealLook(); R.done?.(); R.done = null; } }
    this.nodT += dt;
    const G = this.gest;
    if (G && !G.done) {
      G.t += dt; if (G.release) G.rt += dt;
      if (G.hold ? G.release && G.rt > 0.5 : G.t > G.dur) G.done = true;
    }
    const k = 0.5 + 0.5 * T.intensity;
    C.turb = damp(C.turb, T.turb * k + 0.05 * this.state.thinking, 3, dt);
    C.swirl = damp(C.swirl, T.swirl * k + 0.6 * this.state.thinking, 2, dt);
    C.rings = damp(C.rings, T.rings * k + 1.2 * this.state.thinking, 2, dt);
    C.bob = damp(C.bob, T.bob, 2, dt);
    C.color.lerp(new THREE.Color(T.color), 1 - Math.exp(-3 * dt));
    for (const key of ['eye', 'mw', 'mc']) C.face[key] = damp(C.face[key], T.face[key], 8, dt);
    for (const key of ['bl', 'br']) for (let i = 0; i < 2; i++) C.face[key][i] = damp(C.face[key][i], T.face[key][i], 8, dt);

    // parpadeo
    this.blink.t += dt;
    if (this.blink.t > this.blink.next) { this.blink.t = 0; this.blink.next = 2 + Math.random() * 3.5; }
    this.blink.v = this.blink.t < 0.14 ? Math.abs(Math.cos((this.blink.t / 0.14) * Math.PI)) : 1;

    this._animHolo(dt, t);
    if (this.mode === 'vrm' && this.vrm) this._animVRM(dt, t);
    this._render();
  }

  _animHolo(dt, t) {
    const U = this.uniforms, C = this.cur;
    const rp = this.reveal.p, burst = Math.sin(Math.PI * rp);     // destello durante la aparición
    U.uTime.value = t; U.uTurb.value = C.turb + burst * 0.15; U.uLevel.value = Math.max(this.levelS, this.userLevelS * 0.8);
    U.uColor.value.copy(C.color);
    const lum = 0.2126 * C.color.r + 0.7152 * C.color.g + 0.0722 * C.color.b;
    const norm = 0.42 / Math.max(0.25, lum);
    U.uGlow.value = norm * (0.8 + 0.1 * this.levelS + 0.2 * this.state.listening + 0.25 * this.userLevelS
                            + 0.12 * Math.sin(t * 4) * this.state.thinking) * (1 + 1.2 * burst);
    this.particles.material.uniforms.uSpin.value += dt * (C.swirl + burst * 2.5);
    this.particles.material.uniforms.uFade.value = (this.mode === 'vrm' ? 0.3 : 1) * (0.25 + 0.75 * rp) + burst * 0.6;
    this.holo.position.y = (this.fxY || 0) + (this.mode === 'holo' ? Math.sin(t * 1.1) * C.bob : 0);
    if (this.mode !== 'holo') return;               // con VRM: solo partículas, proyector y haz
    this.core.rotation.y += dt * 0.12;
    this.lattice.rotation.y -= dt * 0.25; this.lattice.rotation.x += dt * 0.07;
    this.lattice.material.color.copy(C.color);
    this.rings.forEach((r, i) => { r.rotation.z += dt * C.rings * (i % 2 ? -1 : 1) * (1 + i * 0.4); r.material.color.copy(C.color); });
    this.baseMats.forEach(m => m.color.copy(C.color));
    const s = 1 + this.levelS * 0.04 - this.state.listening * 0.03 + this.userLevelS * 0.05;
    const k = Math.max(1e-3, rp >= 1 ? 1 : 1 + 2.7 * Math.pow(rp - 1, 3) + 1.7 * Math.pow(rp - 1, 2));  // easeOutBack
    this.core.scale.setScalar(s * k); this.lattice.scale.setScalar(k);
    this.rings.forEach(r => r.scale.setScalar(k));
    this.face.material.opacity = smooth(Math.max(0, Math.min(1, (rp - 0.5) / 0.5)));
    this.face.position.y = Math.sin(t * 0.8) * 0.02;
    this._drawFace(dt, t);
  }

  _animVRM(dt, t) {
    const vrm = this.vrm, em = vrm.expressionManager, h = vrm.humanoid;
    const want = VRM_EXPR[this.target.emotion] || {};
    for (const n of VRM_NAMES) {
      const goal = (want[n] || 0) * (0.5 + 0.5 * this.target.intensity);
      this.vrmWeights[n] = damp(this.vrmWeights[n] || 0, goal, 6, dt);
      em?.setValue(n, this.vrmWeights[n]);
    }
    const lip = Math.min(1, this.levelS * 1.6);
    const U2 = this.userLevelS, L = this.state.listening, Th = this.state.thinking;
    em?.setValue('aa', lip);
    em?.setValue('oh', lip * 0.35 * (0.5 + 0.5 * Math.sin(t * 9)));
    em?.setValue('blink', (1 - this.blink.v) * (1 - (this.vrmWeights.happy || 0)));
    // Mientras el usuario habla: abre un poco los ojos (atenta), sin pisar la emoción actual.
    if (!want.surprised) em?.setValue('surprised', Math.max(this.vrmWeights.surprised || 0, U2 * 0.18));

    // Postura: la de la emoción, suavizada, más escuchar (inclinarse, ladear y asentir con la voz del usuario)
    // y pensar (mirar arriba de lado).
    const P = POSE[this.target.emotion] || POSE.neutral, k = 0.5 + 0.5 * this.target.intensity, ps = this.pose;
    for (const key of ['hx', 'hz', 'sx', 'arm', 'bounce']) ps[key] = damp(ps[key], (P[key] || 0) * (key === 'bounce' ? 1 : k), 4, dt);
    const bone = n => h.getNormalizedBoneNode(n);
    const head = bone('head'), neck = bone('neck'), spine = bone('spine'), chest = bone('upperChest') || bone('chest');
    const hips = bone('hips');
    const talk = this.levelS;

    // Gesto activo: peso con entrada/salida suave; los huesos del brazo van del reposo a la pose del gesto.
    const G = this.gest;
    let gw = 0, gp = {};
    if (G && !G.done) {
      gw = smooth(Math.min(1, G.t / 0.4));
      if (G.hold) { if (G.release) gw *= 1 - smooth(Math.min(1, G.rt / 0.5)); }
      else gw *= 1 - smooth(Math.max(0, Math.min(1, (G.t - (G.dur - 0.5)) / 0.5)));
      gp = G.pose(G.t);
    } else if (this.state.speaking && talk > 0.05 && this.elapsed - this.lastGest > 3.5 && Math.random() < dt * 0.4) {
      this.gesture(Math.random() < 0.5 ? 'beatR' : 'beatL');   // al hablar, de vez en cuando apoya con la mano
    }
    const nod = this.nodT < 0.9 ? 0.09 * Math.pow(Math.max(0, Math.sin(this.nodT * Math.PI / 0.45)), 2) : 0;   // «entendido»
    const gh = gp.head || [0, 0, 0];

    if (head) {
      head.rotation.x = ps.hx + 0.03 * Math.sin(t * 0.9) + L * (0.03 + 0.07 * U2 * Math.max(0, Math.sin(t * 5.5))) - Th * 0.08
                        + talk * 0.05 * Math.sin(t * 7) + nod + gh[0] * gw;
      head.rotation.y = Math.sin(t * 0.5) * 0.07 + Th * 0.18 + talk * 0.04 * Math.sin(t * 3.3) + gh[1] * gw;
      head.rotation.z = ps.hz + Math.sin(t * 0.7) * 0.03 + Th * 0.09 + L * 0.07 + gh[2] * gw;
    }
    if (neck) neck.rotation.y = Math.sin(t * 0.33) * 0.04;
    const breath = Math.sin(t * 1.7);
    if (chest) chest.rotation.x = breath * 0.018;
    if (spine) { spine.rotation.x = ps.sx + L * 0.05 + U2 * 0.04; spine.rotation.y = Math.sin(t * 0.4) * 0.03; }
    if (hips) hips.position.y = this.hipsRestY + Math.abs(Math.sin(t * 4.2)) * 0.006 * ps.bounce * (0.3 + talk);

    // Brazos: reposo (abajo, según la emoción, con la respiración) mezclado con el gesto.
    const armZ = 1.2 - ps.arm - breath * 0.015, sh = breath * 0.012 - Math.max(0, -ps.arm) * 0.6;
    const rest = {
      rightUpperArm: [0, 0, armZ], leftUpperArm: [0, 0, -armZ],
      rightLowerArm: [0, 0, 0.15], leftLowerArm: [0, 0, -0.15],
      rightHand: [0, 0, 0], leftHand: [0, 0, 0],
      rightShoulder: [0, 0, sh], leftShoulder: [0, 0, -sh],
    };
    for (const n of ARM_BONES) {
      const b = bone(n); if (!b) continue;
      const r = rest[n], g = gp[n], cur = this.armCur[n] ||= [...r];
      for (let i = 0; i < 3; i++) cur[i] = damp(cur[i], g ? lerp(r[i], g[i], gw) : r[i], 12, dt);
      b.rotation.set(cur[0], cur[1], cur[2]);
    }
    // Dedos algo curvados (la pose T del modelo los trae rectos).
    for (const f of FINGERS) {
      const c = f.endsWith('Distal') ? 0.32 : 0.22;
      const l = bone('left' + f), r = bone('right' + f);
      if (l) l.rotation.z = -c; if (r) r.rotation.z = c;
    }

    // Holograma: color de la emoción, brillo con la voz del usuario, aparición y cortes de señal ocasionales.
    const U = this.holoU;
    U.uTime.value = t;
    U.uHoloColor.value.copy(this.cur.color);
    const lum = 0.2126 * this.cur.color.r + 0.7152 * this.cur.color.g + 0.0722 * this.cur.color.b;
    const rp = this.reveal.p;
    U.uGain.value = (0.55 / Math.max(0.3, lum)) * (0.95 + 0.1 * this.levelS + 0.3 * U2) * (1 + 0.5 * Math.sin(Math.PI * rp));
    U.uReveal.value = rp >= 1 ? 1e4 : lerp(-0.05, (this.topY || 1.6) + 0.08, easeInOut(rp));
    U.uRevealW.value = 0.05 * (this.headY || 1.4);
    this.glitch.t += dt;
    if (this.glitch.t > this.glitch.next) { this.glitch.t = 0; this.glitch.next = 2 + Math.random() * (['fear', 'anger'].includes(this.target.emotion) ? 2 : 6); }
    U.uGlitch.value = this.glitch.t < 0.12 || (rp < 1 && rp > 0 && Math.random() < 0.08) ? 1 : 0;
    vrm.update(dt);
  }

  _placeCamera(angle, roll, zoom = 1) {
    const { target } = this.focus, dist = this.focus.dist * zoom, cam = this.camera;
    cam.position.set(target.x + Math.sin(angle) * dist, target.y + dist * 0.05, target.z + Math.cos(angle) * dist);
    cam.up.set(0, 1, 0); cam.lookAt(target);
    if (roll) cam.rotateZ(roll);
  }

  _render() {
    const r = this.renderer, W = this.w, H = this.h;
    if (this.view === 'pyramid') {
      // Pirámide holográfica (Pepper's ghost): 4 vistas alrededor del centro, la cabeza hacia el borde.
      r.setScissorTest(true);
      r.setViewport(0, 0, W, H); r.setScissor(0, 0, W, H); r.clear();
      const s = Math.min(W, H) / 3, cx = W / 2, cy = H / 2;
      const views = [   // [x, y (origen abajo-izq), ángulo de cámara, giro de imagen]
        [cx - s / 2, cy - 1.5 * s, 0, Math.PI],           // abajo: frente
        [cx + 0.5 * s, cy - s / 2, Math.PI / 2, -Math.PI / 2],  // derecha
        [cx - s / 2, cy + 0.5 * s, Math.PI, 0],           // arriba: espalda
        [cx - 1.5 * s, cy - s / 2, -Math.PI / 2, Math.PI / 2],  // izquierda
      ];
      this.camera.aspect = 1; this.camera.updateProjectionMatrix();
      for (const [x, y, a, roll] of views) {
        this._placeCamera(a, roll, this.mode === 'vrm' ? 1 : 0.72);
        r.setViewport(x, y, s, s); r.setScissor(x, y, s, s);
        r.render(this.scene, this.camera);
      }
      r.setScissorTest(false);
    } else {
      this.camera.aspect = W / H; this.camera.updateProjectionMatrix();
      this._placeCamera(Math.sin(this.elapsed * 0.15) * 0.12, 0);
      this.composer.render();
    }
  }

  _resize() {
    if (this.mode === 'vrm' && this.vrm) this.focus = this._vrmFocus();
    const w = this.w = Math.max(1, this.el.clientWidth), h = this.h = Math.max(1, this.el.clientHeight);
    this.renderer.setSize(w, h, false);
    this.composer.setSize(w, h);
    this.bloom.resolution.set(w, h);
    this.particles.material.uniforms.uPix.value = this.renderer.getPixelRatio() * (this.view === 'pyramid' ? Math.min(w, h) / 3 : h) / 500;
  }
}
