// 2.5D model of the rig, drawn with three.js.
//
// Layout follows the top view of the real rig: the poke box with ports A, B
// and C at the back (-z), the sliding door in the middle, and the turntable
// with four chambers at the front (+z). Units are roughly millimetres.
//
// The scene only draws. It reports clicks through `onSelect` and `onAction`,
// and app.js pushes the device state in with `update(view)`.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";

// ---------------------------------------------------------------- geometry

const TABLE_R = 160;          // turntable radius
const CH_HALF = 40;           // inner half-width of a chamber
const CH_WALL = 4;            // chamber wall thickness
const CH_CURVE = 66;          // radius at which the U bends
const CH_END = 150;           // outer end of the chamber arms
const CH_H = 42;              // chamber wall height
const DIV_H = 74;             // divider height
const DOOR_Z = -166;          // door plane
const DOOR_HALF = 52;         // half-width of the door opening
const DOOR_H = 92;
const DOOR_TRAVEL = 112;      // the door slides this far to the left to open
const BOX_H = 118;            // poke box wall height
const BOX = {                 // poke box outline, z grows toward the viewer
  neckHalf: 46, neckEnd: -206,
  bodyHalf: 98, bodyStart: -258, back: -384,
};
const PORT_Y = 34;            // height of the poke holes

const COLORS = {
  alu: 0xd3d6db,
  aluDark: 0xa9aeb6,
  printed: 0x9097a0,
  floor: 0x5f656d,
  bench: 0xf3f3f1,
  acrylic: 0xdfeaf0,
  hub: 0x4a4f57,
  ledOff: 0x3a3d42,
  led: 0x9cff6a,
  beamBroken: 0xff8a1f,
  water: 0x3aa7ff,
  sensorIdle: 0x6b2a2a,
  sensorHigh: 0xff3b30,
  hover: 0x1b3a66,
  select: 0x2f6fde,
};

