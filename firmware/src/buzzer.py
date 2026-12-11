from machine import Pin, PWM
from micropython import const

DEFAULT_FREQ = const(1000)  # Hz
FREQ_UNIT = const(20)  # freq is set and read in steps of 20 Hz
DUTY_ON = const(32768)  # 50 %


class Buzzer:

    def __init__(self, pin):
        self._out = PWM(Pin(pin), freq=DEFAULT_FREQ, duty_u16=0)
        self._enabled = False
        # Kept, not read back: the PWM may round the frequency down a step.
        self._units = DEFAULT_FREQ // FREQ_UNIT

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, on: bool):
        self._out.duty_u16(DUTY_ON if on else 0)
        self._enabled = bool(on)

    @property
    def freq(self) -> int:
        """Frequency in units of FREQ_UNIT Hz."""
        return self._units

    @freq.setter
    def freq(self, units: int):
        self._out.freq(units * FREQ_UNIT)
        self._units = units
