"""Glue between the browser and the generated Harp interface (device.py).

JavaScript owns the serial port. It calls into this module to turn UI
actions into Harp frames and to turn received bytes into plain dicts.
All encoding and decoding is done by the generated register classes.

Runs in Pyodide and in CPython (for testing).
"""

import enum
import importlib.util
import os

import numpy as np

import device
from harp.device import core
from harp.protocol import MessageType, PayloadBase


def _load_framer():
    """Return HarpFramer without importing harp.device.client.

    The client package __init__ also imports its schema module, which needs
    pydantic. The framer itself only needs harp.protocol, so load its file
    directly.
    """
    import harp.device as pkg

    for base in pkg.__path__:
        path = os.path.join(base, "client", "_framer.py")
        if os.path.exists(path):
            spec = importlib.util.spec_from_file_location("_harp_framer", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module.HarpFramer
    raise ImportError("harp.device.client._framer not found")


HarpFramer = _load_framer()
_framer = HarpFramer()

WHO_AM_I = device.WHO_AM_I
DEVICE_NAME = device.DEVICE_NAME
REGISTERS = device.REGISTER_MAP  # address -> register class
APP_ADDRESSES = sorted(a for a in REGISTERS if a >= 32)


def _register(name):
    reg = getattr(device, name, None) or getattr(core, name, None)
    if reg is None:
        raise KeyError(f"unknown register {name!r}")
    return reg


def _to_value(name, value):
    """Turn a JavaScript value into what the register class expects."""
    if name == "TableCommand":
        return device.TableCommandPayload(
            steps=np.uint8(int(value["steps"])),
            direction=device.TableDirection[value["direction"]],
        )
    if name == "OperationControl":
        return core.OperationControlPayload(
            operation_mode=core.OperationMode[value],
            dump_registers=False,
            mute_replies=False,
            visual_indicators=core.EnableFlag.ENABLED,
            operation_led=core.EnableFlag.ENABLED,
            heartbeat=core.EnableFlag.DISABLED,
        )
    return value


def encode_write(name, value):
    """Return the Write frame for register `name` with `value`."""
    return _register(name).format(_to_value(name, value))


def encode_read(name):
    """Return the Read frame for register `name`."""
    return _register(name).format()


def encode_read_address(address):
    return REGISTERS[address].format()


def _plain(value):
    """Turn a decoded value into something that converts cleanly to JS."""
    if isinstance(value, enum.Flag):
        flags = [m.name for m in type(value) if m.value and (value & m) == m]
        return {"value": int(value), "flags": flags}
    if isinstance(value, enum.Enum):
        return {"value": int(value.value), "label": value.name}
    if isinstance(value, PayloadBase):
        fields = {}
        for key in getattr(type(value), "__annotations__", {}):
            if key.startswith("_"):
                continue
            try:
                fields[key] = _plain(getattr(value, key))
            except AttributeError:
                pass
        return {"fields": fields}
    if isinstance(value, np.generic):
        return {"value": value.item()}
    if isinstance(value, (bytes, bytearray)):
        return {"value": bytes(value).rstrip(b"\x00").decode(errors="replace")}
    if isinstance(value, (int, float, str)):
        return {"value": value}
    return {"value": str(value)}


def _decode(msg):
    reg = REGISTERS.get(msg.address)
    out = {
        "address": msg.address,
        "name": reg.__name__ if reg else f"Register{msg.address}",
        "type": msg.message_type.name,
        "error": msg.has_error,
        "timestamp": msg.timestamp,
        "raw": msg.bytes.hex(" "),
    }
    if reg is not None and not msg.has_error:
        try:
            out.update(_plain(reg.parse(msg)))
        except Exception as exc:  # keep the stream going on a bad payload
            out["decode_error"] = str(exc)
    return out


def app_addresses():
    """Addresses of the application registers, for the initial read-back."""
    return list(APP_ADDRESSES)


def feed(data):
    """Push received bytes; return a list of decoded messages.

    `data` is bytes, or in Pyodide a JsProxy of a Uint8Array.
    """
    _framer.feed(data.to_bytes() if hasattr(data, "to_bytes") else bytes(data))
    return [_decode(m) for m in _framer.frames()]


def reset():
    """Drop any partial frame, e.g. after reconnecting."""
    global _framer
    _framer = HarpFramer()
