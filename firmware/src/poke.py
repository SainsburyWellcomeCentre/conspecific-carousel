from machine import Pin


class Poke:
    """One nose-poke port: a water valve, a cue LED and an IR beam.

    ir is a plain input Pin (0 = beam broken). carousel.py binds it to a
    Harp event register.
    """

    def __init__(self, valve_pin, led_pin, ir_pin):
        self._valve = Pin(valve_pin, Pin.OUT, value=0)
        self._led = Pin(led_pin, Pin.OUT, value=0)
        self.ir = Pin(ir_pin, Pin.IN, Pin.PULL_UP)

    @property
    def led(self) -> bool:
        return self._led.value() == 1

    @led.setter
    def led(self, on: bool):
        self._led.value(1 if on else 0)

    @property
    def valve(self) -> bool:
        return self._valve.value() == 1

    @valve.setter
    def valve(self, on: bool):
        self._valve.value(1 if on else 0)
