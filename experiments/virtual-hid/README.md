# Can we create a virtual gamepad without Apple's blessing?

This is the question the whole project turns on. macOS has no vJoy. If a plain
program could create a system wide virtual HID gamepad, djirc-mac would ship as
an ordinary open source tool that anyone can build. If it cannot, every user
needs a binary signed with a restricted entitlement that Apple grants per
developer account.

**Answer, measured: it cannot. Not even as root.**

## What was tested

`vhid.c` is the minimal case: build a gamepad report descriptor, call the
private `IOHIDUserDeviceCreate`, send one report, stay alive.

`vhid-all-variants.c` widens it to every creation entry point IOKit exposes,
with both a minimal and a fully populated property dictionary, in case the
rejection was really a malformed descriptor.

```bash
clang -o vhid vhid.c -framework CoreFoundation -framework IOKit
clang -o vhid2 vhid-all-variants.c -framework CoreFoundation -framework IOKit
./vhid2 && sudo ./vhid2
```

## Results

macOS 26, Apple Silicon (M2), September 2026:

| Entry point | Properties | As user | As root |
| --- | --- | --- | --- |
| `IOHIDUserDeviceCreate` | minimal | NULL | NULL |
| `IOHIDUserDeviceCreate` | complete | NULL | NULL |
| `IOHIDUserDeviceCreateWithOptions` (0) | complete | NULL | NULL |
| `IOHIDUserDeviceCreateWithOptions` (1) | complete | NULL | NULL |
| `IOHIDUserDeviceCreateWithProperties` | complete | NULL | NULL |

All five `IOHIDUserDevice*` symbols **are still present** in IOKit, so the API
has not been removed. Adding the manufacturer, serial number, unique ID,
version and location keys changed nothing, so this is not a malformed
descriptor. Running as uid 0 changed nothing either.

The unified log produced no denial message in any of these runs, so the
rejection is silent. Expect no diagnostic to help you here.

## What this rules out, and what it leaves

Ruled out: any design where an unsigned, self built binary creates a system
wide virtual joystick. Root privileges are not a substitute for the
`com.apple.developer.hid.virtual.device` entitlement.

What remains:

1. **A DriverKit system extension** signed with that entitlement, requested from
   Apple per developer account. Users install a signed release. This is the
   Karabiner model.
2. **A hardware bridge.** An RP2040, ESP32-S3 or a Pi in gadget mode reads the
   controller and presents itself as a plain USB HID gamepad. No entitlement, no
   permission dialog, and it works on Windows and Linux too. About 20 euro of
   parts.

If you find a third way, please open an issue. Please also report results from
other macOS versions: this table is one machine on one OS release, and a result
that differs would be worth knowing.
