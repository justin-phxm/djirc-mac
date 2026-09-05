# Can we create a virtual gamepad without Apple's blessing?

This is the question the whole project turns on. macOS has no vJoy. If a plain
program can create a system wide virtual HID gamepad, djirc-mac can ship as an
ordinary open source tool. If it cannot, every user needs a binary signed with a
restricted entitlement that Apple grants per developer account.

`vhid.c` is the smallest possible test: build a gamepad report descriptor, call
the private `IOHIDUserDeviceCreate`, send one report, stay alive so you can look
for the device.

```bash
clang -o vhid vhid.c -framework CoreFoundation -framework IOKit
./vhid                 # as yourself
sudo ./vhid            # as root
```

While it runs, in another terminal:

```bash
hidutil list | grep -i djirc
```

## Results so far

| Environment | Result |
| --- | --- |
| macOS 26, Apple Silicon, normal user | `IOHIDUserDeviceCreate` returns **NULL** |
| macOS 26, Apple Silicon, root | not yet tested |

The five `IOHIDUserDevice*` symbols are all present in IOKit on macOS 26, so
the API still exists. It is the authorisation that fails, not the function.

If you run this, please open an issue with your macOS version, your chip, and
whether it worked as root. A confirmed root path would remove the entitlement
wall for everyone.
