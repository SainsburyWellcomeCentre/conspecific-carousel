// Conspecific Carousel GUI.
//
// JavaScript owns the serial port (Web Serial) and the page. Every Harp
// frame is built and decoded by the generated interface (device.py) through
// bridge.py, running in Pyodide. The rig is drawn in 2.5D by scene.js; in
// demo mode sim.js stands in for the device.

import { createScene } from "./scene.js";
import { SimDevice, SIM_DEFAULTS, DOOR_RATE, TABLE_RATE } from "./sim.js";

const HARP_PACKAGES = ["harp-protocol==0.5.0", "harp-device==0.5.0"];
const REPLY_TIMEOUT_MS = 1000;
const LOG_MAX_ROWS = 2000;
const BUZZER_UNIT_HZ = 20;
const STEPS_PER_CHAMBER = 2; // four chambers, 1/8 revolution steps
const DOOR_CMD = { OPEN: 0, CLOSE: 1, STOP: 2 };

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

let py = null;      // Pyodide instance
let bridge = null;  // bridge.py module proxy
let port = null;
let reader = null;
let writer = null;
let sim = null;     // SimDevice in demo mode
const pending = new Map(); // "Type:address" -> [{resolve, timer}]
const logRows = [];        // kept for CSV export

// ---------------------------------------------------------------- state

const state = {
  mode: "off",           // "off" | "device" | "demo"
  regs: {},              // register name -> last value the device reported
  flags: {},             // status register name -> ["MOVING", ...]
  selection: "door",
  door: { lastCmd: null, target: 0 }, // target: 0 closed, 1 open, null = held where it is
  table: { angle: 0, pending: false, moveStart: 0, moveDeg: 0 }, // angle: estimated, degrees counter-clockwise seen from above
  // Degrees per second per unit of TableSpeed, learned from how long real
  // turns take, so the view turns at the rig's pace.
  tableRate: Number(localStorage.getItem("carousel.tableRate")) || TABLE_RATE,
  pokes: { A: 0, B: 0, C: 0 },
  flip: localStorage.getItem("carousel.flipTable") === "1",
};
const live = () => state.mode !== "off";

// ---------------------------------------------------------------- Python

async function fetchText(...urls) {
  for (const url of urls) {
    try {
      const res = await fetch(url, { cache: "no-cache" });
      if (res.ok) return await res.text();
    } catch { /* try the next one */ }
  }
  throw new Error(`could not load ${urls.join(" or ")}`);
}

async function startPython() {
  const status = $("#runtime");
  try {
    status.textContent = "Loading Python…";
    py = await loadPyodide();
    status.textContent = "Loading packages…";
    await py.loadPackage(["numpy", "typing-extensions", "micropip"]);
    // deps=False: only harp.protocol and harp.device.core are used, which
    // need numpy and typing-extensions. This skips pydantic.
    await py.runPythonAsync(`
import micropip
await micropip.install(${JSON.stringify(HARP_PACKAGES)}, deps=False)
`);
    status.textContent = "Loading interface…";
    // device.py sits next to the page on GitHub Pages; when serving the
    // repo locally it is still in the generated interface folder.
    const [deviceSrc, bridgeSrc] = await Promise.all([
      fetchText("./device.py", "../interface/python/device.py"),
      fetchText("./bridge.py"),
    ]);
    py.FS.writeFile("device.py", deviceSrc);
    py.FS.writeFile("bridge.py", bridgeSrc);
    bridge = py.pyimport("bridge");
    status.textContent = `Interface ready (WhoAmI ${bridge.WHO_AM_I})`;
    $("#connect").disabled = !("serial" in navigator);
    if (!("serial" in navigator)) {
      showBanner("This browser has no Web Serial. Use desktop Chrome, Edge or Opera. The demo still works.");
    }
  } catch (err) {
    console.error(err);
    status.textContent = "Python failed to load";
    showBanner(`Could not start the interface: ${err.message ?? err}`);
  }
}

function toJs(proxy) {
  const out = proxy.toJs({ dict_converter: Object.fromEntries, create_pyproxies: false });
  proxy.destroy();
  return out;
}

function encodeWrite(name, value) {
  const arg = value !== null && typeof value === "object" ? py.toPy(value) : value;
  try {
    return toJs(bridge.encode_write(name, arg));
  } finally {
    if (arg?.destroy) arg.destroy();
  }
}

