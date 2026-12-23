"""Shared base for the door and table servo drivers.

Each motor is one Dynamixel on the shared servo bus, run in current-based
position mode. A move runs in its own asyncio task, so a host command never
waits on servo I/O; a new move or stop() cancels the one in progress.

Status bits (Harp registers DoorStatus and TableStatus):

    MOVING  0x01  0 = idle, 1 = moving
    OPEN    0x02  door only: 0 = closed, 1 = at the open position
    ERROR   0x04  the servo did not answer; the next command retries setup()

Each status change is appended to `pending` and `isr` is set; carousel.py
sends them to the host as events.

The servo may be absent or unpowered. The device must still start, so a
servo error only sets ERROR. ERROR is cleared once setup() succeeds.
"""

import asyncio
from asyncio import Event

from dynamixel import Dynamixel, DynamixelModel
from micropython import const

from config import SERVO_BAUD

# Status bits.
MOVING = const(0x01)
OPEN = const(0x02)
ERROR = const(0x04)

CURRENT_BASED_POSITION = const(5)  # Dynamixel operating mode
SETTLE_MS = const(2000)  # hold after a move so the motor fully stops


class Motor(Dynamixel):
    # Set by each subclass.
    ID = 0
    MODEL = DynamixelModel.UNKNOWN
    NAME = "Motor"  # used in error messages
    TOLERANCE = 20  # encoder ticks from the target that count as arrived
    POLL_MS = 100  # position poll interval while moving

    def __init__(self, uart):
        # No servo I/O here; setup() does it.
        super().__init__(uart, model=self.MODEL, id=self.ID)
        self._ready = False  # setup() succeeded
        self._error = False
        self._moving = False
        self._task = None  # the move in progress
        self._reported = None  # last status queued for the host
        self.target_pos = 0
        # Status values not yet sent to the host, oldest first.
        self.pending = []
        self.isr = Event()

    @property
    def status(self) -> int:
        return self._status()

    def _status(self):
        """Status bits; subclasses add their own."""
        s = MOVING if self._moving else 0
        if self._error:
            s |= ERROR
        return s

    async def setup(self):
        """Find and configure the servo. Returns True on success; on failure
        the ERROR bit is set.
        """
        ok = await self._try_setup()
        self._report()
        return ok

    async def _try_setup(self):
        """setup() without the status report: _connect(), then _configure().
        Sets or clears ERROR and returns whether it succeeded.
        """
        self._ready = False
        try:
            self._connect()
            await self._configure()
            self._ready = True
            self._error = False
        except Exception:  # noqa: BLE001 - any servo error
            self._error = True
        return self._ready

    async def _configure(self):
        """Subclass servo setup, run after _connect(). Raises on a servo error."""

    def stop(self):
        """Release the motor where it is and end the current move."""
        if not self._cancel():
            return
        self._moving = False
        try:
            self.torque_enabled = False
        except Exception:  # noqa: BLE001 - any servo error
            self._fail()
        self._report()

    # ---- For subclasses -------------------------------------------------

    def _connect(self):
        """Find the servo and put it in current-based position mode.

        Pings by ID (the bus is shared) and moves the servo and the UART to
        SERVO_BAUD. Raises if the servo is missing or the wrong model.
        """
        if self.scan(self.ID, baudrate=SERVO_BAUD) is None:
            raise RuntimeError(f"{self.NAME} servo not found")
        if self.model != self.MODEL:
            raise RuntimeError(
                f"{self.NAME} servo is model {self.model}, expected {self.MODEL}"
            )
        self.torque_enabled = False
        # EEPROM: the library turns torque off for the write if needed.
        self.operating_mode = CURRENT_BASED_POSITION

    async def _ensure_ready(self):
        """Run setup() if the servo is not set up (e.g. after an error)."""
        return self._ready or await self.setup()

    def _start(self, coro):
        """Run coro as the current move, replacing any move in progress.
        A servo error in it calls _fail().
        """
        self._cancel()
        self._task = asyncio.create_task(self._guard(coro))

    async def _guard(self, coro):
        try:
            await coro
        except Exception:  # noqa: BLE001 - any servo error
            # A servo comms error. A CancelledError passes through.
            self._fail()

    def _cancel(self):
        """Cancel the move task. Returns True if one was running."""
        t = self._task
        self._task = None
        if t is not None and not t.done():
            t.cancel()
            return True
        return False

    def _drive_to(self, pos):
        """Send the motor towards pos and report MOVING."""
        self.target_pos = pos
        self.torque_enabled = True
        self.goal_extend_position = pos
        self._moving = True
        self._report()

    def _reached(self, rising):
        """True once the motor is within TOLERANCE of target_pos, coming
        from below (rising) or above.
        """
        pos = self.present_position
        if rising:
            return pos >= self.target_pos - self.TOLERANCE
        return pos <= self.target_pos + self.TOLERANCE

    async def _finish(self):
        """End a move: report idle, hold while it settles, then release."""
        self._moving = False
        self._report()
        await asyncio.sleep_ms(SETTLE_MS)
        self.torque_enabled = False

    def _fail(self):
        self._error = True
        self._ready = False
        self._moving = False
        self._report()

    def _report(self):
        """Queue the status for the host if it changed."""
        s = self.status
        if s != self._reported:
            self._reported = s
            self.pending.append(s)
            self.isr.set()
