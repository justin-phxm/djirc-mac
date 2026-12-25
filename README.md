# djirc-mac

**Use your DJI remote controller as a joystick on macOS.**

The controller that came with your drone has two precision gimbals, a scroll
wheel and a handful of buttons. On Windows people have been flying simulators
with it for years through vJoy. On Linux, through uinput. On macOS, nothing.
This project is the missing macOS half.

The goal is plain: **your DJI controller should work with anything that takes a
gamepad.** FPV simulators, flight sims, emulators, ordinary games. Not one
blessed app, everything.

> **Status.** Reading the controller works today, is verified against real
> hardware, and needs no driver at all. The virtual joystick that makes games
> see it is the current work. Read [The hard half](#the-hard-half) before you
> plan around this.

## Try it now

```bash
git clone https://github.com/andreapianidev/djirc-mac
cd djirc-mac/python
python3 -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python -m djirc monitor
```

Power the controller on, connect it to a USB-C port, approve the macOS
accessory prompt, and the sticks are live:

```
SX  H ....|....#........ +0.42   SX  V .....#....|....... -0.51   ...   231 Hz
```

No kext. No system extension. No disabling SIP. No signed binary from a
stranger. macOS binds the controller with Apple's own CDC driver, and the rest
is 300 lines of Python.

Other commands: `probe` prints one reading plus the measured rate, and
`record -s 30 -o run.csv` dumps a session to CSV.

## Liftoff on macOS

The Python monitor reads the DJI controller, but macOS does not expose that
serial device as a gamepad. The optional `liftoff` command sends the four stick
axes over loopback UDP to [OpenJoystickDriver](https://gitlab.com/xte/openjoystickdriver/OpenJoystickDriver),
which publishes a virtual gamepad that games can read. This path does not need
a separate hardware bridge.

1. Install and open OpenJoystickDriver from its official releases. Complete
   its macOS setup and permissions.
2. In OpenJoystickDriver, switch to **View → All Controls**, then enable
   **Settings → General → Network Controller**. Use `ojd network-controller
   pair` to show the local pairing details. Keep the four-digit code and UDP
   port handy.
3. With the DJI controller powered on and connected, run this from `python/`:

   ```sh
   venv/bin/python -m djirc liftoff --pairing-code 1234 --udp-port PORT
   ```

   Replace `1234` and `PORT` with the current values from OpenJoystickDriver.
   The host defaults to `127.0.0.1`.
4. In Liftoff, open **Settings → Controls** and calibrate the four axes. Map
   right stick horizontal to Roll, right stick vertical to Pitch, left stick
   horizontal to Yaw, and left stick vertical to Throttle. Axis direction can
   be inverted in the game's calibration.

The sender currently forwards the four sticks; it does not map the camera
wheel, DJI buttons, or mode switch. OpenJoystickDriver must be running with
Network Controller enabled while the command runs.

## Hardware

| | |
| --- | --- |
| Verified | **DJI RC-N3**, the controller bundled with the **DJI Neo** Fly More Combo |
| Expected to work | RC-N1 and RC-N2, same protocol family, verification pending |
| Tested on | macOS 26, Apple Silicon |

The drone itself is not involved. The controller talks over USB on its own,
with or without an aircraft linked.

## What we measured

Every number here comes from a capture committed in
[`captures/`](captures/), not from a datasheet. Full detail in
[`docs/PROTOCOL.md`](docs/PROTOCOL.md).

| | |
| --- | --- |
| USB identity | DJI `0x2CA3:0x1020`, product name `C5` |
| Interfaces | 2 DJI vendor specific, plus **2 standard CDC ACM** |
| Serial nodes | two appear, **only the lower numbered one answers** |
| Line settings | 115200 8N1 |
| Update rate | **230 Hz** once simulator mode is enabled |
| Axis range | 364 min, 1024 centre, 1684 max, on all five channels |
| Noise at rest | at most 6 units out of 1320, that is **0.45%** |
| Dead zone required | **none** |

That last row matters more than it looks. Two of the four axes sat at exactly
1024 for twelve thousand consecutive samples, dead still. Most drivers of this
kind add a dead zone out of habit and throw away precisely the fine control
around centre that these gimbals are good at. This one does not.

### Axis map

Little endian 16 bit values in the 38 byte reply:

| Offset | Axis |
| --- | --- |
| 13 | right stick, horizontal |
| 16 | right stick, vertical |
| 19 | left stick, vertical |
| 22 | left stick, horizontal |
| 25 | camera wheel |

This map was **verified, not inherited**. One axis was moved at a time to both
mechanical limits, the recorder split the session into bursts by looking at the
idle gaps rather than by any assumed schedule, and each of the five bursts came
out **100% dominated by exactly one channel**. No cross-talk, no ambiguity.

### On the RC-N3

Every published teardown so far targeted the RC-N1. The RC-N3 turns out to
speak the **identical dialect**: same command set, same offsets, same
364/1024/1684 scale. As far as we can find, that had never been written down,
and neither had the fact that these controllers enumerate natively on macOS
with no driver at all.

## The hard half

Reading the controller was the easy part. Presenting it to macOS as a joystick
that any game can see is the hard part, and it is the open problem.

macOS has no vJoy. Creating a system wide virtual HID device requires
`com.apple.developer.hid.virtual.device`, a restricted entitlement that Apple
grants per developer account. The honest options:

| Approach | Works | Catch |
| --- | --- | --- |
| **DriverKit system extension** | Yes, system wide | Restricted entitlement. Contributors cannot sign their own build, they run a signed release. This is what Karabiner does. |
| **CoreHID `HIDVirtualDevice`** (macOS 15+) | Yes | Same entitlement, nicer API |
| **Hardware bridge** (RP2040, ESP32-S3, Pi gadget mode) | Yes, on every OS | About 20 euro of parts, and a cable in the middle |
| Plain unsigned app, even as root | **No** | Measured, not assumed. See [experiments/virtual-hid](experiments/virtual-hid/) |

That last row was tested rather than assumed: every `IOHIDUserDevice` creation
entry point returns NULL, as a normal user and as root, with a minimal and with
a fully populated property dictionary, and the system log says nothing at all.
The API is still there. The authorisation is what fails.

If you know a fourth option, open an issue. That would be the single most
useful contribution this project could receive.

## Roadmap

- [x] DUML framing, CRC, simulator mode
- [x] Stick axes, verified by isolation
- [x] Port auto detection
- [x] RC-N3 protocol documented
- [x] Buttons and the mode slider, decoded the same measured way
- [ ] RC-N1 and RC-N2 verification on the same bench
- [ ] Virtual gamepad output, so games see it
- [ ] A signed release anyone can install

## Contributing

Useful contributions, roughly in order:

1. **A way out of the entitlement wall.** See the table above.
2. **Captures from other controllers.** `python -m djirc record -s 60` on an
   RC-N1, RC-N2, RC Pro or DJI RC. Attach the CSV to an issue and say which
   model it is.
3. **Verification, not guesses.** The house rule here is that anything in the
   docs has a capture behind it. If you cannot measure it, mark it unverified
   rather than inheriting it from another repository.

## Credits

The DUML framing, the CRC tables and the simulator mode command come from
earlier reverse engineering:

- [Matsemann/mDjiController](https://github.com/Matsemann/mDjiController), Windows and vJoy
- [usatenko/DjiMini2RCasJoystick](https://github.com/usatenko/DjiMini2RCasJoystick), Linux and uinput
- [tomasguti/DjiMini2RCasJoystick](https://github.com/tomasguti/DjiMini2RCasJoystick)

Not affiliated with DJI. DJI, RC-N1, RC-N2, RC-N3 and Neo are trademarks of
their owner.

## License

MIT, see [LICENSE](LICENSE).
