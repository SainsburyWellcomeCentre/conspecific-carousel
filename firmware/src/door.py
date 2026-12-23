"""Door motor driver.

setup() finds the servo, then homes: it drives towards the closed end with a
low current until the door stalls against the end stop, and takes that as
the closed position. The open position is LENGTH ticks above it.

Status bits (see motor.py):

    MOVING  set while a move or homing is in progress
    OPEN    set while the door rests at the open position
    ERROR   the servo did not answer

The door reads 0x00 when closed, when stopped part-way by stop(), when held
by auto pause and before it is set up.

Move timeout: a move that has not arrived after MOVE_TIMEOUT_MS of moving
counts as arrived. Time spent stopped or auto-paused does not count; a
move resumed towards the same target carries on the same clock, a new
target or a re-home starts it again.

Auto pause (auto_pause, Harp register DoorAutoPause): while the door is
closing, a triggered door sensor (pin high) holds the door where it is and
clears MOVING; once the sensor clears, the door carries on closing. Opening
and homing are never paused. The sensor is not polled: carousel.py passes
on_sensor_irq to the door sensor's bind_pin_event, and each edge wakes
sensor_task.
"""

import asyncio
import time

from dynamixel import DynamixelModel
from micropython import const

from motor import MOVING, OPEN, Motor

# Where the door is going or resting.
_CLOSED = const(0)
_OPENED = const(1)

MOVE_TIMEOUT_MS = const(10_000)

VEL_OPEN_DEFAULT = const(255)
VEL_CLOSE_DEFAULT = const(0)
VEL_OFFSET = const(40)  # added to every speed before it is sent
VEL_HOMING = const(10)

# Homing: wait HOME_START_MS for the door to start, then call it stalled
# after HOME_STILL_POLLS polls in a row that each moved less than TOLERANCE.
# Then hold HOME_HOLD_OFFSET ticks off the end stop for HOME_HOLD_MS.
HOME_START_MS = const(2500)
HOME_POLL_MS = const(200)
HOME_STILL_POLLS = const(10)
HOME_HOLD_OFFSET = const(40)
HOME_HOLD_MS = const(3000)


