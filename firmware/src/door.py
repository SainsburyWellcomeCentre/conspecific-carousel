"""Door motor driver.

The door is a Dynamixel in current-based position mode. setup() finds the
servo, then drives towards home with a low current until it stalls against
the end stop, and takes that as the closed position.

Status values (Harp register DoorStatus):

    IDLE         0x00  not set up yet
    CLOSE        0x01  at the home (closed) position
    OPEN         0x02  at the open position
    MOVING       0x03  a move is in progress
    CALIBRATING  0x04  setup() is finding the servo and homing
    PAUSE        0x05  stopped part-way by stop()
    ERROR        0xFF  the servo did not answer; the next command retries

A move that has not arrived after MOVE_TIMEOUT_MS of moving counts as
arrived: the status becomes OPEN or CLOSE all the same. Time spent in
PAUSE does not count. Resuming towards the same target carries on the
same clock; a new target or a re-home starts it again.

The servo may be absent or unpowered. The device must still start, so a
servo error only sets ERROR. ERROR is cleared once setup() succeeds.
"""

import asyncio
import time
from asyncio import Event

from dynamixel import Dynamixel, DynamixelModel
from micropython import const

import servo

IDLE = const(0x00)
CLOSE = const(0x01)
OPEN = const(0x02)
MOVING = const(0x03)
CALIBRATING = const(0x04)
PAUSE = const(0x05)
ERROR = const(0xFF)

DOOR_ID = const(1)
TOLERANCE = const(20)
POLL_MS = const(100)
SETTLE_MS = const(2000)  # hold after a move so the motor fully stops
MOVE_TIMEOUT_MS = const(10_000)  # moving time after which a move counts as arrived

VEL_OPEN_DEFAULT = const(255)
VEL_CLOSE_DEFAULT = const(0)
VEL_OFFSET = const(40)  # added to every speed before it is sent

# Homing: wait for the motor to start, then call it stalled after
# HOME_STILL_POLLS polls in a row that each moved less than TOLERANCE.
HOME_START_MS = const(2500)
HOME_POLL_MS = const(200)
HOME_STILL_POLLS = const(10)
HOME_HOLD_MS = const(3000)


