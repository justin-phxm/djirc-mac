"""Send DJI controller state to OpenJoystickDriver's local network receiver."""

import socket
import struct


HELLO_MAGIC = 0xC6
STATE_MAGIC = 0xC5
WIRE_VERSION = 1


def _axis_to_i16(value):
    """Convert a normalised -1..1 axis to the OJD wire representation."""
    value = max(-1.0, min(1.0, float(value)))
    return max(-32768, min(32767, round(value * 32767)))


def hello_packet(pairing_code):
    """Build the version 1 OJD pairing packet."""
    code = str(pairing_code)
    if len(code) != 4 or not code.isascii() or not code.isdigit():
        raise ValueError("OpenJoystickDriver pairing code must be four digits")
    return bytes((HELLO_MAGIC, WIRE_VERSION)) + code.encode("ascii")


def state_packet(sequence, axes):
    """Build one 14-byte gamepad state packet for OpenJoystickDriver."""
    # OJD's Switch-layout order is left X/Y, then right X/Y. Stick Y is
    # positive up on the wire; Liftoff can still invert an axis in calibration.
    return struct.pack(
        "<BBHHhhhh",
        STATE_MAGIC,
        WIRE_VERSION,
        sequence & 0xFFFF,
        0,  # Switch-layout button mask; no DJI buttons are mapped yet.
        _axis_to_i16(axes["left_x"]),
        _axis_to_i16(axes["left_y"]),
        _axis_to_i16(axes["right_x"]),
        _axis_to_i16(axes["right_y"]),
    )


class OpenJoystickDriverSender:
    """Pair with a local OpenJoystickDriver receiver and feed it gamepad state."""

    def __init__(self, host, port, pairing_code):
        self.address = (host, int(port))
        if not 1 <= self.address[1] <= 65535:
            raise ValueError("OpenJoystickDriver UDP port must be between 1 and 65535")
        self._hello = hello_packet(pairing_code)
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sequence = 0

    def pair(self):
        self._socket.sendto(self._hello, self.address)

    def send(self, axes):
        self._socket.sendto(state_packet(self._sequence, axes), self.address)
        self._sequence = (self._sequence + 1) & 0xFFFF

    def close(self):
        self._socket.close()