function encodeRead(name) {
  return toJs(bridge.encode_read(name));
}

function encodeReadAddress(address) {
  return toJs(bridge.encode_read_address(address));
}

// ---------------------------------------------------------------- Serial

async function connect() {
  hideBanner();
  if (state.mode === "demo") stopDemo();
  try {
    port = await navigator.serial.requestPort();
  } catch {
    return; // user closed the picker
  }
  $("#connect").disabled = true;
  try {
    await port.open({ baudRate: 1_000_000, bufferSize: 8192 });
    writer = port.writable.getWriter();
    bridge.reset();
    readLoop();

    const who = await request("Read", "WhoAmI", encodeRead("WhoAmI"));
    if (who.value !== bridge.WHO_AM_I) {
      throw new Error(`device answered WhoAmI ${who.value}, expected ${bridge.WHO_AM_I}`);
    }
    const name = await request("Read", "DeviceName", encodeRead("DeviceName"));
    const fwHi = await request("Read", "FirmwareVersionHigh", encodeRead("FirmwareVersionHigh"));
    const fwLo = await request("Read", "FirmwareVersionLow", encodeRead("FirmwareVersionLow"));
    $("#device-info").textContent = `${name.value} · firmware ${fwHi.value}.${fwLo.value} · ${portLabel(port)}`;

    await request("Write", "OperationControl", encodeWrite("OperationControl", "ACTIVE"));
    resetSession();
    setMode("device");

    for (const address of toJs(bridge.app_addresses())) {
      try {
        await request("Read", address, encodeReadAddress(address));
      } catch (err) {
        console.warn(`read ${address} failed`, err);
      }
    }
  } catch (err) {
    console.error(err);
    const wrongPort = err instanceof ReplyTimeout || /WhoAmI/.test(err.message);
    showBanner(
      wrongPort
        ? `No Harp reply on that port (${err.message}). The board shows two serial ports; pick the other one.`
        : `Connection failed: ${err.message ?? err}`
    );
    await closePort();
  } finally {
    $("#connect").disabled = false;
  }
}

async function disconnect() {
  if (state.mode === "device") {
    try {
      await request("Write", "OperationControl", encodeWrite("OperationControl", "STANDBY"));
    } catch { /* closing anyway */ }
  }
  await closePort();
}

async function closePort() {
  if (state.mode === "device") setMode("off");
  for (const [, waiters] of pending) waiters.forEach((w) => clearTimeout(w.timer));
  pending.clear();
  try { await reader?.cancel(); } catch { /* already gone */ }
  try { writer?.releaseLock(); } catch { /* already gone */ }
  try { await port?.close(); } catch { /* already gone */ }
  reader = writer = port = null;
}

async function readLoop() {
  if (!port?.readable) return;
  const r = (reader = port.readable.getReader());
  try {
    for (;;) {
      const { value, done } = await r.read();
      if (done) break; // cancelled by closePort()
      if (value?.length) handleBytes(value);
    }
  } catch (err) {
    if (state.mode === "device") showBanner(`Serial link lost: ${err.message ?? err}`);
  } finally {
    try { r.releaseLock(); } catch { /* ignore */ }
  }
  if (state.mode === "device") await closePort();
}

function handleBytes(chunk) {
  // The Uint8Array reaches Python as a JsProxy; bridge.feed copies it.
  for (const msg of toJs(bridge.feed(chunk))) handleMessage(msg);
}

function handleMessage(msg) {
  log("in", msg);
  resolvePending(msg);
  applyMessage(msg);
}

async function send(frame) {
  if (!writer) throw new Error("not connected");
  await writer.write(frame);
}

class ReplyTimeout extends Error {}

// Send a frame and wait for the reply of the same type and address.
// key: register name or address.
function request(type, key, frame, shown = "") {
  const address = typeof key === "number" ? key : null;
  return new Promise((resolve, reject) => {
    const id = address ?? key;
    const waiter = {
      resolve: (msg) => {
        clearTimeout(waiter.timer);
        msg.error ? reject(new Error(`device rejected ${type} ${msg.name}`)) : resolve(msg);
      },
    };
    waiter.timer = setTimeout(() => {
      removeWaiter(`${type}:${id}`, waiter);
      reject(new ReplyTimeout(`no reply to ${type} ${key}`));
    }, REPLY_TIMEOUT_MS);
    const k = `${type}:${id}`;
    if (!pending.has(k)) pending.set(k, []);
    pending.get(k).push(waiter);
    log("out", { type, name: typeof key === "number" ? `Register${key}` : key, value: shown, raw: hex(frame) });
    send(frame).catch((err) => {
      clearTimeout(waiter.timer);
      removeWaiter(k, waiter);
      reject(err);
    });
  });
}

