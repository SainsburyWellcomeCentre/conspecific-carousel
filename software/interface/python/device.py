# This file was automatically generated and should not be edited directly.
# To make changes, edit the device metadata and regenerate the interface.

import enum
from typing import Any, ClassVar

import numpy as np
from harp.protocol import (
    AnonymousPayload,
    BitMask,
    Field,
    GroupMask,
    IdentityConverter,
    PayloadType,
    RegisterBase,
    StructPayload,
)
from harp.device.core import REGISTER_MAP as _CORE_REGISTER_MAP


__all__ = [
    "DEVICE_NAME",
    "WHO_AM_I",
    "MotorStatus",
    "EnableFlag",
    "PinLevel",
    "DoorCommandType",
    "TableDirection",
    "LedSyncPayload",
    "DoorSensorPayload",
    "TableSensorPayload",
    "CamAPayload",
    "CamBPayload",
    "DoorAutoPausePayload",
    "DoorStatusPayload",
    "DoorCommandPayload",
    "DoorOpenSpeedPayload",
    "DoorCloseSpeedPayload",
    "TableStatusPayload",
    "TableCommandPayload",
    "TableSpeedPayload",
    "PortALedPayload",
    "PortAValvePayload",
    "PortAIRPayload",
    "PortBLedPayload",
    "PortBValvePayload",
    "PortBIRPayload",
    "PortCLedPayload",
    "PortCValvePayload",
    "PortCIRPayload",
    "BuzzerEnablePayload",
    "BuzzerFrequencyPayload",
    "LedSync",
    "DoorSensor",
    "TableSensor",
    "CamA",
    "CamB",
    "DoorAutoPause",
    "DoorStatus",
    "DoorCommand",
    "DoorOpenSpeed",
    "DoorCloseSpeed",
    "TableStatus",
    "TableCommand",
    "TableSpeed",
    "PortALed",
    "PortAValve",
    "PortAIR",
    "PortBLed",
    "PortBValve",
    "PortBIR",
    "PortCLed",
    "PortCValve",
    "PortCIR",
    "BuzzerEnable",
    "BuzzerFrequency",
    "REGISTER_MAP",
]

DEVICE_NAME: str = "ConspecificCarousel"
WHO_AM_I: int = 3004


class MotorStatus(enum.IntFlag):
    """Specifies the status flags of a motor."""

    MOVING = 0x1
    """A move, or for the door homing, is in progress."""

    OPEN = 0x2
    """Door only. The door rests at the open position."""

    ERROR = 0x4
    """The servo did not answer. The next command retries its setup."""


class EnableFlag(enum.IntEnum):
    """Specifies whether a feature is enabled."""

    DISABLED = 0
    """The feature is disabled."""

    ENABLED = 1
    """The feature is enabled."""


class PinLevel(enum.IntEnum):
    """Specifies the logic level of an input pin."""

    LOW = 0
    """The pin is LOW."""

    HIGH = 1
    """The pin is HIGH."""


class DoorCommandType(enum.IntEnum):
    """Specifies a door command."""

    OPEN = 0
    """Moves the door to the open position."""

    CLOSE = 1
    """Moves the door to the closed position."""

    STOP = 2
    """Stops the door where it is."""


class TableDirection(enum.IntEnum):
    """Specifies the direction of a table turn. Values are shifted into bit 7 by the TableCommand Direction mask."""

    COUNTER_CLOCKWISE = 0
    """Turns the table counter-clockwise."""

    CLOCKWISE = 1
    """Turns the table clockwise."""


class LedSyncPayload(AnonymousPayload[np.uint8]):
    """Represents the LedSync payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class DoorSensorPayload(AnonymousPayload[np.uint8]):
    """Represents the DoorSensor payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class TableSensorPayload(AnonymousPayload[np.uint8]):
    """Represents the TableSensor payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class CamAPayload(AnonymousPayload[np.uint8]):
    """Represents the CamA payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class CamBPayload(AnonymousPayload[np.uint8]):
    """Represents the CamB payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class DoorAutoPausePayload(AnonymousPayload[np.uint8]):
    """Represents the DoorAutoPause payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF, default=EnableFlag.DISABLED)


class DoorStatusPayload(AnonymousPayload[np.uint8]):
    """Represents the DoorStatus payload."""

    __value__: MotorStatus = BitMask(enum=MotorStatus)


