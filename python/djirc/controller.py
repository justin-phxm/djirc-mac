"""Read stick positions from a DJI RC-N1 / RC-N2 / RC-N3 remote controller.

Everything here is measured, not assumed. See docs/PROTOCOL.md for the captures
each constant comes from.
"""
import glob
import time

import serial

from .duml import build, read_frame

BAUD = 115200

# DUML addressing: 0x0A is the app, 0x06 is the remote controller.
SRC_APP = 0x0A
DST_RC = 0x06
TYPE_REQUEST = 0x40
CMD_SET_RC = 0x06
CMD_ENABLE_SIM = 0x24     # payload 0x01, without it the sticks update far too slowly
CMD_READ_STICKS = 0x01    # 38 byte reply
CMD_READ_BUTTONS = 0x27   # 58 byte reply

STICK_FRAME_LEN = 38
BUTTON_FRAME_LEN = 58

# Verified on an RC-N3 by moving one axis at a time to both limits: each of the
# five bursts was 100% dominated by exactly one channel.
AXES = {
    "right_x": 13,
    "right_y": 16,
    "left_y": 19,
    "left_x": 22,
    "wheel": 25,
}

RAW_MIN, RAW_CENTRE, RAW_MAX = 364, 1024, 1684

# Buttons live in a single byte of the 58 byte frame, one code each. Verified on
# an RC-N3 by pressing one control at a time in a known order, with the groups
# separated automatically by idle gaps.
BUTTON_BYTE = 29
BUTTONS = {
    0x60: "shutter",       # red shutter / record button
    0x04: "photo_video",   # photo / video mode toggle
    0x80: "rth",           # return to home, pressed
    0x01: "rth_held",      # return to home, still held down
    0x02: "fn",            # customisable button
}

# Three position flight mode slider, in its own byte. 0x10 is physically the
# middle position: a slow sweep across the slider produced 0x00, 0x10, 0x20 in
# that order. Which end is Cine and which is Sport is NOT verified.
MODE_BYTE = 28
MODE_POSITIONS = {0x00: "end_a", 0x10: "middle", 0x20: "end_b"}

# Byte 12 bit 0x80 latched once during a four minute session and never cleared.
# Not a button. Purpose unknown, left undecoded on purpose.
UNKNOWN_LATCH_BYTE, UNKNOWN_LATCH_BIT = 12, 0x80


def normalise(raw):
    """Raw 364..1684 to -1.0..+1.0, centre exact.

    No dead zone on purpose: measured noise at rest is at most 6 units out of
    1320, so a dead zone would only throw away real precision.
    """
    v = (raw - RAW_CENTRE) / ((RAW_MAX - RAW_MIN) / 2)
    return max(-1.0, min(1.0, v))


class ControllerNotFound(Exception):
    pass


class Controller:
    """One open connection to a DJI remote controller."""

    def __init__(self, port=None, timeout=0.5):
        self.port_name = port
        self._timeout = timeout
        self._serial = None
        self._seq = 0x34EB

    # -- connection ------------------------------------------------------

    @staticmethod
    def candidate_ports():
        """Serial nodes that could be a DJI controller.

        The controller exposes two CDC ACM ports and only one of them answers,
        so every candidate has to be probed rather than guessed.
        """
        return sorted(glob.glob("/dev/cu.usbmodem*") +
                      glob.glob("/dev/ttyACM*") +
                      glob.glob("/dev/cu.usbserial*"))

    @classmethod
    def find(cls, probe_seconds=1.5):
        """Open the first port that actually answers with stick frames."""
        tried = cls.candidate_ports()
        for name in tried:
            rc = cls(name)
            try:
                rc.open()
                if rc.read_axes(timeout=probe_seconds) is not None:
                    return rc
            except (serial.SerialException, OSError):
                pass
            rc.close()
        raise ControllerNotFound(
            "No DJI controller answered on: " + (", ".join(tried) or "no serial ports at all") +
            "\nCheck that the controller is powered on (off, it only charges and never "
            "enumerates) and that macOS was allowed to connect the accessory."
        )

    def open(self):
        self._serial = serial.Serial(port=self.port_name, baudrate=BAUD,
                                     timeout=self._timeout)
        self.enable_simulator_mode()
        return self

    def close(self):
        if self._serial is not None:
            self._serial.close()
            self._serial = None

    def __enter__(self):
        return self if self._serial else self.open()

    def __exit__(self, *exc):
        self.close()

    # -- protocol --------------------------------------------------------

    def _send(self, cmd_id, payload=b""):
        self._serial.write(build(SRC_APP, DST_RC, TYPE_REQUEST, CMD_SET_RC,
                                 cmd_id, payload, self._seq))
        self._seq = (self._seq + 1) & 0xFFFF

    def enable_simulator_mode(self):
        self._send(CMD_ENABLE_SIM, b"\x01")

    def read_buttons(self, timeout=0.5):
        """Poll the button frame once.

        Returns {"buttons": [names], "raw": int, "mode": name, "mode_raw": int}
        or None if nothing valid arrived. Buttons are momentary and last about
        0.15 s, so poll continuously rather than occasionally.

        Note: the mode slider and the buttons are independent bytes. Earlier
        RC-N1 code read them as one 16 bit word and required the slider to sit
        in the middle before it would report any button at all, which silently
        breaks every button in the outer slider positions.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            self._send(CMD_READ_BUTTONS)
            frame = read_frame(self._serial)
            if frame is None or len(frame) != BUTTON_FRAME_LEN:
                continue
            raw = frame[BUTTON_BYTE]
            mode_raw = frame[MODE_BYTE]
            return {
                "buttons": [BUTTONS[c] for c in BUTTONS if c == raw] if raw else [],
                "raw": raw,
                "mode": MODE_POSITIONS.get(mode_raw, "unknown"),
                "mode_raw": mode_raw,
            }
        return None

    def read_axes(self, timeout=0.5):
        """Poll once. Returns {axis: raw} or None if nothing valid arrived."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            self._send(CMD_READ_STICKS)
            frame = read_frame(self._serial)
            if frame is None or len(frame) != STICK_FRAME_LEN:
                continue
            return {name: int.from_bytes(frame[off:off + 2], "little")
                    for name, off in AXES.items()}
        return None

    def stream(self):
        """Yield {axis: raw} dicts as fast as the controller answers (~230 Hz)."""
        while True:
            axes = self.read_axes()
            if axes is not None:
                yield axes