function removeWaiter(key, waiter) {
  const list = pending.get(key);
  if (!list) return;
  const i = list.indexOf(waiter);
  if (i >= 0) list.splice(i, 1);
  if (!list.length) pending.delete(key);
}

function resolvePending(msg) {
  for (const key of [`${msg.type}:${msg.name}`, `${msg.type}:${msg.address}`]) {
    const list = pending.get(key);
    if (list?.length) {
      const waiter = list.shift();
      if (!list.length) pending.delete(key);
      waiter.resolve(msg);
      return;
    }
  }
}

// Write a register to the device (or the demo). On failure, read it back so
// the controls show the device's real value again. Returns true on success.
async function writeRegister(name, value) {
  if (!live()) return false;
  const shown = typeof value === "object" ? JSON.stringify(value) : value;
  try {
    if (state.mode === "demo") {
      log("out", { type: "Write", name, value: shown });
      await sim.write(name, value);
    } else {
      await request("Write", name, encodeWrite(name, value), shown);
    }
    return true;
  } catch (err) {
    showBanner(err.message);
    try {
      if (state.mode === "demo") await sim.read(name);
      else await request("Read", name, encodeRead(name));
    } catch { /* ignore */ }
    return false;
  }
}

// ---------------------------------------------------------------- demo

function startDemo() {
  hideBanner();
  resetSession();
  sim = new SimDevice((msg) => handleMessage(msg));
  setMode("demo");
  $("#device-info").textContent = "Demo · simulated device";
  for (const name of Object.keys(SIM_DEFAULTS)) sim.read(name);
}

function stopDemo() {
  sim?.stop();
  sim = null;
  setMode("off");
}

// ---------------------------------------------------------------- device state

function resetSession() {
  state.regs = {};
  state.flags = {};
  state.door = { lastCmd: null, target: 0 };
  state.table.angle = 0;
  state.table.pending = false;
  state.pokes = { A: 0, B: 0, C: 0 };
}

function applyMessage(msg) {
  if (msg.error || (msg.value === undefined && !msg.flags)) return;
  const name = msg.name;
  const prev = state.regs[name];
  state.regs[name] = msg.value;
  if (msg.flags) state.flags[name] = msg.flags;

  // Count pokes on the falling edge of an IR beam (LOW = broken).
  const ir = /^Port([ABC])IR$/.exec(name);
  if (ir && msg.type === "Event" && msg.value === 0 && prev !== 0) state.pokes[ir[1]]++;

  if (name === "TableStatus") learnTableRate(msg.flags);
  if (name === "DoorStatus" || name === "DoorSensor" || name === "DoorAutoPause") updateDoorTarget();
  render();
}

// Where the door is heading, from its status and the last command sent.
// DoorStatus reads 0 when closed, when stopped part-way and when held by
// auto pause, so the last command tells those apart.
function updateDoorTarget() {
  const flags = state.flags.DoorStatus ?? [];
  const d = state.door;
  if (flags.includes("OPEN")) d.target = 1;
  else if (flags.includes("MOVING")) d.target = d.lastCmd === DOOR_CMD.OPEN ? 1 : 0; // homing closes
  else if (d.lastCmd === DOOR_CMD.STOP || doorHeld()) d.target = null;
  else d.target = 0;
}

function doorHeld() {
  const flags = state.flags.DoorStatus ?? [];
  return state.door.lastCmd === DOOR_CMD.CLOSE && !flags.length
    && state.regs.DoorAutoPause === 1 && state.regs.DoorSensor === 1;
}

function doorText() {
  const flags = state.flags.DoorStatus;
  if (!flags) return "—";
  if (flags.includes("ERROR")) return "Servo not answering";
  if (flags.includes("OPEN")) return "Open";
  if (flags.includes("MOVING")) {
    if (state.door.lastCmd === DOOR_CMD.OPEN) return "Opening…";
    if (state.door.lastCmd === DOOR_CMD.CLOSE) return "Closing…";
    return "Homing…";
  }
  if (doorHeld()) return "Held by auto pause";
  if (state.door.target === null) return "Stopped part-way";
  return "Closed";
}

