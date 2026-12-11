"""Rotary table motor driver.

The table is a Dynamixel in current-based position mode. A turn is a
relative move in 1/8 revolution steps (ONE_EIGHTH encoder ticks each).

Status values (Harp register TableStatus), shared with the door:

    IDLE    0x00  stopped, or not set up yet
    MOVING  0x03  a turn is in progress
    ERROR   0xFF  the servo did not answer; the next turn retries

The servo may be absent or unpowered. The device must still start, so a
servo error only sets ERROR. ERROR is cleared once setup() succeeds.
"""

import asyncio
from asyncio import Event

from dynamixel import Dynamixel, DynamixelModel
from micropython import const

import servo

IDLE = const(0x00)
MOVING = const(0x03)
ERROR = const(0xFF)

TABLE_ID = const(2)
MODEL = DynamixelModel.XM430_W350
TOLERANCE = const(30)
POLL_MS = const(50)
SETTLE_MS = const(2000)  # hold after a move so the motor fully stops
ONE_EIGHTH = const(2048)

VEL_DEFAULT = const(40)
TRQ_DEFAULT = const(500)


class Table(Dynamixel):

    def __init__(self, uart):
        # No servo I/O here; setup() does it.
        super().__init__(uart, model=MODEL, id=TABLE_ID)
        self._uart = uart
        self._ready = False
        self._iserror = False
        self._ismoving = False
        self._speed = VEL_DEFAULT
        self._task = None
        self._reported = None
        self.target_pos = 0
        # Status values not yet sent to the host, oldest first.
        self.pending = []
        self.isr = Event()

    @property
    def is_moving(self) -> bool:
        return self._ismoving

    @property
    def status(self) -> int:
        if self._iserror:
            return ERROR
        return MOVING if self._ismoving else IDLE

    @property
    def speed(self):
        return self._speed

    @speed.setter
    def speed(self, vel):
        # Kept here and sent now if the servo is set up, else by setup().
        self._speed = vel
        if self._ready:
            try:
                self._write_speed()
            except Exception:
                self._fail()

    def _write_speed(self):
        temp = self.torque_enabled
        self.torque_enabled = False
        self.profile_velocity = self._speed
        # Do not switch the motor on if it was off.
        self.torque_enabled = temp

    async def setup(self):
        """Find and configure the servo. Returns True on success; on failure
        the status is ERROR.
        """
        self._ready = False
        try:
            model = servo.scan(self._uart, TABLE_ID)
            if model != MODEL:
                raise RuntimeError("Table servo is model %d, expected %d" % (model, MODEL))
            self.torque_enabled = False
            self.operating_mode = 5  # current-based position control
            self.current_limit = TRQ_DEFAULT
            self._write_speed()
            self.target_pos = self.present_position
            self._ready = True
            self._iserror = False
        except Exception:
            self._iserror = True
        self._report()
        return self._ready

    def turn(self, steps, direction=0):
        """Start a relative turn of steps ticks; direction 1 reverses it.
        Replaces any turn in progress.

        No servo I/O happens here; the turn runs in its own task.
        """
        if direction:
            steps = -steps
        self._cancel()
        self._task = asyncio.create_task(self._run(steps))

    def stop(self):
        """Release the table where it is and end the current turn."""
        if not self._cancel():
            return
        self._ismoving = False
        try:
            self.torque_enabled = False
        except Exception:
            self._fail()
        self._report()

    def _cancel(self):
        """Cancel the turn task. Returns True if one was running."""
        t = self._task
        self._task = None
        if t is not None and not t.done():
            t.cancel()
            return True
        return False

    async def _run(self, steps):
        try:
            if not self._ready and not await self.setup():
                return
            self.target_pos = self.present_position + steps
            self.torque_enabled = True
            self.goal_extend_position = self.target_pos
            self._ismoving = True
            self._report()

            if self.target_pos > self.present_position:
                while self.present_position < self.target_pos - TOLERANCE:
                    await asyncio.sleep_ms(POLL_MS)
            else:
                while self.present_position > self.target_pos + TOLERANCE:
                    await asyncio.sleep_ms(POLL_MS)

            self._ismoving = False
            self._report()

            await asyncio.sleep_ms(SETTLE_MS)
            self.torque_enabled = False
        except Exception:
            # A servo comms error. A CancelledError passes through.
            self._fail()

    def _fail(self):
        self._iserror = True
        self._ready = False
        self._ismoving = False
        self._report()

    def _report(self):
        """Queue the status for the host if it changed."""
        s = self.status
        if s != self._reported:
            self._reported = s
            self.pending.append(s)
            self.isr.set()
