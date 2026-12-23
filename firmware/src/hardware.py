"""Creates every hardware object once, at import.

main.py and test.py both import from here, so the pin setup lives in one
place. Pin numbers and bus speeds come from config.py.

The door and table drivers do no servo I/O here. carousel.py runs their
setup() once the Harp device is up.
"""

from machine import UART, Pin

import config as cfg
from buzzer import Buzzer
from door import MiceDoor, RatDoor
from poke import Poke
from table import Table

indicator_led = Pin(cfg.PIN_INDICATOR_LED, Pin.OUT, value=0)
sync_out = Pin(cfg.PIN_SYNC_OUT, Pin.OUT, value=1)  # starts high (idle)

sync_uart = UART(1, baudrate=cfg.SYNC_BAUD, rx=Pin(cfg.PIN_SYNC_RX))
servo_uart = UART(
    0, baudrate=cfg.SERVO_BAUD, tx=Pin(cfg.PIN_SERVO_TX), rx=Pin(cfg.PIN_SERVO_RX)
)

port_a = Poke(valve_pin=cfg.PIN_VALVE_A, led_pin=cfg.PIN_LED_A, ir_pin=cfg.PIN_IR_A)
port_b = Poke(valve_pin=cfg.PIN_VALVE_B, led_pin=cfg.PIN_LED_B, ir_pin=cfg.PIN_IR_B)
port_c = Poke(valve_pin=cfg.PIN_VALVE_C, led_pin=cfg.PIN_LED_C, ir_pin=cfg.PIN_IR_C)

buzzer = Buzzer(cfg.PIN_BUZZER)

cam_a = Pin(cfg.PIN_CAM_A, Pin.IN, Pin.PULL_UP)
cam_b = Pin(cfg.PIN_CAM_B, Pin.IN, Pin.PULL_UP)
door_sensor = Pin(cfg.PIN_DOOR_SENSOR, Pin.IN, Pin.PULL_DOWN)
table_sensor = Pin(cfg.PIN_TABLE_SENSOR, Pin.IN, Pin.PULL_DOWN)

door = (
    RatDoor(servo_uart, door_sensor)
    if cfg.RAT_SETTING
    else MiceDoor(servo_uart, door_sensor)
)
table = Table(servo_uart)


def set_led_sync(on):
    indicator_led.value(1 if on else 0)
    sync_out.value(0 if on else 1)  # active-low
