"""Send DJI controller state to OpenJoystickDriver's local network receiver."""

import socket
import struct
from urllib.parse import parse_qs, urlsplit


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


def state_packet(sequence, axes, version=1):
    """Build a gamepad state packet for OpenJoystickDriver protocol v1 or v2."""
    # OJD's Switch-layout order is left X/Y, then right X/Y. Stick Y is
    # positive up on the wire; Liftoff can still invert an axis in calibration.
    values = (
        sequence & 0xFFFF,
        0,  # Switch-layout button mask; no DJI buttons are mapped yet.
        _axis_to_i16(axes["left_x"]),
        _axis_to_i16(axes["left_y"]),
        _axis_to_i16(axes["right_x"]),
        _axis_to_i16(axes["right_y"]),
    )
    if version == 1:
        return struct.pack("<BBHHhhhh", STATE_MAGIC, 1, *values)
    if version == 2:
        # Trigger, flags, battery, charging and motion fields. The capability
        # byte is zero, so OJD ignores the motion fields and creates its normal
        # Steam/SDL-compatible virtual gamepad.
        return struct.pack("<BBHHhhhhBBBBBffffff", STATE_MAGIC, 2, *values,
                           0, 0, 0, 100, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    raise ValueError("OpenJoystickDriver wire version must be 1 or 2")


class OpenJoystickDriverSender:
    """Pair with a local OpenJoystickDriver receiver and feed it gamepad state."""

    def __init__(self, host, port, pairing_code=None, token=None):
        self.address = (host, int(port))
        if not 1 <= self.address[1] <= 65535:
            raise ValueError("OpenJoystickDriver UDP port must be between 1 and 65535")
        if token is not None:
            if len(token) != 16:
                raise ValueError("OpenJoystickDriver pairing token must be 16 bytes")
            self.version = 2
            self._hello = bytes((HELLO_MAGIC, 2)) + token + b"\x00"
        else:
            self.version = 1
            self._hello = hello_packet(pairing_code)
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sequence = 0

    @classmethod
    def from_pairing_link(cls, link):
        """Create a sender from an OpenJoystickDriver v2 pairing URI."""
        parsed = urlsplit(link.strip())
        if parsed.scheme != "openjoystickdriver" or parsed.netloc != "pair":
            raise ValueError("expected an openjoystickdriver://pair pairing link")
        query = parse_qs(parsed.query, strict_parsing=True)
        try:
            if query.get("v") != ["2"]:
                raise ValueError("this pairing link must use protocol version 2")
            host = query["host"][0]
            port = int(query["port"][0])
            token = bytes.fromhex(query["token"][0])
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("pairing link is missing its host, port, or token") from exc
        return cls(host, port, token=token)

    def pair(self):
        self._socket.sendto(self._hello, self.address)
        if self.version == 2:
            self._socket.settimeout(2.0)
            try:
                reply, _ = self._socket.recvfrom(64)
            except socket.timeout as exc:
                raise RuntimeError(
                    "OpenJoystickDriver did not answer; check that Network Controller is enabled"
                ) from exc
            finally:
                self._socket.settimeout(None)
            if reply != bytes((0xC7, 2, 1)):
                raise RuntimeError("OpenJoystickDriver rejected the pairing link")

    def send(self, axes):
        self._socket.sendto(state_packet(self._sequence, axes, self.version), self.address)
        self._sequence = (self._sequence + 1) & 0xFFFF

    def close(self):
        self._socket.close()
