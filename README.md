# Conspecific Carousel

![GitHub release](https://img.shields.io/github/v/release/SainsburyWellcomeCentre/conspecific-carousel.svg)

<p align="center">
  <a href="https://sainsburywellcomecentre.github.io/conspecific-carousel/"><img src="https://img.shields.io/badge/%E2%96%B6%20Try%20the%20Live%20Tool-2f6fde?style=for-the-badge" alt="Try the Live Tool" height="44"/></a>
</p>

<p align="center">
  <b>🖥️ Control the carousel from your browser:</b> <a href="https://sainsburywellcomecentre.github.io/conspecific-carousel/">sainsburywellcomecentre.github.io/conspecific-carousel</a><br/>
  <sub>Desktop Chrome, Edge or Opera · plug in the carousel over USB and click <b>Connect</b> · nothing to install</sub>
</p>

An automated behavioral apparatus for rat/mice social interaction experiments with rotating arena and multiple nose-poke ports.

The Conspecific Carousel is a behavioral testing apparatus designed for rodent social interaction studies. It features a computer-controlled turntable with four chambers, an automated sliding door, and three nose-poke ports with beambreak detection, LED cues, and water/reward delivery. The system enables precise control of animal access and position while synchronizing with external recording equipment. It is a [Harp](https://harp-tech.org) device, so it can be driven from the web GUI, Python or Bonsai.

## 🔧 Features

- **Four-Chamber Turntable** - Dynamixel servo-driven platform, turned in 1/8-revolution (45°) steps
- **Automated Door Control** - Dynamixel servo with position feedback, optional auto pause while the door sensor is triggered
- **Nose Poke Ports** - Individual LED illumination, valve control, and beambreak detection (Ports A, B, C)
- **Camera Synchronization** - Two camera inputs (Cam A, Cam B) and a sync output for frame-accurate event timing
- **Buzzer** - Tone output, 20 Hz steps
- **Modular Beambreak Arrays** - Available in L (large) and S (small) configurations
- **Harp Protocol** - Hardware timestamps on every event; web GUI, Python and Bonsai interfaces generated from [`device.yml`](device.yml)

## 🚀 Getting Started

### Hardware Assembly

1. **Assemble PCBs** - Order and assemble all five PCBs (main controller + 4 beambreak arrays) using provided fabrication files
2. **Install Motors** - Mount Dynamixel servos for door and table rotation mechanisms
3. **Connect Sensors** - Wire beambreak arrays to nose poke ports and position sensors to door/table
4. **Power Up** - Connect 12V power supply for motors and USB for control/communication

### Firmware installation

1. **Flash MicroPython** — download the latest RP2350 MicroPython UF2 from [micropython.org](https://micropython.org/download/SEEED_XIAO_RP2350/) and copy it to the board while holding BOOTSEL.
2. **Install mpremote** — `pip install mpremote`
3. **Install dependencies** — the firmware needs the Harp protocol library (it pulls in `usb-device-cdc`) and the Dynamixel driver:

   ```bash
   mpremote mip install github:SainsburyWellcomeCentre/micropython-microharp
   mpremote mip install github:SainsburyWellcomeCentre/micropython-dynamixel
   ```

4. **Copy firmware files** — copy the contents of `firmware/src` to the board:

   ```bash
   mpremote fs cp -r firmware/src/. :
   ```

5. **Reset the board** — the device enumerates as two USB CDC ports: the MicroPython REPL and the Harp device. Registers are listed in [`device.yml`](device.yml) (pins and addresses in `firmware/src/config.py`).

### Control Software

| Option      | Where                                                    | Use it for                                                      |
| ----------- | -------------------------------------------------------- | --------------------------------------------------------------- |
| **Web GUI** | [`software/gui`](software/gui)                           | Manual control and testing from the browser; nothing to install |
| **Python**  | [`software/interface/python`](software/interface/python) | Scripted experiments and analysis (`harp-device`)               |
| **Bonsai**  | [`software/interface/csharp`](software/interface/csharp) | Bonsai workflows (`Bonsai.Harp`)                                |

The Python and C# interfaces are generated from [`device.yml`](device.yml) with the Harp toolkit. Regenerate them when the register map changes.

## 📡 Communication Protocol

The carousel is a [Harp](https://harp-tech.org) device (**WhoAmI 3004**) over USB serial. Harp's common registers (0–31) work as on any Harp device. The application registers below are all `U8` and are defined in [`device.yml`](device.yml), which is the source of truth.

Events are sent while the device is in Active mode. Inputs report every edge; status registers report every change.

### System and Inputs

| Register      | Address     | Access | Description                                          |
| ------------- | ----------- | ------ | ---------------------------------------------------- |
| `LedSync`     | 32 (`0x20`) | R/W    | `1`: indicator LED on and active-low sync output LOW |
| `DoorSensor`  | 33 (`0x21`) | Event  | Door sensor level (`0` LOW, `1` HIGH)                |
| `TableSensor` | 34 (`0x22`) | Event  | Table sensor level                                   |
| `CamA`        | 35 (`0x23`) | Event  | Camera A input level                                 |
| `CamB`        | 36 (`0x24`) | Event  | Camera B input level                                 |

### Door

| Register         | Address     | Access | Description                                                                                                                       |
| ---------------- | ----------- | ------ | --------------------------------------------------------------------------------------------------------------------------------- |
| `DoorAutoPause`  | 39 (`0x27`) | R/W    | `1`: hold a closing door while the door sensor is HIGH. Non-volatile once saved (see below)                                       |
| `DoorStatus`     | 40 (`0x28`) | Event  | Bit flags: `0x01` moving (or homing), `0x02` open, `0x04` servo error. `0x00` when closed, stopped part-way or held by auto pause |
| `DoorCommand`    | 41 (`0x29`) | W      | `0`: open, `1`: close, `2`: stop. Open and close are rejected while homing                                                        |
| `DoorOpenSpeed`  | 42 (`0x2A`) | R/W    | 0–255, default 255. An offset of 40 is added before it is sent to the servo                                                       |
| `DoorCloseSpeed` | 43 (`0x2B`) | R/W    | 0–255, default 0. Same offset                                                                                                     |

To keep `DoorAutoPause` across resets, write `SAVE` (`0x04`) to the common `ResetDevice` register. The device stores it and reboots.

### Table

| Register       | Address     | Access | Description                                                                                                      |
| -------------- | ----------- | ------ | ---------------------------------------------------------------------------------------------------------------- |
| `TableStatus`  | 48 (`0x30`) | Event  | Bit flags: `0x01` moving, `0x04` servo error                                                                     |
| `TableCommand` | 49 (`0x31`) | W      | Relative turn. Bits 0–6: number of 1/8-revolution steps; bit 7: direction (`0` counter-clockwise, `1` clockwise) |
| `TableSpeed`   | 50 (`0x32`) | R/W    | 0–255, default 40. Sent to the servo as its profile velocity                                                     |

One chamber is 2 steps (90°).

### Nose-Poke Ports

| Register     | Port A      | Port B      | Port C      | Access | Description                             |
| ------------ | ----------- | ----------- | ----------- | ------ | --------------------------------------- |
| `PortxLed`   | 56 (`0x38`) | 59 (`0x3B`) | 62 (`0x3E`) | R/W    | `1`: LED on                             |
| `PortxValve` | 57 (`0x39`) | 60 (`0x3C`) | 63 (`0x3F`) | R/W    | `1`: valve open                         |
| `PortxIR`    | 58 (`0x3A`) | 61 (`0x3D`) | 64 (`0x40`) | Event  | Beam level. **`0` (LOW) = beam broken** |

### Buzzer

| Register          | Address     | Access | Description                                                     |
| ----------------- | ----------- | ------ | --------------------------------------------------------------- |
| `BuzzerEnable`    | 72 (`0x48`) | R/W    | `1`: buzzer sounding                                            |
| `BuzzerFrequency` | 73 (`0x49`) | R/W    | Units of 20 Hz (e.g. 50 = 1000 Hz), default 50. `0` is rejected |

## 🖥️ Software Guide

<img src="docs/images/app.png" alt="Conspecific Carousel web GUI" width="800"/>

The web GUI shows the rig in 2.5D, laid out like the real rig seen from above: the poke box with ports A, B and C, the sliding door, and the turntable with chambers 0–3. It runs in the browser and talks to the device over Web Serial.

1. **Open the GUI** — in desktop Chrome, Edge or Opera, open the published page (GitHub Pages) or serve it locally:
   `uv run --project software/interface/python python -m http.server -d software 8000`, then open <http://localhost:8000/gui/>
2. **Connect** — click **Connect** and pick the Harp serial port. The GUI checks the device ID and reads every register
3. **Control hardware** — click a part of the rig to open its controls; double-click for its main action (open/close the door, turn one chamber, deliver a reward pulse). Keys: **O**/**C**/**S** door, **←**/**→** turn, **0**–**3** bring a chamber to the door
4. **Monitor events** — LEDs, valves, beam breaks, sensors and motor status show live on the model; pokes are counted per port
5. **Log data** — the message log lists every frame with its device timestamp; **Export CSV** saves it
6. **Try without hardware** — click **Demo** (or add `?demo` to the address) to run against a simulated device

See [`software/gui/README.md`](software/gui/README.md) for details.

## 💻 Software Requirements

- **Desktop Chrome, Edge or Opera** — for the web GUI (needs Web Serial)
- **Python 3.11+** with `harp-device` — for the Python interface (see `software/interface/python/pyproject.toml`)
- **Bonsai** with `Bonsai.Harp` — for the Bonsai interface
- **MicroPython** — firmware runtime on the microcontroller (RP2350)

To view or edit the source design files:

- **Altium Designer 20.0+** _(electronic design)_ — Academic licenses via [Altium Education](https://www.altium.com/education)
- **Inventor 2025+** _(mechanical design)_ — Academic licenses via [Autodesk Education](https://www.autodesk.com/education/free-software/inventor)

## 📜 License

**Sainsbury Wellcome Centre hardware is released under** [Creative Commons Attribution-ShareAlike 4.0 International](http://creativecommons.org/licenses/by-sa/4.0/).

You are free to:

- **Share** — copy and redistribute the material in any medium or format
- **Adapt** — remix, transform, and build upon the material for any purpose

Under the following terms:

- **Attribution** — Give appropriate credit, link to the license, and indicate changes.
- **ShareAlike** — Distribute your contributions under the same license.
- **No additional restrictions** — Don't apply legal or technological measures that prevent others from doing anything the license permits.

> For the full legal text, see [LICENSE](LICENSE).

## 📚 References _(if applicable)_

If your research uses this apparatus, please cite:

```bibtex
@misc{ConspecificCarousel2026,
  title     = "Conspecific Carousel: Automated Behavioral Apparatus for Rodent Social Interaction",
  author    = "Sainsbury Wellcome Centre",
  year      = "2026",
  publisher = "GitHub",
  url       = "https://github.com/SainsburyWellcomeCentre/conspecific-carousel"
}
```