// ---- table position, estimated from the turns sent

const mod = (n, m) => ((n % m) + m) % m;

// Visual sign of a turn: +1 counter-clockwise seen from above.
function turnSign(direction) {
  return (direction === "CLOCKWISE" ? -1 : 1) * (state.flip ? -1 : 1);
}

function directionFor(sign) {
  return (sign > 0) !== state.flip ? "COUNTER_CLOCKWISE" : "CLOCKWISE";
}

// Chamber k sits at k*90° counter-clockwise from the door; the table has
// turned by `angle`. Returns the chamber at the door, or null between two.
function chamberAtDoor() {
  const q = -state.table.angle / 90;
  return Math.abs(q - Math.round(q)) < 1e-6 ? mod(Math.round(q), 4) : null;
}

async function turnTable(steps, direction) {
  steps = Math.min(127, Math.max(1, Math.round(steps)));
  if (await writeRegister("TableCommand", { steps, direction })) {
    Object.assign(state.table, { pending: true, moveStart: performance.now(), moveDeg: steps * 45 });
    state.table.angle += turnSign(direction) * steps * 45;
    render();
  }
}

// When a turn ends, time it and update the rate the view turns at.
function learnTableRate(flags) {
  const t = state.table;
  if (!t.pending || flags.includes("MOVING")) return;
  t.pending = false;
  const seconds = (performance.now() - t.moveStart) / 1000;
  const speed = state.regs.TableSpeed;
  if (state.mode !== "device" || flags.includes("ERROR") || seconds < 0.3 || !speed) return;
  const measured = t.moveDeg / seconds / speed;
  state.tableRate = Math.min(10, Math.max(0.02, 0.5 * state.tableRate + 0.5 * measured));
  localStorage.setItem("carousel.tableRate", String(state.tableRate));
}

function tableDegPerSecond() {
  const rate = state.mode === "device" ? state.tableRate : TABLE_RATE;
  return Math.max(5, (state.regs.TableSpeed ?? 40) * rate);
}

function goToChamber(n) {
  // Shortest signed turn (degrees) that brings chamber n to the door.
  let delta = mod(-n * 90 - state.table.angle + 180, 360) - 180;
  if (Math.abs(delta) < 1e-6) return;
  turnTable(Math.abs(delta) / 45, directionFor(delta));
}

async function doorCommand(cmd) {
  const before = state.door.lastCmd;
  state.door.lastCmd = cmd; // set first: the status event can beat the reply
  if (!(await writeRegister("DoorCommand", cmd))) state.door.lastCmd = before;
  updateDoorTarget();
  render();
}

async function pulseValve(id, ms) {
  const reg = `Port${id}Valve`;
  const btn = $("#pulse");
  btn.disabled = true;
  try {
    if (await writeRegister(reg, 1)) {
      await new Promise((r) => setTimeout(r, ms));
      await writeRegister(reg, 0);
    }
  } finally {
    btn.disabled = !live();
  }
}

function primaryAction(sel) {
  if (!live()) return;
  if (sel === "door") {
    const opening = state.door.target === 1;
    doorCommand(opening ? DOOR_CMD.CLOSE : DOOR_CMD.OPEN);
  } else if (sel === "table") {
    turnTable(STEPS_PER_CHAMBER, "CLOCKWISE");
  } else if (sel.startsWith("port")) {
    pulseValve(sel.slice(4), pulseMs());
  }
}

const pulseMs = () => Math.min(5000, Math.max(5, Math.round(Number($("#pulse-ms").value) || 50)));

// ---------------------------------------------------------------- UI

let scene = null;

function select(sel) {
  state.selection = sel;
  scene?.select(sel);
  render();
}

function portRegister(el) {
  return `Port${state.selection.slice(4)}${el.dataset.portReg}`;
}

