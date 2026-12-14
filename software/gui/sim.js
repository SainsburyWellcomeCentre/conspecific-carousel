// Demo device: answers writes and sends events like the carousel firmware,
// so the page can be tried without hardware. Messages have the same shape
// as the ones bridge.py decodes.

const DEFAULTS = {
  LedSync: 0, DoorSensor: 0, TableSensor: 0, CamA: 0, CamB: 0,
  DoorAutoPause: 0, DoorStatus: 0, DoorOpenSpeed: 255, DoorCloseSpeed: 0,
  TableStatus: 0, TableSpeed: 40,
  PortALed: 0, PortAValve: 0, PortAIR: 1,
  PortBLed: 0, PortBValve: 0, PortBIR: 1,
  PortCLed: 0, PortCValve: 0, PortCIR: 1,
  BuzzerEnable: 0, BuzzerFrequency: 50,
};
// Door travel per second per unit of (speed + 40), and table degrees per
// second per unit of speed. Shared with the scene so the animation matches.
export const DOOR_RATE = 0.0034;
export const TABLE_RATE = 0.315; // default guess; app.js learns the real one
const STATUS = new Set(["DoorStatus", "TableStatus"]);
const FLAGS = [[1, "MOVING"], [2, "OPEN"], [4, "ERROR"]];

export class SimDevice {
  constructor(emit) {
    this.emit = emit; // (msg) => void
    this.regs = { ...DEFAULTS };
    this.t0 = performance.now();
    this.door = { pos: 0, dir: 0, timer: null }; // pos 0 closed .. 1 open
    this.tableTimer = null;
  }

  msg(type, name, value = this.regs[name]) {
    const m = { type, name, error: false, timestamp: (performance.now() - this.t0) / 1000, value };
    if (STATUS.has(name)) m.flags = FLAGS.filter(([bit]) => value & bit).map(([, f]) => f);
    return m;
  }

  set(name, value) {
    if (this.regs[name] === value) return;
    this.regs[name] = value;
    this.emit(this.msg("Event", name));
  }

  async read(name) {
    const m = this.msg("Read", name);
    setTimeout(() => this.emit(m), 2);
    return m;
  }

  async write(name, value) {
    await new Promise((r) => setTimeout(r, 4));
    if (name === "BuzzerFrequency" && !value) throw new Error("device rejected Write BuzzerFrequency");
    if (name === "DoorCommand") this.doorCommand(value);
    else if (name === "TableCommand") this.tableCommand(value);
    else this.regs[name] = value;
    const reply = this.msg("Write", name, typeof value === "object" ? undefined : value);
    if (typeof value === "object") reply.fields = Object.fromEntries(Object.entries(value).map(([k, v]) => [k, { value: v }]));
    this.emit(reply);
    if (name === "DoorAutoPause" || name === "DoorSensor") this.tickDoor();
    return reply;
  }

  // ---- door: 0 open, 1 close, 2 stop
  doorCommand(cmd) {
    const d = this.door;
    if (cmd === 2) d.dir = 0;
    else d.dir = cmd === 0 ? 1 : -1;
    this.tickDoor();
  }

  tickDoor() {
    const d = this.door;
    clearInterval(d.timer);
    d.timer = null;
    if (!d.dir) {
      this.set("DoorStatus", d.pos >= 1 ? 2 : 0);
      return;
    }
    this.set("DoorStatus", 1);
    d.timer = setInterval(() => {
      const held = d.dir < 0 && this.regs.DoorAutoPause && this.regs.DoorSensor;
      if (held) {
        this.set("DoorStatus", 0);
        return;
      }
      this.set("DoorStatus", 1);
      const speed = (d.dir > 0 ? this.regs.DoorOpenSpeed : this.regs.DoorCloseSpeed) + 40;
      d.pos = Math.min(1, Math.max(0, d.pos + d.dir * speed * DOOR_RATE * 0.02));
      if ((d.dir > 0 && d.pos >= 1) || (d.dir < 0 && d.pos <= 0)) {
        d.dir = 0;
        clearInterval(d.timer);
        d.timer = null;
        this.set("DoorStatus", d.pos >= 1 ? 2 : 0);
      }
    }, 20);
  }

  // ---- table: relative turn in 1/8 revolutions
  tableCommand({ steps }) {
    clearTimeout(this.tableTimer);
    const degPerS = Math.max(5, this.regs.TableSpeed * TABLE_RATE);
    this.set("TableStatus", 1);
    // Pulse the table sensor once per chamber passed, like an index mark.
    for (let i = 1; i <= Math.floor(steps / 2); i++) {
      const at = ((i * 90) / degPerS) * 1000;
      setTimeout(() => this.set("TableSensor", 1), at - 80);
      setTimeout(() => this.set("TableSensor", 0), at + 80);
    }
    this.tableTimer = setTimeout(() => this.set("TableStatus", 0), ((steps * 45) / degPerS) * 1000);
  }

  // ---- inputs the demo lets you trigger by hand
  poke(port, down) {
    this.set(`Port${port}IR`, down ? 0 : 1); // LOW = beam broken
  }
  doorSensor(high) {
    this.set("DoorSensor", high ? 1 : 0);
    this.tickDoor();
  }

  stop() {
    clearInterval(this.door.timer);
    clearTimeout(this.tableTimer);
  }
}

export const SIM_DEFAULTS = DEFAULTS;