class DoorCommandPayload(AnonymousPayload[np.uint8]):
    """Represents the DoorCommand payload."""

    __value__: DoorCommandType = GroupMask(enum=DoorCommandType, mask=0xFF)


class DoorOpenSpeedPayload(AnonymousPayload[np.uint8]):
    """Represents the DoorOpenSpeed payload."""

    __value__: np.uint8 = Field(IdentityConverter(np.uint8), default=np.uint8(255))


class DoorCloseSpeedPayload(AnonymousPayload[np.uint8]):
    """Represents the DoorCloseSpeed payload."""

    __value__: np.uint8 = Field(IdentityConverter(np.uint8), default=np.uint8(0))


class TableStatusPayload(AnonymousPayload[np.uint8]):
    """Represents the TableStatus payload."""

    __value__: MotorStatus = BitMask(enum=MotorStatus)


class TableCommandPayload(StructPayload[np.uint8]):
    """Represents the TableCommand payload."""

    steps: np.uint8 = Field(IdentityConverter(np.uint8), mask=0x7F)
    """Specifies the number of 1/8 revolution steps to turn."""

    direction: TableDirection = GroupMask(enum=TableDirection, mask=0x80)
    """Specifies the direction of the turn."""


class TableSpeedPayload(AnonymousPayload[np.uint8]):
    """Represents the TableSpeed payload."""

    __value__: np.uint8 = Field(IdentityConverter(np.uint8), default=np.uint8(40))


class PortALedPayload(AnonymousPayload[np.uint8]):
    """Represents the PortALed payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class PortAValvePayload(AnonymousPayload[np.uint8]):
    """Represents the PortAValve payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class PortAIRPayload(AnonymousPayload[np.uint8]):
    """Represents the PortAIR payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class PortBLedPayload(AnonymousPayload[np.uint8]):
    """Represents the PortBLed payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class PortBValvePayload(AnonymousPayload[np.uint8]):
    """Represents the PortBValve payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class PortBIRPayload(AnonymousPayload[np.uint8]):
    """Represents the PortBIR payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class PortCLedPayload(AnonymousPayload[np.uint8]):
    """Represents the PortCLed payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class PortCValvePayload(AnonymousPayload[np.uint8]):
    """Represents the PortCValve payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class PortCIRPayload(AnonymousPayload[np.uint8]):
    """Represents the PortCIR payload."""

    __value__: PinLevel = GroupMask(enum=PinLevel, mask=0xFF)


class BuzzerEnablePayload(AnonymousPayload[np.uint8]):
    """Represents the BuzzerEnable payload."""

    __value__: EnableFlag = GroupMask(enum=EnableFlag, mask=0xFF)


class BuzzerFrequencyPayload(AnonymousPayload[np.uint8]):
    """Represents the BuzzerFrequency payload."""

    __value__: np.uint8 = Field(IdentityConverter(np.uint8), default=np.uint8(50))


class LedSync(RegisterBase[EnableFlag]):
    """Specifies the state of the indicator LED and the sync output. When enabled, the indicator LED is on and the active-low sync output is LOW."""

    address: ClassVar[int] = 32
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = LedSyncPayload


class DoorSensor(RegisterBase[PinLevel]):
    """Reports the level of the door sensor on every edge. While DoorAutoPause is enabled, a HIGH level holds a closing door in place."""

    address: ClassVar[int] = 33
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = DoorSensorPayload


class TableSensor(RegisterBase[PinLevel]):
    """Reports the level of the table sensor on every edge."""

    address: ClassVar[int] = 34
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = TableSensorPayload


class CamA(RegisterBase[PinLevel]):
    """Reports the level of the camera A input on every edge."""

    address: ClassVar[int] = 35
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = CamAPayload


class CamB(RegisterBase[PinLevel]):
    """Reports the level of the camera B input on every edge."""

    address: ClassVar[int] = 36
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = CamBPayload


class DoorAutoPause(RegisterBase[EnableFlag]):
    """Specifies whether a closing door is held in place while the door sensor is triggered (HIGH), carrying on once it clears. Opening and homing are never paused. Non-volatile: kept across resets once saved with R_RESET_DEV."""

    address: ClassVar[int] = 39
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = DoorAutoPausePayload


class DoorStatus(RegisterBase[MotorStatus]):
    """Reflects the status of the door motor and reports every change. Reads 0x00 when closed, when stopped part-way, when held by auto pause and before setup."""

    address: ClassVar[int] = 40
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = DoorStatusPayload


