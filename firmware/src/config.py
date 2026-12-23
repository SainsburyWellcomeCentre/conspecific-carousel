"""Carousel settings: pins, bus speeds, Harp registers and device identity.

Change values here. The other files read them from this module.
"""

from micropython import const

# ---- Animal setup ---------------------------------------------------------
RAT_SETTING = False  # True: rat door (XM430). False: mouse door (XC330).

# ---- Pins (Raspberry Pi Pico 2) -------------------------------------------
PIN_VALVE_A = const(0)
PIN_VALVE_B = const(1)
PIN_VALVE_C = const(2)
PIN_LED_A = const(3)
PIN_LED_B = const(4)
PIN_LED_C = const(5)
PIN_BUZZER = const(7)
PIN_CAM_A = const(8)
PIN_CAM_B = const(9)
PIN_SYNC_OUT = const(10)  # active-low: 0 = sync pulse
PIN_IR_A = const(12)
PIN_IR_B = const(13)
PIN_IR_C = const(14)
PIN_SERVO_TX = const(16)
PIN_SERVO_RX = const(17)
PIN_SYNC_RX = const(21)
PIN_INDICATOR_LED = const(25)
PIN_DOOR_SENSOR = const(26)
PIN_TABLE_SENSOR = const(27)

# ---- Buses ----------------------------------------------------------------
SYNC_BAUD = const(100_000)
SERVO_BAUD = const(1_000_000)

# ---- Harp application registers -------------------------------------------
# All U8. Inputs send an event on every edge. Status registers send an event
# on every change.
ADDR_LED_SYNC = const(0x20)  # RW, 1 = indicator LED on and sync out low
ADDR_DOOR_SENSOR = const(0x21)  # RO | event
ADDR_TABLE_SENSOR = const(0x22)  # RO | event
ADDR_CAM_A = const(0x23)  # RO | event
ADDR_CAM_B = const(0x24)  # RO | event

ADDR_DOOR_AUTO_PAUSE = const(
    0x27
)  # RW | NV, 1 = pause closing while the door sensor is triggered
ADDR_DOOR_STATUS = const(0x28)  # RO | event, see door.py
ADDR_DOOR_CMD = const(0x29)  # WO, 0 = open, 1 = close, 2 = stop
ADDR_DOOR_OPEN_SPEED = const(0x2A)  # RW
ADDR_DOOR_CLOSE_SPEED = const(0x2B)  # RW

ADDR_TABLE_STATUS = const(0x30)  # RO | event, see table.py
ADDR_TABLE_CMD = const(0x31)  # WO, bit 7 = direction, bits 0-6 = 1/8 turns
ADDR_TABLE_SPEED = const(0x32)  # RW

ADDR_PORT_A_LED = const(0x38)  # RW
ADDR_PORT_A_VALVE = const(0x39)  # RW
ADDR_PORT_A_IR = const(0x3A)  # RO | event, 0 = beam broken
ADDR_PORT_B_LED = const(0x3B)
ADDR_PORT_B_VALVE = const(0x3C)
ADDR_PORT_B_IR = const(0x3D)
ADDR_PORT_C_LED = const(0x3E)
ADDR_PORT_C_VALVE = const(0x3F)
ADDR_PORT_C_IR = const(0x40)

ADDR_BUZZER_EN = const(0x48)  # RW
ADDR_BUZZER_FREQ = const(0x49)  # RW, in units of 20 Hz

# NONVOLATILE registers (marked NV above) are stored here when the host
# writes SAVE to R_RESET_DEV, and restored at boot.
NVM_PATH = "/harp_nvm.bin"

# ---- Harp device identity -------------------------------------------------
WHO_AM_I = const(3004)
FW_VERSION = (2, 0)
HW_VERSION = (1, 0)
HARP_VERSION = (1, 13)
DEVICE_NAME = b"ConspecificCarousel"
