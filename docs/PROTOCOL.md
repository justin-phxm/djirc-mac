# DJI RC-N3 serial protocol

Measured on real hardware, macOS 26 (Apple Silicon), 5 September 2026.
Every number below comes from a capture in [`../captures/`](../captures/), not
from a datasheet or from guesswork.

Prior work covered the **RC-N1** only, on Windows and Linux. This document is,
as far as I can tell, the first published confirmation that the **RC-N3 speaks
the same dialect, byte for byte**, and the first record of either controller
enumerating natively on macOS.

## USB identity

With the controller powered on and connected over USB-C:

| Field | Value |
| --- | --- |
| Vendor | DJI, `idVendor` `0x2CA3` |
| Product | `idProduct` `0x1020`, USB product name `C5` |
| Device class | `0xEF` / subclass `0x02` (Miscellaneous, IAD composite) |
| Serial number | `123456789abcdef` (constant, not a real serial) |

The device exposes four interfaces:

| Interface | Class | Purpose |
| --- | --- | --- |
| 0, 1 | `0xFF` subclass `0x43` | DJI vendor specific, used by the DJI apps |
| 2, 3 | `0x02` / `0x0A` | CDC ACM pair, first serial port |
| 4, 5 | `0x02` / `0x0A` | CDC ACM pair, second serial port |

**No third party driver is needed on macOS.** The CDC ACM interfaces are
standard, so Apple's own `AppleUSBACM` driver binds them and creates two
`/dev/cu.usbmodem*` nodes. This differs from Windows, where the DJI Assistant 2
virtual COM driver is required.

macOS asks for approval the first time ("Allow accessory to connect"). Denying it
leaves the device invisible, with no error anywhere.

Powered off, the controller draws current but does not enumerate at all: it
appears nowhere on the USB bus. A controller that produces no accessory prompt is
almost certainly off, not blocked.

## Which port to open

Of the two serial nodes, **only the lower numbered one answers**. The other
opens fine, accepts writes and never replies. In our captures that was
`/dev/cu.usbmodem103` against a silent `/dev/cu.usbmodem105`. Do not hardcode
the number: probe both and keep whichever returns valid DUML frames.

Line settings: **115200 baud, 8N1**, no flow control.

## Framing

Standard DJI DUML. A frame is:

```
0x55  len_lo  len_hi|ver  crc8  src  dst  seq_lo  seq_hi  type  cmd_set  cmd_id  [payload]  crc16_lo  crc16_hi
```

- 10 bit length in `len_lo` plus the low 2 bits of `len_hi`, protocol version in
  the upper bits (`| 0x04` when sending)
- `crc8` covers the first three bytes, seed `0x77`
- `crc16` covers the whole frame up to itself, seed `0x3692` (the P3/P4/Mavic
  generation seed, still current on the RC-N3)

Both lookup tables are in [`../python/djirc/duml.py`](../python/djirc/duml.py).

## Getting stick data

Send, with `src` `0x0A` (the app) and `dst` `0x06` (the remote controller),
command type `0x40`:

| Command | Meaning |
| --- | --- |
| `cmd_set 0x06`, `cmd_id 0x24`, payload `0x01` | enable simulator mode, send once |
| `cmd_set 0x06`, `cmd_id 0x01` | poll the sticks, reply is 38 bytes |
| `cmd_set 0x06`, `cmd_id 0x27` | poll the buttons, reply is 58 bytes |

Without the `0x24` enable, stick updates arrive at a rate far too low to fly
with. With it, polling `0x01` alone sustained **230 Hz** over a 60 second run
(13805 samples). Polling `0x01` and `0x27` together gave about 95 Hz each.

## Stick payload, verified

In the 38 byte reply, each channel is a **little endian 16 bit value at these
offsets**:

| Offset | Channel | Verified by |
| --- | --- | --- |
| 13 | right stick, horizontal | burst 4 |
| 16 | right stick, vertical | burst 3 |
| 19 | left stick, vertical | burst 1 |
| 22 | left stick, horizontal | burst 2 |
| 25 | camera wheel | burst 5 |

Verification method: a 90 second capture in which one axis at a time was moved
to both mechanical limits, with pauses between. The recorder split the run into
bursts by looking at the idle gaps, with no timing assumptions. **Each of the
five bursts was 100% dominated by exactly one channel**, so the assignment
carries no ambiguity and there is no measurable mechanical cross-talk.

Raw data: [`../captures/rc-n3-axis-isolation-90s.csv`](../captures/rc-n3-axis-isolation-90s.csv).

## Range and noise

All five channels, the camera wheel included, span exactly:

```
min 364        centre 1024        max 1684
```

These are the values documented for the RC-N1. The RC-N3 reproduces them
exactly, not approximately.

Noise at rest, measured over 12297 samples with the sticks untouched:

| Offset | Centre | Std dev | Peak to peak |
| --- | --- | --- | --- |
| 13 | 1024 | 0.08 | 4 |
| 16 | 1024 | 0.00 | 0 |
| 19 | 1024 | 0.17 | 6 |
| 22 | 1024 | 0.00 | 0 |

Two channels are perfectly still. The worst case wander is 6 units out of a
1320 unit span, that is 0.45%.

**Do not add a dead zone.** The hardware does not need one, and a dead zone
would throw away the fine control around centre that this controller actually
delivers. Clamp to the 364..1684 window and scale linearly, nothing else.

## Buttons

The 58 byte reply to `cmd_id 0x27` carries the buttons. The RC-N1 work reads a
big endian word at offset 28 and tests `0x1060`, `0x1080`, `0x1004`, `0x1002`,
plus a wheel detent at offset 27. **This part is not yet verified on the RC-N3**
and is deliberately left out of the reader until it is measured the same way the
axes were.

## Credits

The framing, the CRC tables and the simulator mode command come from earlier
reverse engineering by:

- [Matsemann/mDjiController](https://github.com/Matsemann/mDjiController) (Windows, vJoy)
- [usatenko/DjiMini2RCasJoystick](https://github.com/usatenko/DjiMini2RCasJoystick) (Linux, uinput)

What is new here: the RC-N3 confirmation, the macOS enumeration path, the
measured sample rate, the noise floor, and an axis mapping verified by isolation
rather than inherited.