class DoorCommand(RegisterBase[DoorCommandType]):
    """Opens, closes or stops the door. Open and close are rejected while the door is homing."""

    address: ClassVar[int] = 41
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = DoorCommandPayload


class DoorOpenSpeed(RegisterBase[np.uint8]):
    """Specifies the door opening speed. An offset of 40 is added before it is sent to the servo as its profile velocity."""

    address: ClassVar[int] = 42
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = DoorOpenSpeedPayload


class DoorCloseSpeed(RegisterBase[np.uint8]):
    """Specifies the door closing speed. An offset of 40 is added before it is sent to the servo as its profile velocity."""

    address: ClassVar[int] = 43
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = DoorCloseSpeedPayload


class TableStatus(RegisterBase[MotorStatus]):
    """Reflects the status of the table motor and reports every change."""

    address: ClassVar[int] = 48
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = TableStatusPayload


class TableCommand(RegisterBase[TableCommandPayload]):
    """Starts a relative turn of the table in steps of 1/8 revolution."""

    address: ClassVar[int] = 49
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = TableCommandPayload


class TableSpeed(RegisterBase[np.uint8]):
    """Specifies the table speed, sent to the servo as its profile velocity."""

    address: ClassVar[int] = 50
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = TableSpeedPayload


class PortALed(RegisterBase[EnableFlag]):
    """Specifies the state of the LED of nose-poke port A."""

    address: ClassVar[int] = 56
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortALedPayload


class PortAValve(RegisterBase[EnableFlag]):
    """Specifies the state of the valve of nose-poke port A."""

    address: ClassVar[int] = 57
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortAValvePayload


class PortAIR(RegisterBase[PinLevel]):
    """Reports the level of the IR beam of nose-poke port A on every edge. LOW means the beam is broken."""

    address: ClassVar[int] = 58
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortAIRPayload


class PortBLed(RegisterBase[EnableFlag]):
    """Specifies the state of the LED of nose-poke port B."""

    address: ClassVar[int] = 59
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortBLedPayload


class PortBValve(RegisterBase[EnableFlag]):
    """Specifies the state of the valve of nose-poke port B."""

    address: ClassVar[int] = 60
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortBValvePayload


class PortBIR(RegisterBase[PinLevel]):
    """Reports the level of the IR beam of nose-poke port B on every edge. LOW means the beam is broken."""

    address: ClassVar[int] = 61
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortBIRPayload


class PortCLed(RegisterBase[EnableFlag]):
    """Specifies the state of the LED of nose-poke port C."""

    address: ClassVar[int] = 62
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortCLedPayload


class PortCValve(RegisterBase[EnableFlag]):
    """Specifies the state of the valve of nose-poke port C."""

    address: ClassVar[int] = 63
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortCValvePayload


class PortCIR(RegisterBase[PinLevel]):
    """Reports the level of the IR beam of nose-poke port C on every edge. LOW means the beam is broken."""

    address: ClassVar[int] = 64
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = PortCIRPayload


class BuzzerEnable(RegisterBase[EnableFlag]):
    """Specifies whether the buzzer is sounding."""

    address: ClassVar[int] = 72
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = BuzzerEnablePayload


class BuzzerFrequency(RegisterBase[np.uint8]):
    """Specifies the buzzer frequency in units of 20 Hz (e.g. 50 = 1000 Hz). Zero is rejected."""

    address: ClassVar[int] = 73
    payload_type: ClassVar[PayloadType] = PayloadType.U8
    payload_class = BuzzerFrequencyPayload


REGISTER_MAP: dict[int, type[RegisterBase[Any]]] = {
    **_CORE_REGISTER_MAP,
    32: LedSync,
    33: DoorSensor,
    34: TableSensor,
    35: CamA,
    36: CamB,
    39: DoorAutoPause,
    40: DoorStatus,
    41: DoorCommand,
    42: DoorOpenSpeed,
    43: DoorCloseSpeed,
    48: TableStatus,
    49: TableCommand,
    50: TableSpeed,
    56: PortALed,
    57: PortAValve,
    58: PortAIR,
    59: PortBLed,
    60: PortBValve,
    61: PortBIR,
    62: PortCLed,
    63: PortCValve,
    64: PortCIR,
    72: BuzzerEnable,
    73: BuzzerFrequency,
}