class Door(Dynamixel):
    # Set by the subclass for each door type.
    MODEL = DynamixelModel.UNKNOWN
    TRQ_OPEN = 0
    TRQ_CLOSE = 0
    LENGTH = 0  # door travel in encoder ticks
    HOME_OVERSHOOT = 0  # extra travel asked for while homing
    HOME_OFFSET = 0  # home position, ticks off the end stop

    def __init__(self, uart):
        # No servo I/O here; setup() does it.
        super().__init__(uart, model=self.MODEL, id=DOOR_ID)
        self._uart = uart
        self._ready = False
        self._iserror = False
        self._iscalibrating = False
        self._isclosed = False
        self._isopened = False
        self._ismoving = False
        self._task = None
        self._reported = None
        # Moving time spent so far towards _move_target. Kept across a
        # pause, so the timeout counts only time spent moving.
        self._move_target = None
        self._move_ms = 0
        self.open_pos = 0
        self.home_pos = 0
        self.target_pos = 0
        self.speed_open = VEL_OPEN_DEFAULT
        self.speed_close = VEL_CLOSE_DEFAULT
        # Status values not yet sent to the host, oldest first.
        self.pending = []
        self.isr = Event()

    @property
    def status(self) -> int:
        if self._iserror:
            return ERROR
        if self._iscalibrating:
            return CALIBRATING
        if not self._ready:
            return IDLE
        if self._ismoving:
            return MOVING
        if self._isopened:
            return OPEN
        if self._isclosed:
            return CLOSE
        return PAUSE

    @property
    def torque(self):
        return self.current_limit

    @torque.setter
    def torque(self, val):
        # Current Limit is in EEPROM, which needs torque off.
        self.torque_enabled = False
        self.current_limit = val
        self.torque_enabled = True

    @property
    def speed(self):
        return self.profile_velocity - VEL_OFFSET

    @speed.setter
    def speed(self, vel):
        self.torque_enabled = False
        self.profile_velocity = vel + VEL_OFFSET
        self.torque_enabled = True

    async def setup(self):
        """Find the servo, configure it and home the door.

        Takes several seconds. Returns True on success; on failure the
        status is ERROR.
        """
        self._iscalibrating = True
        self._ready = False
        self._isopened = False
        self._isclosed = False
        self._move_target = None
        self._report()
        try:
            model = servo.scan(self._uart, DOOR_ID)
            if model != self.MODEL:
                raise RuntimeError("Door servo is model %d, expected %d" % (model, self.MODEL))
            self.torque_enabled = False
            self.operating_mode = 5  # current-based position control
            self.speed = 10
            self.torque = 0
            self.home_pos = self.present_position - self.LENGTH - self.HOME_OVERSHOOT
            self.torque = self.TRQ_CLOSE
            await self._home()
            self.home_pos += self.HOME_OFFSET
            self.open_pos = self.home_pos + self.LENGTH
            self.target_pos = self.home_pos
            self._isclosed = True
            self._ready = True
            self._iserror = False
        except Exception:
            self._iserror = True
        finally:
            self._iscalibrating = False
            self._report()
        return self._ready

    async def _home(self):
        """Drive to home_pos until the door stalls, then take that as home."""
        self.torque_enabled = True
        self.goal_extend_position = self.home_pos
        last_pos = self.present_position
        await asyncio.sleep_ms(HOME_START_MS)
        still = 0
        while still <= HOME_STILL_POLLS:
            pos = self.present_position
            if abs(last_pos - pos) < TOLERANCE:
                still += 1
            else:
                still = 0
            last_pos = pos
            await asyncio.sleep_ms(HOME_POLL_MS)
        self.home_pos = self.present_position
        self.goal_extend_position = self.home_pos + 40
        await asyncio.sleep_ms(HOME_HOLD_MS)
        self.torque_enabled = False

    def open(self):
        return self._start(OPEN)

    def close(self):
        return self._start(CLOSE)

    def stop(self):
        """Release the door where it is and end the current move.
        Ignored while calibrating.
        """
        if self._iscalibrating or not self._cancel():
            return
        self._ismoving = False
        try:
            self.torque_enabled = False
        except Exception:
            self._fail()
        self._report()

    def _start(self, target):
        """Start a move to OPEN or CLOSE. Replaces any move in progress.

        No servo I/O happens here; the move runs in its own task. Returns
        False while calibrating.
        """
        if self._iscalibrating:
            return False
        self._cancel()
        self._task = asyncio.create_task(self._run(target))
        return True

    def _cancel(self):
        """Cancel the move task. Returns True if one was running."""
        t = self._task
        self._task = None
        if t is not None and not t.done():
            t.cancel()
            return True
        return False

    async def _run(self, target):
        try:
            # After an error, retry setup. It homes, so the door ends CLOSE.
            if not self._ready and not await self.setup():
                return
            if self.status == target:
                return
            if target == OPEN:
                self.torque = self.TRQ_OPEN
                self.speed = self.speed_open
                self.target_pos = self.open_pos
            else:
                self.torque = self.TRQ_CLOSE
                self.speed = self.speed_close
                self.target_pos = self.home_pos

            self.torque_enabled = True
            self.goal_extend_position = self.target_pos
            self._isopened = False
            self._isclosed = False
            self._ismoving = True
            self._report()

            if target != self._move_target:
                self._move_target = target
                self._move_ms = 0
            rising = self.target_pos > self.present_position
            last = time.ticks_ms()
            while self._move_ms < MOVE_TIMEOUT_MS:
                pos = self.present_position
                if rising:
                    if pos >= self.target_pos - TOLERANCE:
                        break
                elif pos <= self.target_pos + TOLERANCE:
                    break
                await asyncio.sleep_ms(POLL_MS)
                # Added each poll, so a stop() keeps the time spent so far.
                now = time.ticks_ms()
                self._move_ms += time.ticks_diff(now, last)
                last = now
            # Arrived, or timed out: either way the move is done.
            self._move_target = None

            self._isopened = target == OPEN
            self._isclosed = target == CLOSE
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


class RatDoor(Door):
    MODEL = DynamixelModel.XM430_W350
    TRQ_OPEN = 50
    TRQ_CLOSE = 15
    LENGTH = 6000
    HOME_OVERSHOOT = 0
    HOME_OFFSET = 20


class MiceDoor(Door):
    MODEL = DynamixelModel.XC330_T181
    TRQ_OPEN = 550
    TRQ_CLOSE = 350
    LENGTH = 4400
    HOME_OVERSHOOT = 2000
    HOME_OFFSET = 50