class Door(Motor):
    ID = 1
    NAME = "Door"
    TOLERANCE = 20
    POLL_MS = 100

    # Set by the subclass for each door type.
    CURRENT_OPEN = 0  # current limit while opening
    CURRENT_CLOSE = 0  # current limit while closing and homing
    LENGTH = 0  # door travel in encoder ticks
    HOME_OVERSHOOT = 0  # extra travel asked for while homing
    HOME_OFFSET = 0  # closed position, ticks off the end stop

    def __init__(self, uart, sensor):
        super().__init__(uart)
        self.speed_open = VEL_OPEN_DEFAULT
        self.speed_close = VEL_CLOSE_DEFAULT
        self.open_pos = 0
        self.closed_pos = 0
        self._homing = False
        self._resting_at = None  # _OPENED, _CLOSED or None (part-way/unknown)
        # The timeout clock: moving time spent so far towards _clock_target.
        self._clock_target = None
        self._clock_ms = 0

        # Auto pause.
        self._sensor = sensor  # door IR sensor Pin, 1 = triggered
        self._auto_pause = False
        self._closing = False  # a close is in progress
        self._paused = False  # that close is held by auto pause
        # Set from the sensor's hard IRQ to wake sensor_task. The handler
        # takes the bound method as a default arg so the IRQ allocates nothing.
        self._sensor_flag = asyncio.ThreadSafeFlag()

        def _irq(level, _set=self._sensor_flag.set):
            _set()

        self.on_sensor_irq = _irq

    def _status(self):
        s = super()._status()
        if self._homing:
            s |= MOVING
        if self._resting_at == _OPENED:
            s |= OPEN
        return s

    # ---- Commands -------------------------------------------------------

    def open(self):
        """Start opening. Returns False (and does nothing) while homing."""
        return self._start_move(_OPENED)

    def close(self):
        """Start closing. Returns False (and does nothing) while homing."""
        return self._start_move(_CLOSED)

    def stop(self):
        """Release the door where it is. Ignored while homing."""
        if not self._homing:
            super().stop()

    # ---- Setup and homing -----------------------------------------------

    async def setup(self):
        """Find the servo, configure it and home the door. Takes several
        seconds. Returns True on success; on failure the ERROR bit is set.
        """
        self._homing = True
        self._resting_at = None
        self._clock_target = None
        self._report()
        try:
            return await self._try_setup()
        finally:
            self._homing = False
            self._report()

    async def _configure(self):
        self.profile_velocity = VEL_HOMING + VEL_OFFSET
        self.current_limit = self.CURRENT_CLOSE
        end_stop = await self._find_end_stop()
        self.closed_pos = end_stop + self.HOME_OFFSET
        self.open_pos = self.closed_pos + self.LENGTH
        self.target_pos = self.closed_pos
        self._resting_at = _CLOSED

    async def _find_end_stop(self):
        """Drive past the closed end until the door stalls; return where."""
        self.torque_enabled = True
        self.goal_extend_position = (
            self.present_position - self.LENGTH - self.HOME_OVERSHOOT
        )
        last = self.present_position
        await asyncio.sleep_ms(HOME_START_MS)
        still = 0
        while still <= HOME_STILL_POLLS:
            pos = self.present_position
            still = still + 1 if abs(pos - last) < self.TOLERANCE else 0
            last = pos
            await asyncio.sleep_ms(HOME_POLL_MS)
        end_stop = self.present_position
        self.goal_extend_position = end_stop + HOME_HOLD_OFFSET
        await asyncio.sleep_ms(HOME_HOLD_MS)
        self.torque_enabled = False
        return end_stop

    # ---- Moves ----------------------------------------------------------

    def _start_move(self, target):
        """Start a move to target in its own task, replacing any move in
        progress. No servo I/O happens here.
        """
        if self._homing:
            return False
        self._start(self._move(target))
        return True

    async def _move(self, target):
        # After an error, setup() homes again, so the door ends closed.
        if not await self._ensure_ready() or self._resting_at == target:
            return
        if target == _OPENED:
            self.current_limit = self.CURRENT_OPEN
            self.profile_velocity = self.speed_open + VEL_OFFSET
            pos = self.open_pos
        else:
            self.current_limit = self.CURRENT_CLOSE
            self.profile_velocity = self.speed_close + VEL_OFFSET
            pos = self.closed_pos
        self._resting_at = None
        self._drive_to(pos)

        # Sensor edges from here on are handled by sensor_task; this
        # check covers a sensor that is already triggered.
        self._closing = target == _CLOSED
        self._update_pause()
        await self._wait_arrival(target)
        self._closing = False

        self._resting_at = target
        await self._finish()

    async def _wait_arrival(self, target):
        """Wait until the door reaches target_pos or its timeout runs out.
        Time held by auto pause is not counted.
        """
        if target != self._clock_target:
            self._clock_target = target
            self._clock_ms = 0
        rising = self.target_pos > self.present_position
        last = time.ticks_ms()
        while self._clock_ms < MOVE_TIMEOUT_MS:
            if not self._paused and self._reached(rising):
                break
            await asyncio.sleep_ms(self.POLL_MS)
            # Added each poll, so a stop() keeps the time spent so far.
            now = time.ticks_ms()
            if not self._paused:
                self._clock_ms += time.ticks_diff(now, last)
            last = now
        self._clock_target = None

    def _cancel(self):
        self._closing = False
        self._paused = False
        return super()._cancel()

    def _fail(self):
        self._closing = False
        self._paused = False
        self._resting_at = None  # unknown until setup() homes again
        super()._fail()

    # ---- Auto pause -----------------------------------------------------

    @property
    def auto_pause(self):
        return self._auto_pause

    @auto_pause.setter
    def auto_pause(self, on):
        self._auto_pause = bool(on)
        self._sensor_flag.set()  # pause or resume now if needed

    async def sensor_task(self):
        """Pause or resume a close on each door sensor edge."""
        while True:
            await self._sensor_flag.wait()
            try:
                self._update_pause()
            except Exception:  # noqa: BLE001 - any servo error
                self._cancel()
                self._fail()

    def _update_pause(self):
        """Hold a close while auto pause is on and the sensor is triggered;
        send it on towards target_pos once that is no longer so.
        """
        hold = self._closing and self._auto_pause and self._sensor.value()
        if hold and not self._paused:
            self._paused = True
            self.goal_extend_position = self.present_position
            self._moving = False
            self._report()
        elif self._paused and not hold:
            self._paused = False
            if self._closing:
                self._drive_to(self.target_pos)


class RatDoor(Door):
    MODEL = DynamixelModel.XM430_W350
    CURRENT_OPEN = 50
    CURRENT_CLOSE = 15
    LENGTH = 6000
    HOME_OVERSHOOT = 0
    HOME_OFFSET = 20


class MiceDoor(Door):
    MODEL = DynamixelModel.XC330_T181
    CURRENT_OPEN = 550
    CURRENT_CLOSE = 350
    LENGTH = 4400
    HOME_OVERSHOOT = 2000
    HOME_OFFSET = 50
