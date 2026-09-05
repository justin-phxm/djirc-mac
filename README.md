# djirc-mac

Use a **DJI RC-N1 / RC-N2 / RC-N3** remote controller on **macOS**.

Windows has vJoy, Linux has uinput, macOS has had nothing. This repository is
the missing macOS half, built one measured step at a time.

**Status: the reading half works and is verified. The virtual joystick half is
not written yet.** See [Where this stands](#where-this-stands) before you get
your hopes up.

## What already works

```bash
cd python
python3 -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python -m djirc monitor
```

Turn the controller on, plug it into a USB-C port, approve the macOS accessory
prompt, and you get live stick positions:

```
SX  H ....|....#........ +0.42   SX  V .....#....|....... -0.51   ...   231 Hz
```

No driver to install, no kext, no SIP changes, nothing signed. macOS binds the
controller's standard CDC ACM interfaces with Apple's own driver.

`python -m djirc probe` prints one reading and the measured rate,
`python -m djirc record -s 30` writes a CSV.

## What we measured

Full detail, with the capture behind every number, in
[docs/PROTOCOL.md](docs/PROTOCOL.md). The short version:

| | |
| --- | --- |
| USB identity | DJI `0x2CA3:0x1020`, product name `C5` |
| Ports | two CDC ACM nodes, **only the lower numbered one answers** |
| Line | 115200 8N1 |
| Rate | **230 Hz** with simulator mode enabled |
| Axis range | 364 min, 1024 centre, 1684 max, all five channels |
| Noise at rest | at most 6 units out of 1320, that is 0.45% |
| Dead zone needed | **none** |

Axis offsets in the 38 byte reply, little endian 16 bit:

| Offset | Axis |
| --- | --- |
| 13 | right stick horizontal |
| 16 | right stick vertical |
| 19 | left stick vertical |
| 22 | left stick horizontal |
| 25 | camera wheel |

This mapping was **not inherited from the RC-N1 work, it was verified**: one
axis moved at a time to both limits, bursts separated automatically by idle
gaps, each of the five bursts 100% dominated by exactly one channel.

The prior art covered the RC-N1 on Windows and Linux. The **RC-N3 turns out to
speak the identical dialect**, same offsets, same 364/1024/1684 scale, which as
far as we can tell had never been published.

## Where this stands

Reading the controller was the easy half. Presenting it to macOS as a joystick
that games and simulators can see is the hard half, and it is **not done**.

The options, honestly stated:

1. **DriverKit system extension** with `com.apple.developer.hid.virtual.device`.
   The proper answer, and the one Karabiner uses. The catch: that entitlement is
   restricted and has to be granted by Apple per developer account, so anyone
   cloning this repo cannot sign their own build. Users would run a signed
   release.
2. **A hardware bridge** (RP2040, ESP32-S3, Raspberry Pi in gadget mode) that
   reads the controller and presents itself as a plain USB HID gamepad. No
   entitlement, no permission, works on every OS. Costs about 20 euro of parts.
3. **CoreHID `HIDVirtualDevice`** (macOS 15+). Same restricted entitlement as
   option 1, in a nicer API.

There is no fourth option where a plain unsigned app creates a system wide
virtual joystick on current macOS. If you know otherwise, please open an issue,
that would be the most useful contribution this project could receive.

## Buttons

Not decoded yet on the RC-N3. The 58 byte reply to `cmd_id 0x27` carries them,
and the RC-N1 offsets are documented in the protocol notes, but they have not
been verified on this hardware so the reader does not expose them. Measured
beats inherited.

## Credits

Framing, CRC tables and the simulator mode command come from earlier work:

- [Matsemann/mDjiController](https://github.com/Matsemann/mDjiController), Windows and vJoy
- [usatenko/DjiMini2RCasJoystick](https://github.com/usatenko/DjiMini2RCasJoystick), Linux and uinput

## License

MIT. See [LICENSE](LICENSE).
