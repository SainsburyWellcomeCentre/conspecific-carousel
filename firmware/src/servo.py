"""Finds a servo on the bus and moves it to the bus baud rate.

The door and table drivers call scan() at the start of setup(), so the rest
of their servo I/O can assume the servo answers at SERVO_BAUD.

scan() blocks: Dynamixel.ping waits 100 ms per baud rate, so a missing
servo holds the event loop for about 0.8 s per scan.
"""

from dynamixel import Dynamixel

from config import SERVO_BAUD

# Baud rates the X series supports, the target first so a servo that is
# already set up is found on the first ping.
SCAN_BAUDS = (SERVO_BAUD, 57600, 115200, 2_000_000, 3_000_000, 4_000_000, 4_500_000, 9600)


def scan(uart, servo_id):
    """Find servo_id at any baud rate and set it to SERVO_BAUD.

    Pings by ID, not broadcast: the door and the table share the bus, and
    two replies to a broadcast ping would collide. Leaves the UART at
    SERVO_BAUD. Returns the servo's model number. Raises if the servo does
    not answer.
    """
    servo = Dynamixel(uart, id=servo_id)
    found = None
    for bps in SCAN_BAUDS:
        try:
            if servo.ping(bps, servo_id):  # also loads the control table
                found = bps
                break
        except Exception:
            pass  # the UART may not support this rate
    if found is None:
        uart.init(baudrate=SERVO_BAUD, bits=8, parity=None, stop=1)
        raise RuntimeError("Servo %d not found" % servo_id)

    if found != SERVO_BAUD:
        # Baud rate is in EEPROM, which needs torque off.
        servo.torque_enabled = False
        servo.baudrate = SERVO_BAUD  # also switches the UART
        if not servo.ping(SERVO_BAUD, servo_id):
            raise RuntimeError("Servo %d did not answer at %d baud" % (servo_id, SERVO_BAUD))
    return servo.model
