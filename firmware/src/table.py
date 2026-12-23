"""Rotary table motor driver.

A turn is a relative move in 1/8 revolution steps (ONE_EIGHTH encoder
ticks each). Status bits are MOVING and ERROR, see motor.py.
"""

import asyncio

from dynamixel import DynamixelModel
from micropython import const

from motor import Motor

ONE_EIGHTH = const(2048)  # encoder ticks per 1/8 revolution

VEL_DEFAULT = const(40)
CURRENT_LIMIT = const(500)


class Table(Motor):
    ID = 2
    MODEL = DynamixelModel.XM430_W350
    NAME = "Table"
    TOLERANCE = 30
    POLL_MS = 50

    def __init__(self, uart):
        super().__init__(uart)
        self._speed = VEL_DEFAULT

    @property
    def speed(self):
        return self._speed

    @speed.setter
    def speed(self, vel):
        # Kept here and sent now if the servo is set up, else by setup().
        self._speed = vel
        if self._ready:
            try:
                self.profile_velocity = vel
            except Exception:  # noqa: BLE001 - any servo error
                self._fail()

    def turn(self, steps, direction=0):
        """Start a relative turn of steps ticks; direction 1 reverses it.
        Replaces any turn in progress.

        No servo I/O happens here; the turn runs in its own task.
        """
        self._start(self._turn(-steps if direction else steps))

    async def _configure(self):
        self.current_limit = CURRENT_LIMIT
        self.profile_velocity = self._speed
        self.target_pos = self.present_position

    async def _turn(self, steps):
        if not await self._ensure_ready():
            return
        self._drive_to(self.present_position + steps)
        rising = steps > 0
        while not self._reached(rising):
            await asyncio.sleep_ms(self.POLL_MS)
        await self._finish()