export function createScene(container, { onSelect, onAction }) {
  // ---------------------------------------------------------------- setup
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  container.appendChild(renderer.domElement);

  const labels = new CSS2DRenderer();
  labels.domElement.className = "scene-labels";
  container.appendChild(labels.domElement);

  const scene = new THREE.Scene();

  // An orthographic camera gives the flat "2.5D" look: no perspective
  // distortion, sizes read the same everywhere on the rig.
  const VIEW_H = 640;
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, -4000, 4000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.12;
  controls.enablePan = true;
  controls.screenSpacePanning = true;
  controls.minZoom = 0.6;
  controls.maxZoom = 4;
  controls.minPolarAngle = 0;
  controls.maxPolarAngle = THREE.MathUtils.degToRad(72);
  const TARGET = new THREE.Vector3(0, 20, -95);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa3ad, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.9);
  sun.position.set(-260, 620, 380);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -460, right: 460, top: 460, bottom: -460, near: 10, far: 1600 });
  sun.shadow.bias = -0.0005;
  sun.target.position.set(0, 0, -100);
  scene.add(sun, sun.target);

  const mat = (color, extra = {}) =>
    new THREE.MeshStandardMaterial({ color, roughness: 0.62, metalness: 0.05, ...extra });

  // ---------------------------------------------------------------- helpers

  function mesh(geometry, material, { cast = true, receive = true } = {}) {
    const m = new THREE.Mesh(geometry, material);
    m.castShadow = cast;
    m.receiveShadow = receive;
    return m;
  }

  // A vertical wall from (x1, z1) to (x2, z2) standing on y = y0.
  function wall(x1, z1, x2, z2, h, t, material, y0 = 0) {
    const len = Math.hypot(x2 - x1, z2 - z1);
    const m = mesh(new THREE.BoxGeometry(len, h, t), material);
    m.position.set((x1 + x2) / 2, y0 + h / 2, (z1 + z2) / 2);
    m.rotation.y = -Math.atan2(z2 - z1, x2 - x1);
    return m;
  }

  // Extrude a 2D outline upward. Shape (x, y) maps to world (x, -z).
  function prism(shape, h, material, y0 = 0) {
    const g = new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false, curveSegments: 32 });
    g.rotateX(-Math.PI / 2);
    const m = mesh(g, material);
    m.position.y = y0;
    return m;
  }

  function stripeTexture(period, color = "#c4ccd3", bg = "#eef2f5") {
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const g = c.getContext("2d");
    g.fillStyle = bg;
    g.fillRect(0, 0, 64, 64);
    g.fillStyle = color;
    g.fillRect(28, 0, 8, 64);
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(1 / period, 1 / period);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  function glowTexture() {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d");
    const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grad.addColorStop(0, "rgba(255,255,255,1)");
    grad.addColorStop(0.25, "rgba(255,255,255,0.55)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(c);
  }
  const GLOW = glowTexture();

  function glow(color, size) {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({
      map: GLOW, color, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
    }));
    s.scale.set(size, size, 1);
    return s;
  }

  // An HTML label pinned to a 3D point. Clicking it selects `sel`.
  function label(html, sel, cls = "") {
    const el = document.createElement("button");
    el.type = "button";
    el.className = `tag ${cls}`;
    el.innerHTML = html;
    if (sel) {
      el.dataset.sel = sel;
      el.addEventListener("pointerdown", (e) => e.stopPropagation());
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        onSelect(sel);
      });
    }
    return { el, obj: new CSS2DObject(el) };
  }

  // Tag every mesh under `group` as part of selectable component `sel` and
  // give it its own materials so it can be highlighted alone.
  const selectable = new Map(); // sel -> [mesh]
  function makeSelectable(group, sel) {
    group.traverse((o) => {
      if (!o.isMesh || o.userData.noPick) return;
      o.userData.sel = sel;
      if (!o.userData.noHighlight) {
        o.material = o.material.clone();
        o.userData.baseEmissive = o.material.emissive.getHex();
        if (!selectable.has(sel)) selectable.set(sel, []);
        selectable.get(sel).push(o);
      }
    });
  }

  // ---------------------------------------------------------------- bench

  const bench = mesh(new THREE.CircleGeometry(900, 64), mat(COLORS.bench, { roughness: 0.9 }), { cast: false });
  bench.rotation.x = -Math.PI / 2;
  bench.position.y = -22;
  scene.add(bench);
  // Follow the page's light / dark scheme.
  const dark = window.matchMedia("(prefers-color-scheme: dark)");
  const paintBench = () => bench.material.color.setHex(dark.matches ? 0x2e333b : COLORS.bench);
  dark.addEventListener("change", paintBench);
  paintBench();

  // ---------------------------------------------------------------- turntable

  const tableBase = new THREE.Group();
  const baseRing = mesh(new THREE.CylinderGeometry(TABLE_R - 18, TABLE_R - 10, 16, 72), mat(COLORS.hub, { roughness: 0.5 }));
  baseRing.position.y = -14;
  tableBase.add(baseRing);
  scene.add(tableBase);

  const table = new THREE.Group(); // rotates
  scene.add(table);

  const disc = mesh(
    new THREE.CylinderGeometry(TABLE_R, TABLE_R, 6, 96),
    mat(COLORS.acrylic, { transparent: true, opacity: 0.55, roughness: 0.15, metalness: 0.0 }),
    { cast: false }
  );
  disc.position.y = -3;
  table.add(disc);

  const rim = mesh(new THREE.TorusGeometry(TABLE_R, 1.2, 8, 128), mat(0xb8c6cf, { roughness: 0.2 }), { cast: false });
  rim.rotation.x = Math.PI / 2;
  table.add(rim);

  // Chamber outline: a U opening outward, bend near the centre.
  function chamberShape() {
    const a = CH_HALF, t = CH_WALL, c = CH_CURVE, R = CH_END;
    const s = new THREE.Shape();
    s.moveTo(-(a + t), R);
    s.lineTo(-(a + t), c);
    s.absarc(0, c, a + t, Math.PI, 2 * Math.PI, false);
    s.lineTo(a + t, R);
    s.lineTo(a, R);
    s.lineTo(a, c);
    s.absarc(0, c, a, 0, Math.PI, true);
    s.lineTo(-a, R);
    s.closePath();
    return s;
  }
  function chamberFloorShape() {
    const a = CH_HALF, c = CH_CURVE, R = CH_END;
    const s = new THREE.Shape();
    s.moveTo(-a, R);
    s.lineTo(-a, c);
    s.absarc(0, c, a, Math.PI, 2 * Math.PI, false);
    s.lineTo(a, R);
    s.closePath();
    return s;
  }

  const printed = mat(COLORS.printed, { roughness: 0.75 });
  const grating = new THREE.MeshStandardMaterial({ map: stripeTexture(9), roughness: 0.4, transparent: true, opacity: 0.9 });
  const chamberLabels = [];
  for (let k = 0; k < 4; k++) {
    const ch = new THREE.Group();
    ch.rotation.y = (k * Math.PI) / 2; // 0 at the door, 1 left, 2 front, 3 right
    ch.add(prism(chamberShape(), CH_H, printed));
    const floorGeo = new THREE.ShapeGeometry(chamberFloorShape(), 32);
    floorGeo.rotateX(-Math.PI / 2);
    const floor = mesh(floorGeo, grating, { cast: false });
    floor.position.y = 0.6;
    ch.add(floor);
    // Small tab at the bend, where the photo shows the number label.
    const tab = mesh(new THREE.BoxGeometry(22, 10, 8), mat(0xf4efe3));
    tab.position.set(0, CH_H - 4, -(CH_CURVE - CH_HALF - CH_WALL - 2));
    ch.add(tab);
    const { el, obj } = label(String(k), "table", "chamber");
    obj.position.set(0, CH_H + 6, -(CH_CURVE + 40));
    ch.add(obj);
    chamberLabels.push(el);
    table.add(ch);
  }

  // X-shaped dividers between the chambers.
  for (let k = 0; k < 4; k++) {
    const a = Math.PI / 4 + (k * Math.PI) / 2;
    const r1 = 64, r2 = TABLE_R - 4;
    table.add(wall(Math.sin(a) * r1, -Math.cos(a) * r1, Math.sin(a) * r2, -Math.cos(a) * r2, DIV_H, 3, printed));
  }
  const hub = mesh(new THREE.CylinderGeometry(14, 14, DIV_H + 4, 32), mat(COLORS.aluDark, { metalness: 0.4, roughness: 0.35 }));
  hub.position.y = (DIV_H + 4) / 2;
  table.add(hub);

  makeSelectable(table, "table");
  makeSelectable(tableBase, "table");

  // Table sensor: a small block at the rim on the right.
  const tableSensor = new THREE.Group();
  const tsBody = mesh(new THREE.BoxGeometry(18, 14, 26), mat(0x2b2e33));
  tsBody.position.y = -8;
  const tsLed = mesh(new THREE.SphereGeometry(3.2, 16, 12), mat(COLORS.sensorIdle, { emissive: 0x000000 }));
  tsLed.position.set(0, 1, 6);
  tsLed.userData.noHighlight = true;
  const tsGlow = glow(COLORS.sensorHigh, 34);
  tsGlow.position.copy(tsLed.position);
  tableSensor.add(tsBody, tsLed, tsGlow);
  tableSensor.position.set(TABLE_R + 14, 0, 30);
  scene.add(tableSensor);
  makeSelectable(tableSensor, "table");

  // Floating rotate buttons on both sides of the table.
  const rotCcw = label("⟲", null, "action");
  rotCcw.el.title = "Turn one chamber counter-clockwise";
  rotCcw.el.addEventListener("pointerdown", (e) => e.stopPropagation());
  rotCcw.el.addEventListener("click", (e) => { e.stopPropagation(); onAction("table-ccw"); });
  rotCcw.obj.position.set(-TABLE_R - 36, 10, 60);
  const rotCw = label("⟳", null, "action");
  rotCw.el.title = "Turn one chamber clockwise";
  rotCw.el.addEventListener("pointerdown", (e) => e.stopPropagation());
  rotCw.el.addEventListener("click", (e) => { e.stopPropagation(); onAction("table-cw"); });
  rotCw.obj.position.set(TABLE_R + 36, 10, 60);
  const tableTag = label("Table", "table", "part");
  tableTag.obj.position.set(0, 0, TABLE_R + 30);
  scene.add(rotCcw.obj, rotCw.obj, tableTag.obj);

  // ---------------------------------------------------------------- door

  const doorFixed = new THREE.Group();
  const alu = mat(COLORS.alu, { roughness: 0.45, metalness: 0.25 });
  const aluDark = mat(COLORS.aluDark, { roughness: 0.4, metalness: 0.35 });
  // Posts either side of the opening and a top bar.
  for (const sx of [-1, 1]) {
    const post = mesh(new THREE.BoxGeometry(8, DOOR_H + 10, 14), alu);
    post.position.set(sx * (DOOR_HALF + 6), (DOOR_H + 10) / 2, DOOR_Z);
    doorFixed.add(post);
  }
  // Rail housing reaching out to the left, where the door slides to.
  const railHousing = mesh(new THREE.BoxGeometry(DOOR_TRAVEL + 62, 22, 30), aluDark);
  railHousing.position.set(-DOOR_HALF - (DOOR_TRAVEL + 62) / 2 + 4, DOOR_H + 2, DOOR_Z);
  doorFixed.add(railHousing);
  const rod = mesh(new THREE.CylinderGeometry(2.4, 2.4, DOOR_TRAVEL + DOOR_HALF * 2 + 40, 12), mat(0xe9ecef, { metalness: 0.8, roughness: 0.2 }));
  rod.rotation.z = Math.PI / 2;
  rod.position.set(-DOOR_TRAVEL / 2 - 4, DOOR_H + 2, DOOR_Z + 18);
  doorFixed.add(rod);
  const topBar = mesh(new THREE.BoxGeometry(DOOR_HALF * 2 + 20, 8, 30), alu);
  topBar.position.set(0, DOOR_H + 14, DOOR_Z);
  doorFixed.add(topBar);
  scene.add(doorFixed);

  const door = new THREE.Group(); // slides along x
  const doorPlate = mesh(new THREE.BoxGeometry(DOOR_HALF * 2 + 4, DOOR_H - 8, 4), mat(0xc4c9cf, { roughness: 0.35, metalness: 0.3 }));
  doorPlate.position.set(0, (DOOR_H - 8) / 2 + 3, 0);
  const carriage = mesh(new THREE.BoxGeometry(34, 16, 26), mat(0x8d939b, { roughness: 0.5 }));
  carriage.position.set(-DOOR_HALF + 22, DOOR_H - 8, 0);
  door.add(doorPlate, carriage);
  door.position.set(0, 0, DOOR_Z);
  scene.add(door);
  makeSelectable(doorFixed, "door");
  makeSelectable(door, "door");

  // Door sensor: an IR beam across the opening on the table side.
  const beamMat = new THREE.MeshBasicMaterial({ color: COLORS.sensorIdle, transparent: true, opacity: 0.35 });
  const doorBeam = mesh(new THREE.CylinderGeometry(1.2, 1.2, DOOR_HALF * 2, 8), beamMat, { cast: false, receive: false });
  doorBeam.rotation.z = Math.PI / 2;
  doorBeam.position.set(0, 12, DOOR_Z + 12);
  doorBeam.userData.noHighlight = true;
  const beamGlow = glow(COLORS.sensorHigh, 60);
  beamGlow.position.copy(doorBeam.position);
  scene.add(doorBeam, beamGlow);
  makeSelectable(doorBeam, "door");

  const doorTag = label("Door", "door", "part");
  doorTag.obj.position.set(DOOR_HALF + 30, DOOR_H + 26, DOOR_Z);
  scene.add(doorTag.obj);

  // ---------------------------------------------------------------- poke box

  const box = new THREE.Group();
  const B = BOX;
  const outline = [
    [-B.neckHalf, DOOR_Z - 6], [-B.neckHalf, B.neckEnd], [-B.bodyHalf, B.bodyStart], [-B.bodyHalf, B.back],
    [B.bodyHalf, B.back], [B.bodyHalf, B.bodyStart], [B.neckHalf, B.neckEnd], [B.neckHalf, DOOR_Z - 6],
  ];
  const floorShape = new THREE.Shape(outline.map(([x, z]) => new THREE.Vector2(x, -z)));
  box.add(prism(floorShape, 3, mat(COLORS.floor, { roughness: 0.8 }), -3));
  const boxWall = mat(COLORS.alu, { roughness: 0.55, metalness: 0.15 });
  for (let i = 0; i < outline.length - 1; i++) {
    const [x1, z1] = outline[i], [x2, z2] = outline[i + 1];
    box.add(wall(x1, z1, x2, z2, BOX_H, 4, boxWall));
  }
  scene.add(box);
  makeSelectable(box, "system");

  // Ports: B on the back wall, A on the left wall, C on the right wall.
  const PORTS = {
    A: { pos: new THREE.Vector3(-B.bodyHalf + 2, PORT_Y, B.back + 58), face: new THREE.Vector3(1, 0, 0) },
    B: { pos: new THREE.Vector3(0, PORT_Y, B.back + 2), face: new THREE.Vector3(0, 0, 1) },
    C: { pos: new THREE.Vector3(B.bodyHalf - 2, PORT_Y, B.back + 58), face: new THREE.Vector3(-1, 0, 0) },
  };
  const ports = {};
  for (const [id, { pos, face }] of Object.entries(PORTS)) {
    const g = new THREE.Group();
    g.position.copy(pos);
    g.lookAt(pos.clone().add(face)); // +z of the group points into the box

    const plate = mesh(new THREE.CylinderGeometry(17, 17, 4, 40), mat(0x8a9099, { roughness: 0.45, metalness: 0.3 }));
    plate.rotation.x = Math.PI / 2;
    plate.position.z = 2;
    const ringMat = mat(0xb9bec5, { metalness: 0.5, roughness: 0.3 });
    const ring = mesh(new THREE.TorusGeometry(9.5, 2.6, 12, 40), ringMat);
    ring.position.z = 4.5;
    const hole = mesh(new THREE.CircleGeometry(8, 32), new THREE.MeshBasicMaterial({ color: 0x111214 }));
    hole.position.z = 4.2;
    hole.userData.noHighlight = true;

    const ledMat = mat(COLORS.ledOff, { emissive: 0x000000, roughness: 0.3 });
    const led = mesh(new THREE.SphereGeometry(3.4, 16, 12), ledMat);
    led.position.set(0, 22, 4);
    led.userData.noHighlight = true;
    const ledGlow = glow(COLORS.led, 46);
    ledGlow.position.copy(led.position);

    const beamGlowPort = glow(COLORS.beamBroken, 70);
    beamGlowPort.position.set(0, 0, 8);

    // Water: a drop that falls from the spout while the valve is open.
    const dropMat = new THREE.MeshStandardMaterial({ color: COLORS.water, emissive: 0x0a3a66, roughness: 0.1, transparent: true, opacity: 0 });
    const drop = mesh(new THREE.SphereGeometry(2.6, 16, 12), dropMat, { cast: false });
    drop.position.set(0, -4, 9);
    drop.userData.noHighlight = true;
    const puddle = mesh(new THREE.CircleGeometry(7, 24), new THREE.MeshStandardMaterial({ color: COLORS.water, transparent: true, opacity: 0 }), { cast: false });
    puddle.userData.noHighlight = true;

    g.add(plate, ring, hole, led, ledGlow, beamGlowPort, drop);
    scene.add(g);
    // Puddle lies flat on the floor in front of the port.
    puddle.rotation.x = -Math.PI / 2;
    puddle.position.copy(pos).add(face.clone().multiplyScalar(12));
    puddle.position.y = 0.8;
    scene.add(puddle);

    // Reservoir tube outside the box above the port, as in the photo.
    const res = new THREE.Group();
    const tube = mesh(new THREE.CylinderGeometry(9, 9, 70, 24), new THREE.MeshStandardMaterial({ color: 0xffffff, transparent: true, opacity: 0.35, roughness: 0.1 }), { cast: false });
    const water = mesh(new THREE.CylinderGeometry(7.6, 7.6, 40, 24), new THREE.MeshStandardMaterial({ color: COLORS.water, transparent: true, opacity: 0.55, emissive: 0x000000 }), { cast: false });
    water.position.y = -12;
    res.add(tube, water);
    const out = pos.clone().sub(face.clone().multiplyScalar(26));
    res.position.set(out.x, BOX_H + 30, out.z);
    if (id === "B") res.position.set(0, BOX_H + 30, B.back - 26);
    scene.add(res);

    const tag = label(`<b>${id}</b><i class="dot led"></i><i class="dot valve"></i><i class="dot beam"></i>`, `port${id}`, "port");
    tag.obj.position.copy(pos).add(face.clone().multiplyScalar(30));
    tag.obj.position.y = PORT_Y + 46;
    scene.add(tag.obj);

    makeSelectable(g, `port${id}`);
    makeSelectable(res, `port${id}`);
    ports[id] = { group: g, ledMat, ledGlow, beamGlow: beamGlowPort, ringMat, drop, dropMat, puddle, water, tag: tag.el, dropT: Math.random() };
  }

  // ---------------------------------------------------------------- overhead camera (decor + CamA/CamB)

  const camRig = new THREE.Group();
  const camBody = mesh(new THREE.BoxGeometry(34, 30, 44), mat(0x9ea3aa, { metalness: 0.4, roughness: 0.4 }));
  const lens = mesh(new THREE.CylinderGeometry(13, 13, 22, 32), mat(0x1d1f23, { roughness: 0.3 }));
  lens.position.y = -26;
  camRig.add(camBody, lens);
  camRig.position.set(0, 330, -300);
  scene.add(camRig);
  makeSelectable(camRig, "system");
  const camTag = label(`Camera <i class="dot camA"></i><i class="dot camB"></i>`, "system", "part");
  camTag.obj.position.set(0, 360, -300);
  scene.add(camTag.obj);

  // ---------------------------------------------------------------- picking

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let hovered = null;
  let selected = null;
  let downAt = null;

  function pick(ev) {
    const r = renderer.domElement.getBoundingClientRect();
    pointer.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    for (const hit of raycaster.intersectObjects(scene.children, true)) {
      if (hit.object.userData.sel && hit.object.visible) return hit.object.userData.sel;
    }
    return null;
  }

  function paintHighlights() {
    for (const [sel, meshes] of selectable) {
      const hex = sel === selected ? COLORS.select : sel === hovered ? COLORS.hover : null;
      for (const m of meshes) {
        m.material.emissive.setHex(hex ?? m.userData.baseEmissive);
        m.material.emissiveIntensity = sel === selected ? 0.28 : 0.35;
      }
    }
    for (const el of container.querySelectorAll(".tag[data-sel]")) {
      el.classList.toggle("selected", el.dataset.sel === selected);
    }
  }

  renderer.domElement.addEventListener("pointermove", (ev) => {
    if (ev.buttons) return;
    const sel = pick(ev);
    if (sel !== hovered) {
      hovered = sel;
      renderer.domElement.style.cursor = sel ? "pointer" : "";
      paintHighlights();
    }
  });
  renderer.domElement.addEventListener("pointerleave", () => {
    hovered = null;
    paintHighlights();
  });
  renderer.domElement.addEventListener("pointerdown", (ev) => (downAt = [ev.clientX, ev.clientY]));
  renderer.domElement.addEventListener("pointerup", (ev) => {
    if (!downAt || Math.hypot(ev.clientX - downAt[0], ev.clientY - downAt[1]) > 5) return;
    const sel = pick(ev);
    if (sel) onSelect(sel);
  });
  renderer.domElement.addEventListener("dblclick", (ev) => {
    const sel = pick(ev);
    if (sel) onAction(`primary:${sel}`);
  });

  // ---------------------------------------------------------------- views

  const VIEWS = {
    iso: { polar: 52, azimuth: 0 },
    top: { polar: 0.01, azimuth: 0 },
    side: { polar: 68, azimuth: 38 },
  };
  let tween = null;
  function setView(name, animate = true) {
    const v = VIEWS[name] ?? VIEWS.iso;
    const dist = 1200;
    const polar = THREE.MathUtils.degToRad(v.polar);
    const az = THREE.MathUtils.degToRad(v.azimuth);
    const to = new THREE.Vector3(
      TARGET.x + dist * Math.sin(polar) * Math.sin(az),
      TARGET.y + dist * Math.cos(polar),
      TARGET.z + dist * Math.sin(polar) * Math.cos(az)
    );
    if (!animate) {
      camera.position.copy(to);
      controls.target.copy(TARGET);
      camera.zoom = 1;
      camera.updateProjectionMatrix();
      return;
    }
    tween = {
      t: 0,
      fromPos: camera.position.clone(), toPos: to,
      fromTarget: controls.target.clone(),
      fromZoom: camera.zoom,
    };
  }

  function resize() {
    const w = container.clientWidth, h = container.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h);
    labels.setSize(w, h);
    const aspect = w / h;
    // Fit the rig in both directions.
    const viewH = Math.max(VIEW_H, (VIEW_H * 0.95) / aspect);
    camera.left = (-viewH * aspect) / 2;
    camera.right = (viewH * aspect) / 2;
    camera.top = viewH / 2;
    camera.bottom = -viewH / 2;
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(container);
  resize();
  setView("iso", false);

  // ---------------------------------------------------------------- state

  // Everything the scene shows, pushed in by app.js.
  let view = {
    live: false,
    door: { target: 0, moving: false, speed: 1, sensor: false, error: false },
    table: { angle: 0, moving: false, speed: 1, sensor: false, error: false, atDoor: 0 },
    ports: { A: {}, B: {}, C: {} },
    camA: false, camB: false,
  };
  let doorPos = 0;    // 0 closed .. 1 open
  let tableAngle = 0; // degrees, counter-clockwise seen from above

  function update(next) {
    view = next;
    for (const [id, p] of Object.entries(ports)) {
      const s = view.ports[id] ?? {};
      p.tag.classList.toggle("led-on", !!s.led);
      p.tag.classList.toggle("valve-on", !!s.valve);
      p.tag.classList.toggle("beam-on", !!s.broken);
    }
    camTag.el.classList.toggle("camA-on", !!view.camA);
    camTag.el.classList.toggle("camB-on", !!view.camB);
    doorTag.el.classList.toggle("error", !!view.door.error);
    doorTag.el.classList.toggle("busy", !!view.door.moving);
    tableTag.el.classList.toggle("error", !!view.table.error);
    tableTag.el.classList.toggle("busy", !!view.table.moving);
    chamberLabels.forEach((el, k) => el.classList.toggle("at-door", k === view.table.atDoor));
    container.classList.toggle("offline", !view.live);
    rotCcw.el.disabled = rotCw.el.disabled = !view.live;
  }

  function select(sel) {
    selected = sel;
    paintHighlights();
  }

  // ---------------------------------------------------------------- loop

  const clock = new THREE.Clock();
  function frame() {
    const dt = Math.min(clock.getDelta(), 0.1);
    const t = clock.elapsedTime;

    if (tween) {
      tween.t = Math.min(1, tween.t + dt / 0.6);
      const e = 1 - Math.pow(1 - tween.t, 3);
      camera.position.lerpVectors(tween.fromPos, tween.toPos, e);
      controls.target.lerpVectors(tween.fromTarget, TARGET, e);
      camera.zoom = THREE.MathUtils.lerp(tween.fromZoom, 1, e);
      camera.updateProjectionMatrix();
      if (tween.t >= 1) tween = null;
    }
    controls.update();

    // Door: slide toward its target at a rate that follows the speed setting.
    const dTarget = view.door.target;
    if (dTarget != null) {
      const rate = view.door.moving ? view.door.speed : 3;
      const diff = dTarget - doorPos;
      doorPos += Math.sign(diff) * Math.min(Math.abs(diff), rate * dt);
    }
    door.position.x = -doorPos * DOOR_TRAVEL;

    // Table: turn toward the estimated angle.
    {
      const diff = view.table.angle - tableAngle;
      // While turning, follow the rig's pace. Once the device says the turn is
      // done, close any gap smoothly instead of jumping.
      const rate = view.table.moving ? view.table.speed : Math.max(view.table.speed, Math.abs(diff) / 0.6);
      tableAngle += Math.sign(diff) * Math.min(Math.abs(diff), rate * dt);
      table.rotation.y = THREE.MathUtils.degToRad(tableAngle);
    }

    // Sensors.
    const ds = !!view.door.sensor;
    beamMat.color.setHex(ds ? COLORS.sensorHigh : COLORS.sensorIdle);
    beamMat.opacity = ds ? 0.95 : 0.3;
    beamGlow.material.opacity = ds ? 0.55 + 0.2 * Math.sin(t * 10) : 0;
    const ts = !!view.table.sensor;
    tsLed.material.color.setHex(ts ? COLORS.sensorHigh : COLORS.sensorIdle);
    tsLed.material.emissive.setHex(ts ? COLORS.sensorHigh : 0x000000);
    tsGlow.material.opacity = ts ? 0.7 : 0;

    // Ports.
    for (const [id, p] of Object.entries(ports)) {
      const s = view.ports[id] ?? {};
      p.ledMat.color.setHex(s.led ? COLORS.led : COLORS.ledOff);
      p.ledMat.emissive.setHex(s.led ? COLORS.led : 0x000000);
      p.ledGlow.material.opacity = s.led ? 0.85 : 0;
      p.beamGlow.material.opacity = s.broken ? 0.55 + 0.25 * Math.sin(t * 12) : 0;
      p.ringMat.color.setHex(s.broken ? COLORS.beamBroken : 0xb9bec5);
      p.water.material.emissive.setHex(s.valve ? 0x1565c0 : 0x000000);
      if (s.valve) {
        p.dropT = (p.dropT + dt * 2.2) % 1;
        p.drop.position.y = -4 - p.dropT * (PORT_Y - 6);
        p.dropMat.opacity = 1 - p.dropT * 0.3;
        p.puddle.material.opacity = Math.min(0.6, p.puddle.material.opacity + dt * 0.8);
      } else {
        p.dropMat.opacity = 0;
        p.puddle.material.opacity = Math.max(0, p.puddle.material.opacity - dt * 0.25);
      }
    }

    renderer.render(scene, camera);
    labels.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  return {
    update,
    select,
    setView,
    // For "go to" helpers: what the scene currently shows.
    get tableAngle() { return tableAngle; },
  };
}