function render() {
  const { regs, flags } = state;
  const on = live();

  // Tabs and panels.
  const sel = state.selection;
  const panel = sel.startsWith("port") ? "port" : sel;
  $$(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.sel === sel));
  $$(".panel").forEach((p) => (p.hidden = p.dataset.panel !== panel));

  // Register-bound controls. Port panel controls follow the selected port.
  const regOf = (el) => (el.dataset.portReg ? portRegister(el) : el.dataset.reg);
  for (const el of $$("input[type=checkbox][data-reg], input[type=checkbox][data-port-reg]")) {
    el.checked = regs[regOf(el)] === 1;
  }
  for (const el of $$("input[type=range][data-reg]")) {
    const v = regs[el.dataset.reg];
    if (v !== undefined && !el.dataset.editing) {
      el.value = v;
      el.nextElementSibling.textContent = v;
    } else if (v === undefined && !el.dataset.editing) {
      el.nextElementSibling.textContent = "–";
    }
  }
  for (const el of $$(".light[data-reg], .light[data-port-reg]")) {
    const v = regs[regOf(el)];
    // IR beams read LOW when broken.
    el.classList.toggle("on", el.classList.contains("beam") ? v === 0 : v === 1);
  }
  for (const chips of $$("[data-status]")) {
    const f = flags[chips.dataset.status];
    chips.replaceChildren(
      ...(f ? (f.length ? f : ["IDLE"]) : []).map((name) => {
        const c = document.createElement("span");
        c.className = `chip ${name}`;
        c.textContent = name.toLowerCase();
        return c;
      })
    );
  }
  const hz = $("#buzzer-hz");
  if (regs.BuzzerFrequency !== undefined && document.activeElement !== hz) hz.value = regs.BuzzerFrequency * BUZZER_UNIT_HZ;

  // Door.
  $("#door-state").textContent = on ? doorText() : "—";

  // Table.
  const atDoor = chamberAtDoor();
  $$("[data-chamber]").forEach((b) => b.classList.toggle("on", on && Number(b.dataset.chamber) === atDoor));
  $("#flip-dir").checked = state.flip;

  // Port.
  if (panel === "port") {
    const id = sel.slice(4);
    $("#port-name").textContent = id;
    const broken = regs[`Port${id}IR`] === 0;
    $("#beam-text").textContent = regs[`Port${id}IR`] === undefined ? "Beam —" : broken ? "Beam broken (poke)" : "Beam clear";
    $("#poke-count").textContent = state.pokes[id];
  }

  // Enable / disable.
  for (const el of $$("#inspector input, #inspector button, #inspector select")) {
    if (el.closest(".tabs") || el.id === "flip-dir" || el.id === "poke-reset") continue;
    el.disabled = !on;
  }
  $("#save").disabled = state.mode !== "device";
  document.body.classList.toggle("demo", state.mode === "demo");
  document.body.classList.toggle("live", on);

  scene?.update(sceneView());
}

function sceneView() {
  const { regs, flags } = state;
  const doorFlags = flags.DoorStatus ?? [];
  const tableFlags = flags.TableStatus ?? [];
  const doorSpeed = state.door.lastCmd === DOOR_CMD.OPEN ? regs.DoorOpenSpeed : regs.DoorCloseSpeed;
  const port = (id) => ({
    led: regs[`Port${id}Led`] === 1,
    valve: regs[`Port${id}Valve`] === 1,
    broken: regs[`Port${id}IR`] === 0,
  });
  return {
    live: live(),
    door: {
      target: state.door.target,
      moving: doorFlags.includes("MOVING"),
      error: doorFlags.includes("ERROR"),
      speed: ((doorSpeed ?? 255) + 40) * DOOR_RATE,
      sensor: regs.DoorSensor === 1,
    },
    table: {
      angle: state.table.angle,
      // A turn counts as moving from the write until the device reports it done.
      moving: tableFlags.includes("MOVING") || state.table.pending,
      error: tableFlags.includes("ERROR"),
      speed: tableDegPerSecond(),
      sensor: regs.TableSensor === 1,
      atDoor: chamberAtDoor(),
    },
    ports: { A: port("A"), B: port("B"), C: port("C") },
    camA: regs.CamA === 1,
    camB: regs.CamB === 1,
  };
}

function setMode(mode) {
  state.mode = mode;
  const on = mode !== "off";
  $("#link").classList.toggle("on", on);
  $("#link").classList.toggle("demo", mode === "demo");
  $("#connect").textContent = mode === "device" ? "Disconnect" : "Connect";
  $("#demo").textContent = mode === "demo" ? "Stop demo" : "Demo";
  $("#demo").disabled = mode === "device";
  if (!on) {
    $("#device-info").textContent = "Not connected";
    resetSession();
  }
  render();
}

