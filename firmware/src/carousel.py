"""Carousel behaviour on top of a HarpDevice.

attach(device) adds the application registers and tasks:

    Inputs     IR beams, cameras, door and table sensors: event on every edge
    LED/Sync   host writes 1/0 -> indicator LED on/off, sync out low/high
    Door       set up and homed at start; host writes open/close/stop;
               event on every status change; optional auto pause of
               closing while the door sensor is triggered
    Table      set up at start; host writes direction + 1/8 turns;
               event on every status change
    Ports      LED and valve of each nose-poke port
    Buzzer     on/off and frequency

A motor whose servo does not answer sets the ERROR bit (0x04) in its status
register; the next command retries the setup.

Pin edges are timestamped in a hard IRQ by bind_pin_event. Motor status
changes are queued by the driver and sent by a task, so servo I/O never
runs inside an interrupt and asyncio is never touched from one.
"""

from machine import Pin
from microharp import EVENT, NONVOLATILE, PT_U8, READ_ONLY, READ_WRITE, WRITE_ONLY
from microharp.registers import OP_OP_MODE_ACTIVE, OP_OP_MODE_MASK, R_OPERATION_CONTROL

import config as cfg
import hardware as hw
from table import ONE_EIGHTH

# Door command values.
CMD_OPEN = 0x00
CMD_CLOSE = 0x01
CMD_STOP = 0x02

# Write handler return value for a rejected write (sends WRITE_ERROR).
ERR_INVALID = 1


def attach(device):
    op_reg = device.bank.get(R_OPERATION_CONTROL)

    def active():
        """Harp events are only allowed in Active mode."""
        return (
            op_reg is not None
            and (op_reg.storage[0] & OP_OP_MODE_MASK) == OP_OP_MODE_ACTIVE
        )

    _add_inputs(device)
    _add_led_sync(device)
    _add_door(device, active)
    _add_table(device, active)
    _add_ports(device)
    _add_buzzer(device)


def _add_inputs(device):
    # Each edge sends an event with the pin level; reads return the level.
    # The door sensor's edges also drive the door's auto pause.
    for pin, address, name, on_irq in (
        (hw.door_sensor, cfg.ADDR_DOOR_SENSOR, "DoorSensor", hw.door.on_sensor_irq),
        (hw.table_sensor, cfg.ADDR_TABLE_SENSOR, "TableSensor", None),
        (hw.cam_a, cfg.ADDR_CAM_A, "CamA", None),
        (hw.cam_b, cfg.ADDR_CAM_B, "CamB", None),
        (hw.port_a.ir, cfg.ADDR_PORT_A_IR, "PortA_IR", None),
        (hw.port_b.ir, cfg.ADDR_PORT_B_IR, "PortB_IR", None),
        (hw.port_c.ir, cfg.ADDR_PORT_C_IR, "PortC_IR", None),
    ):
        device.bind_pin_event(
            pin,
            address=address,
            payload_type=PT_U8,
            trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,
            name=name,
            on_irq=on_irq,
        )


def _add_setting(device, address, name, initial, apply, access=READ_WRITE):
    """Add a RW U8 register. A write calls apply(value), which acts on the
    hardware and returns the value to store, or raises ValueError to reject
    the write.
    """
    reg = device.add_u8(address, access=access, name=name)
    reg.storage[0] = initial

    async def _write(reg, payload, _apply=apply):
        try:
            reg.storage[0] = _apply(payload[0])
        except ValueError:
            return ERR_INVALID

    reg.on_write = _write
    return reg


def _add_led_sync(device):
    def apply(value):
        hw.set_led_sync(value)
        return 1 if value else 0

    _add_setting(device, cfg.ADDR_LED_SYNC, "LedSync", 0, apply)


