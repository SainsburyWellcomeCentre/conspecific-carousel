# Conspecific Carousel GUI

A web page for controlling the carousel and watching its events.
It talks to the device straight from the browser over USB, so nothing needs to be installed.

Every Harp message is built and decoded by the Python interface that the Harp toolkit generates from
[`device.yml`](../../device.yml). That interface runs inside the page with [Pyodide](https://pyodide.org).
When `device.yml` changes, regenerate the interface and the page picks up the change without any other edit.

## Using it

1. Open the page in desktop **Chrome, Edge or Opera**. Firefox, Safari and phones don't support
   Web Serial, which the page uses to reach the device.
2. Wait until the top right says *Interface ready*. The first visit downloads about 10–15 MB
   (Python and numpy); after that it comes from the browser cache.
3. Plug in the carousel and click **Connect**.
   The board shows up as **two** serial ports: the MicroPython console and the Harp port.
   Pick either one. If it's the console, the page says so and you can connect again and pick the other one.
4. On connect, the page checks the device ID (WhoAmI 3004), switches the device to Active mode so
   it sends events, and reads back every register to fill in the controls.

Controls always show the value the device reports, not what was clicked. If the device rejects a
write, a message appears and the control goes back to the device's value.

### The rig view

The page draws the rig in 2.5D, laid out like the real rig seen from above: the poke box with
ports **A** (left wall), **B** (back wall) and **C** (right wall), the sliding door, and the
turntable with chambers 0–3 (0 starts at the door, then 1, 2 and 3 counter-clockwise).

- **Click** a part (or its label, or a tab on the right) to open its controls in the side panel.
- **Double-click** a part for its main action: door opens or closes, table turns one chamber clockwise,
  a port delivers a reward pulse.
- Drag to orbit, scroll to zoom, right-drag to pan. **3D / Top / Side** reset the view.
- Keys: **O** / **C** / **S** open, close or stop the door; **←** / **→** turn one chamber; **0**–**3** bring that
  chamber to the door.

LEDs glow green, an open valve drips blue, a broken IR beam lights the port orange and counts a poke,
and the door sensor beam turns red while it is HIGH.

The table reports moves, not its position, so the page counts the turns it sends, starting with
chamber 0 at the door on connect. If the view drifts from the rig, use **Table → Position tracking**
to line it up. If the view turns the opposite way to the rig, tick **Mirror turn direction in the view**
(remembered by the browser).

### Demo mode

Click **Demo** (or open the page with `?demo`) to try everything against a simulated device:
no hardware or Python needed. The panels add **Simulate a poke** and **Trigger sensor** buttons.

**Save auto pause to device & reboot** stores the door auto-pause setting on the board and restarts it.
The connection closes when the board restarts.

The message log shows every frame sent and received. Use **Export CSV** to save it.

## Running it locally

Web Serial works on `localhost` without HTTPS. From the repo root:

```
uv run --project software/interface/python python -m http.server -d software 8000
```

Then open <http://localhost:8000/gui/>. The page loads `device.py` from `../interface/python/`
when it isn't next to the page.

## GitHub Pages

[`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) publishes the page whenever
something in `software/gui/` or the generated `device.py` changes on `main`.
The workflow copies the page and `device.py` into one folder and deploys it.

To turn it on, a repo admin opens **Settings → Pages** and sets **Source** to **GitHub Actions**.
A private repo needs a paid GitHub plan for Pages.

## Files

| File | Purpose |
| --- | --- |
| `index.html`, `style.css` | Page layout |
| `app.js` | Web Serial, request and reply matching, device state, controls, message log |
| `scene.js` | The 2.5D rig view ([three.js](https://threejs.org), loaded from a CDN) |
| `sim.js` | Simulated device for demo mode |
| `bridge.py` | Python glue: calls the generated register classes to encode and decode |
