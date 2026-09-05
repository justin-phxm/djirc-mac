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

## Buttons and the mode slider

The 58 byte reply to `cmd_id 0x27` carries them, and unlike the axes they are
**not packed as a 16 bit word**. Two independent bytes:

### Byte 29, buttons

One code per control, momentary, held for roughly 0.15 s:

| Code | Control |
| --- | --- |
| `0x60` | shutter / record, the red button |
| `0x04` | photo / video toggle |
| `0x80` | return to home, on press |
| `0x01` | return to home, while still held |
| `0x02` | customisable button |

**Return to home emits two codes, not one.** Every press produced `0x80` for
0.10 to 0.20 s followed by `0x01` for 0.47 to 0.73 s, five times in a row with
the same structure. Treat `0x01` as the held state of the same physical button,
not as a separate control.

Verified by pressing one control at a time in a known order, with the groups
separated automatically by idle gaps. Raw data:
[`../captures/rc-n3-buttons-labelled.csv`](../captures/rc-n3-buttons-labelled.csv).

Because a press lasts about 0.15 s, poll this frame continuously. Checking it
a few times a second will miss presses.

### Byte 28, flight mode slider

Three positions: `0x00`, `0x10`, `0x20`. A slow sweep across the slider produced
them in that order, so **`0x10` is physically the middle position**. Which end
is Cine and which is Sport is not verified and is deliberately not claimed here.

### A bug in the existing RC-N1 code

Earlier implementations read bytes 28 and 29 as a single big endian word and
test masks `0x1060`, `0x1080`, `0x1004`, `0x1002`. Every one of those masks
requires the high byte to be `0x10`, which is **the middle slider position**.

Our captures show `0x60` and `0x80` firing with byte 28 at `0x00`. So with that
code, moving the flight mode slider away from centre silently kills every
button. Keep the two bytes separate.

### Not decoded

- **Byte 12, bit `0x80`.** Latched once during a four minute session and never
  cleared, through several minutes of further input. It is a state, not a
  button. Purpose unknown.
- **Bytes 14 to 25.** Five 16 bit values sitting around 1900 to 2100 that
  jitter continuously even with the sticks untouched. Most likely raw
  uncalibrated gimbal readings, since the calibrated values in the 38 byte frame
  are rock steady at the same moment. Not needed for anything so far.
- Bytes 6 and 7 are the sequence number, 56 and 57 are the CRC16.

### RC-N3 hardware note

**The camera wheel does not click.** It is an axis only, with no button under
it, so there is no code to look for.

## Credits

The framing, the CRC tables and the simulator mode command come from earlier
reverse engineering by:

- [Matsemann/mDjiController](https://github.com/Matsemann/mDjiController) (Windows, vJoy)
- [usatenko/DjiMini2RCasJoystick](https://github.com/usatenko/DjiMini2RCasJoystick) (Linux, uinput)

What is new here: the RC-N3 confirmation, the macOS enumeration path, the
measured sample rate, the noise floor, and an axis mapping verified by isolation
rather than inherited.