function wireControls() {
  $("#connect").addEventListener("click", () => (state.mode === "device" ? disconnect() : connect()));
  $("#demo").addEventListener("click", () => (state.mode === "demo" ? stopDemo() : startDemo()));
  $("#banner button").addEventListener("click", hideBanner);

  $$(".tabs button").forEach((b) => b.addEventListener("click", () => select(b.dataset.sel)));
  $$("[data-view]").forEach((b) =>
    b.addEventListener("click", () => {
      $$("[data-view]").forEach((x) => x.classList.toggle("on", x === b));
      scene?.setView(b.dataset.view);
    })
  );

  for (const el of $$("input[type=checkbox][data-reg], input[type=checkbox][data-port-reg]")) {
    el.addEventListener("change", () => {
      const want = el.checked ? 1 : 0;
      const reg = el.dataset.portReg ? portRegister(el) : el.dataset.reg;
      render(); // show the device's answer, not the click
      writeRegister(reg, want);
    });
  }
  for (const el of $$("input[type=range][data-reg]")) {
    el.addEventListener("input", () => {
      el.dataset.editing = "1";
      el.nextElementSibling.textContent = el.value;
    });
    el.addEventListener("change", async () => {
      await writeRegister(el.dataset.reg, Number(el.value));
      delete el.dataset.editing;
      render();
    });
  }
  for (const btn of $$("[data-door]")) {
    btn.addEventListener("click", () => doorCommand(Number(btn.dataset.door)));
  }
  for (const btn of $$("[data-table]")) {
    btn.addEventListener("click", () => {
      const input = $("#table-steps");
      const steps = Math.min(127, Math.max(1, Math.round(Number(input.value) || 1)));
      input.value = steps;
      turnTable(steps, btn.dataset.table);
    });
  }
  for (const btn of $$("[data-table-chamber]")) {
    btn.addEventListener("click", () => turnTable(STEPS_PER_CHAMBER, btn.dataset.tableChamber));
  }
  for (const btn of $$("[data-chamber]")) {
    btn.addEventListener("click", () => goToChamber(Number(btn.dataset.chamber)));
  }
  $("#realign-set").addEventListener("click", () => {
    const n = Number($("#realign").value);
    state.table.angle += mod(-n * 90 - state.table.angle + 180, 360) - 180;
    render();
  });
  $("#flip-dir").addEventListener("change", (e) => {
    state.flip = e.target.checked;
    localStorage.setItem("carousel.flipTable", state.flip ? "1" : "0");
    render();
  });

  $("#pulse").addEventListener("click", () => pulseValve(state.selection.slice(4), pulseMs()));
  $("#poke-reset").addEventListener("click", () => {
    state.pokes[state.selection.slice(4)] = 0;
    render();
  });
  $("#sim-poke").addEventListener("click", () => {
    const id = state.selection.slice(4);
    sim?.poke(id, true);
    setTimeout(() => sim?.poke(id, false), 250);
  });
  $("#sim-door-sensor").addEventListener("click", () => {
    sim?.doorSensor(state.regs.DoorSensor !== 1);
  });

  $("#buzzer-set").addEventListener("click", () => {
    const hz = Number($("#buzzer-hz").value) || BUZZER_UNIT_HZ;
    const units = Math.min(255, Math.max(1, Math.round(hz / BUZZER_UNIT_HZ)));
    writeRegister("BuzzerFrequency", units);
  });
  $("#save").addEventListener("click", async () => {
    if (!confirm("Save auto pause to the device? The device reboots and the connection closes.")) return;
    try {
      await send(encodeWrite("ResetDevice", 4)); // ResetFlags.SAVE
      log("out", { type: "Write", name: "ResetDevice", value: "SAVE" });
    } catch (err) {
      showBanner(err.message);
    }
  });

  $("#log-toggle").addEventListener("click", () => {
    const card = $("#log-card");
    card.classList.toggle("collapsed");
    $("#log-toggle").setAttribute("aria-expanded", String(!card.classList.contains("collapsed")));
  });
  $("#log-clear").addEventListener("click", () => {
    logRows.length = 0;
    $("#log tbody").replaceChildren();
    $("#log-count").textContent = "";
  });
  $("#log-raw").addEventListener("change", (e) => $("#log").classList.toggle("show-raw", e.target.checked));
  $("#log-export").addEventListener("click", exportCsv);

  // Keyboard: O/C/S door, ←/→ table, 0-3 go to chamber.
  document.addEventListener("keydown", (e) => {
    if (!live() || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.closest("input, select, textarea")) return;
    const k = e.key.toLowerCase();
    if (k === "o") doorCommand(DOOR_CMD.OPEN);
    else if (k === "c") doorCommand(DOOR_CMD.CLOSE);
    else if (k === "s") doorCommand(DOOR_CMD.STOP);
    else if (e.key === "ArrowLeft") turnTable(STEPS_PER_CHAMBER, directionFor(1));
    else if (e.key === "ArrowRight") turnTable(STEPS_PER_CHAMBER, directionFor(-1));
    else if (/^[0-3]$/.test(k)) goToChamber(Number(k));
    else return;
    e.preventDefault();
  });

  navigator.serial?.addEventListener("disconnect", (e) => {
    if (e.target === port) {
      showBanner("Device disconnected.");
      closePort();
    }
  });
}