def _add_door(device, active):
    door = hw.door

    def apply_open_speed(value):
        door.speed_open = value
        return value

    def apply_close_speed(value):
        door.speed_close = value
        return value

    _add_setting(
        device,
        cfg.ADDR_DOOR_OPEN_SPEED,
        "DoorOpenSpeed",
        door.speed_open,
        apply_open_speed,
    )
    _add_setting(
        device,
        cfg.ADDR_DOOR_CLOSE_SPEED,
        "DoorCloseSpeed",
        door.speed_close,
        apply_close_speed,
    )

    def apply_auto_pause(value):
        door.auto_pause = bool(value)
        return 1 if value else 0

    # Non-volatile: saved by R_RESET_DEV SAVE. The device restores the
    # stored value into the register at run(), after attach() and without
    # calling the write handler, so the sensor task applies it to the door.
    auto_pause = _add_setting(
        device,
        cfg.ADDR_DOOR_AUTO_PAUSE,
        "DoorAutoPause",
        0,
        apply_auto_pause,
        access=READ_WRITE | NONVOLATILE,
    )

    @device.task
    async def _door_sensor_task():
        door.auto_pause = auto_pause.storage[0]
        await door.sensor_task()

    device.add_u8(cfg.ADDR_DOOR_CMD, access=WRITE_ONLY, name="DoorCommand")

    @device.on_write(address=cfg.ADDR_DOOR_CMD, payload_type=PT_U8, name="DoorCommand")
    async def _command(reg, payload):
        cmd = payload[0]
        # open/close are refused while the door is calibrating.
        if cmd == CMD_OPEN:
            if not door.open():
                return ERR_INVALID
        elif cmd == CMD_CLOSE:
            if not door.close():
                return ERR_INVALID
        elif cmd == CMD_STOP:
            door.stop()
        else:
            return ERR_INVALID
        reg.storage[0] = cmd

    _add_status(device, active, door, cfg.ADDR_DOOR_STATUS, "DoorStatus")


def _add_table(device, active):
    table = hw.table

    def apply_speed(value):
        table.speed = value
        return value

    _add_setting(device, cfg.ADDR_TABLE_SPEED, "TableSpeed", table.speed, apply_speed)

    device.add_u8(cfg.ADDR_TABLE_CMD, access=WRITE_ONLY, name="TableCommand")

    @device.on_write(
        address=cfg.ADDR_TABLE_CMD, payload_type=PT_U8, name="TableCommand"
    )
    async def _command(reg, payload):
        value = payload[0]
        direction = (value >> 7) & 1
        eighths = value & 0x7F
        table.turn(eighths * ONE_EIGHTH, direction)
        reg.storage[0] = value

    _add_status(device, active, table, cfg.ADDR_TABLE_STATUS, "TableStatus")


def _add_status(device, active, motor, address, name):
    """Status register for a motor driver: reads return the live status, and
    each queued status change is sent as an event.
    """
    reg = device.add_u8(address, access=READ_ONLY | EVENT, name=name)
    reg.storage[0] = motor.status

    # Find, configure (and for the door, home) the servo once the device runs.
    device.task(motor.setup)

    @device.on_read(address=address, payload_type=PT_U8, name=name)
    async def _read(reg):
        reg.storage[0] = motor.status

    @device.task
    async def _status_task():
        payload = bytearray(1)
        while True:
            await motor.isr.wait()
            # Clear before sending, so a change made during an emit is kept.
            motor.isr.clear()
            while motor.pending:
                status = motor.pending.pop(0)
                reg.storage[0] = status
                if active():
                    payload[0] = status
                    await device.emit(address, payload, PT_U8)


def _add_ports(device):
    for port, led_addr, valve_addr, label in (
        (hw.port_a, cfg.ADDR_PORT_A_LED, cfg.ADDR_PORT_A_VALVE, "PortA"),
        (hw.port_b, cfg.ADDR_PORT_B_LED, cfg.ADDR_PORT_B_VALVE, "PortB"),
        (hw.port_c, cfg.ADDR_PORT_C_LED, cfg.ADDR_PORT_C_VALVE, "PortC"),
    ):

        def apply_led(value, _port=port):
            _port.led = bool(value)
            return 1 if value else 0

        def apply_valve(value, _port=port):
            _port.valve = bool(value)
            return 1 if value else 0

        _add_setting(device, led_addr, label + "_LED", 0, apply_led)
        _add_setting(device, valve_addr, label + "_Valve", 0, apply_valve)


def _add_buzzer(device):
    buzzer = hw.buzzer

    def apply_enabled(value):
        buzzer.enabled = bool(value)
        return 1 if value else 0

    def apply_freq(value):
        if value == 0:
            raise ValueError("frequency must be > 0")
        buzzer.freq = value
        return value

    _add_setting(device, cfg.ADDR_BUZZER_EN, "BuzzerEnable", 0, apply_enabled)
    _add_setting(
        device, cfg.ADDR_BUZZER_FREQ, "BuzzerFrequency", buzzer.freq, apply_freq
    )
