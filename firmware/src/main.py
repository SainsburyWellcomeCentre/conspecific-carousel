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

from microharp import HarpDevice
from microharp.usb_cdc import UsbCdcTransport

import carousel
import config as cfg
import hardware as hw

REPL = False  # Set True to keep the USB REPL alongside Harp.

# The only on-board LED belongs to the LED/Sync register, so the Harp
# status LED is off (led_pin=None).
device = HarpDevice(
    transport=UsbCdcTransport(repl=REPL),
    sync_uart=hw.sync_uart,
    led_pin=hw.indicator_led,
    who_am_i=cfg.WHO_AM_I,
    fw_version=cfg.FW_VERSION,
    hw_version=cfg.HW_VERSION,
    harp_version=cfg.HARP_VERSION,
    device_name=cfg.DEVICE_NAME,
    nvm_path=cfg.NVM_PATH,
)

carousel.attach(device)

asyncio.run(device.run())