// ---------------------------------------------------------------- Log

function describe(msg) {
  if (msg.decode_error) return `⚠ ${msg.decode_error}`;
  if (msg.fields) {
    return Object.entries(msg.fields)
      .map(([k, v]) => `${k}=${v.label ?? v.value}`)
      .join(" ");
  }
  if (msg.flags) return msg.flags.length ? msg.flags.join("|") : "0";
  if (msg.label) return `${msg.label} (${msg.value})`;
  return msg.value ?? "";
}

function log(dir, msg) {
  const row = {
    time: msg.timestamp != null ? msg.timestamp.toFixed(6) : "",
    dir,
    type: msg.type + (msg.error ? " error" : ""),
    name: msg.name,
    value: dir === "in" ? String(describe(msg)) : msg.value ?? "",
    raw: msg.raw ?? "",
  };
  logRows.push(row);
  if (logRows.length > LOG_MAX_ROWS) logRows.shift();
  $("#log-count").textContent = `(${logRows.length})`;
  if ($("#log-pause").checked) return;

  const tr = document.createElement("tr");
  tr.className = `${msg.type} ${msg.error ? "error" : ""}`;
  for (const [key, text] of Object.entries(row)) {
    const td = document.createElement("td");
    td.textContent = key === "dir" ? (dir === "in" ? "←" : "→") : text;
    if (key === "raw") td.className = "raw";
    tr.appendChild(td);
  }
  const body = $("#log tbody");
  body.prepend(tr);
  while (body.rows.length > LOG_MAX_ROWS) body.deleteRow(-1);
}

function exportCsv() {
  const cols = ["time", "dir", "type", "name", "value", "raw"];
  const quote = (s) => `"${String(s).replaceAll('"', '""')}"`;
  const lines = [cols.join(","), ...logRows.map((r) => cols.map((c) => quote(r[c])).join(","))];
  const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  const a = Object.assign(document.createElement("a"), {
    href: url,
    download: `carousel-log-${new Date().toISOString().replace(/[:.]/g, "-")}.csv`,
  });
  a.click();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------- helpers

function hex(bytes) {
  return [...bytes].map((b) => b.toString(16).padStart(2, "0")).join(" ");
}

function portLabel(p) {
  const { usbVendorId: v, usbProductId: d } = p.getInfo();
  return v ? `USB ${v.toString(16).padStart(4, "0")}:${d.toString(16).padStart(4, "0")}` : "serial";
}

function showBanner(text) {
  $("#banner span").textContent = text;
  $("#banner").hidden = false;
}

function hideBanner() {
  $("#banner").hidden = true;
}

// ---------------------------------------------------------------- start

wireControls();
try {
  scene = createScene($("#scene"), { onSelect: select, onAction: (a) => {
    if (a === "table-ccw") turnTable(STEPS_PER_CHAMBER, directionFor(1));
    else if (a === "table-cw") turnTable(STEPS_PER_CHAMBER, directionFor(-1));
    else if (a.startsWith("primary:")) primaryAction(a.slice(8));
  } });
  scene.select(state.selection);
} catch (err) {
  console.error(err);
  showBanner(`The 3D view could not start (${err.message ?? err}). The controls on the right still work.`);
}
setMode("off");
if (typeof loadPyodide === "function") startPython();
else $("#runtime").textContent = "Python unavailable";
if (new URLSearchParams(location.search).has("demo")) startDemo();
