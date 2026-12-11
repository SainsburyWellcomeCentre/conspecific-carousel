"""Entry point: set up USB, create the Harp device, add the carousel, run.

    config.py    pins, register addresses, device identity
    hardware.py  pins, UARTs, door, table, ports and buzzer, created once
    motor.py     shared servo driver base: setup, moves, status
    door.py      door motor driver and status
    table.py     table motor driver and status
    poke.py      one nose-poke port: valve, LED, IR beam
    buzzer.py    PWM buzzer
    carousel.py  Harp registers and tasks
"""

import asyncio

import usb.device
from usb.device.cdc import CDCInterface

from microharp import CdcTransport, HarpDevice

import carousel
import config as cfg
import hardware as hw

# builtin_driver=True keeps the MicroPython REPL on its own USB serial port
# next to the Harp port. mpremote and tracebacks stay available. Set it to
# False for a release build with a single port.
cdc = CDCInterface(baudrate=1_000_000, timeout=0, txbuf=2048, rxbuf=512)
usb.device.get().init(cdc, builtin_driver=True)

# The only on-board LED belongs to the LED/Sync register, so the Harp
# status LED is off (led_pin=None).
device = HarpDevice(
    transport=CdcTransport(cdc),
    sync_uart=hw.sync_uart,
    led_pin=None,
    who_am_i=cfg.WHO_AM_I,
    fw_version=cfg.FW_VERSION,
    hw_version=cfg.HW_VERSION,
    harp_version=cfg.HARP_VERSION,
    device_name=cfg.DEVICE_NAME,
    nvm_path=cfg.NVM_PATH,
)

carousel.attach(device)

asyncio.run(device.run())
