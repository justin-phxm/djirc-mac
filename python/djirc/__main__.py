"""Command line tools: python -m djirc {monitor,probe,buttons,liftoff,record}"""
import argparse
import csv
import getpass
import sys
import time

from .controller import AXES, Controller, ControllerNotFound, normalise
from .duml import read_frame
from .ojd import OpenJoystickDriverSender

LABELS = [("left_x", "SX  H"), ("left_y", "SX  V"),
          ("right_x", "DX  H"), ("right_y", "DX  V"), ("wheel", "ROT")]


def bar(v, width=21):
    mid = width // 2
    cells = ["."] * width
    cells[mid] = "|"
    cells[max(0, min(width - 1, int(round(mid + v * mid))))] = "#"
    return "".join(cells)


def cmd_monitor(rc, args):
    print("Ctrl+C per uscire\n")
    n, t0 = 0, time.time()
    for axes in rc.stream():
        n += 1
        if n % 8:                      # non serve ridisegnare a 230 Hz
            continue
        line = "  ".join(f"{lbl} {bar(normalise(axes[k]))}{normalise(axes[k]):+6.2f}"
                         for k, lbl in LABELS)
        sys.stdout.write(f"\r{line}   {n / (time.time() - t0):5.0f} Hz")
        sys.stdout.flush()


def cmd_probe(rc, args):
    print(f"porta: {rc.port_name}")
    axes = rc.read_axes(timeout=2.0)
    if axes is None:
        print("nessun frame valido"); return 1
    for k, lbl in LABELS:
        print(f"  {lbl:6} raw {axes[k]:5d}   {normalise(axes[k]):+6.3f}")
    print("\nfrequenza su 3 secondi...")
    n, t0 = 0, time.time()
    while time.time() - t0 < 3:
        if rc.read_axes() is not None:
            n += 1
    print(f"  {n / 3:.0f} Hz")
    return 0


def cmd_record(rc, args):
    print(f"registro {args.seconds}s su {args.out} ...")
    rows, t0 = [], time.time()
    while time.time() - t0 < args.seconds:
        axes = rc.read_axes()
        if axes is not None:
            rows.append([round(time.time() - t0, 4)] + [axes[k] for k in AXES])
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t"] + list(AXES))
        w.writerows(rows)
    print(f"{len(rows)} campioni, {len(rows) / args.seconds:.0f} Hz")
    return 0


def cmd_buttons(rc, args):
    print("premi i comandi, Ctrl+C per uscire\n")
    last = None
    while True:
        b = rc.read_buttons()
        if b is None:
            continue
        state = (tuple(b["buttons"]), b["mode_raw"])
        if state != last:
            names = ", ".join(b["buttons"]) or "-"
            print(f"  pulsanti: {names:22} (raw {b['raw']:#04x})   "
                  f"selettore: {b['mode']} ({b['mode_raw']:#04x})")
            last = state


def cmd_liftoff(rc, args):
    """Feed stick state to OpenJoystickDriver for games such as Liftoff."""
    if args.pairing_link_prompt:
        link = getpass.getpass("Paste OpenJoystickDriver pairing link (hidden): ")
        sender = OpenJoystickDriverSender.from_pairing_link(link)
    elif args.pairing_link:
        sender = OpenJoystickDriverSender.from_pairing_link(args.pairing_link)
    else:
        sender = OpenJoystickDriverSender(args.host, args.udp_port, args.pairing_code)
    try:
        sender.pair()
        print("Paired request sent to OpenJoystickDriver; feeding DJI sticks. Ctrl+C to stop.")
        for raw_axes in rc.stream():
            axes = {name: normalise(value) for name, value in raw_axes.items()}
            sender.send(axes)
    finally:
        sender.close()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="djirc")
    ap.add_argument("-p", "--port", help="porta seriale (default: cercala)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("monitor", help="assi in tempo reale")
    sub.add_parser("probe", help="una lettura e la frequenza")
    sub.add_parser("buttons", help="pulsanti e selettore in tempo reale")
    lf = sub.add_parser("liftoff", help="feed sticks into an OpenJoystickDriver gamepad")
    pairing = lf.add_mutually_exclusive_group(required=True)
    pairing.add_argument("--pairing-code",
                         help="four-digit code for OpenJoystickDriver protocol v1")
    pairing.add_argument("--pairing-link",
                         help="OpenJoystickDriver protocol v2 pairing URI")
    pairing.add_argument("--pairing-link-prompt", action="store_true",
                         help="prompt for the v2 pairing URI without echoing it")
    lf.add_argument("--host", default="127.0.0.1",
                    help="OpenJoystickDriver host for protocol v1 (default: this Mac)")
    lf.add_argument("--udp-port", type=int,
                    help="OpenJoystickDriver UDP port for protocol v1")
    r = sub.add_parser("record", help="registra su CSV")
    r.add_argument("-s", "--seconds", type=float, default=30.0)
    r.add_argument("-o", "--out", default="capture.csv")
    args = ap.parse_args(argv)
    if args.cmd == "liftoff" and args.pairing_code and args.udp_port is None:
        ap.error("--udp-port is required with --pairing-code")
    if args.cmd == "liftoff" and not args.pairing_code and args.udp_port is not None:
        ap.error("--udp-port is included in the pairing link; omit it with --pairing-link")

    try:
        rc = Controller(args.port).open() if args.port else Controller.find()
    except ControllerNotFound as e:
        print(e); return 1
    try:
        return {"monitor": cmd_monitor, "probe": cmd_probe,
                "buttons": cmd_buttons, "liftoff": cmd_liftoff,
                "record": cmd_record}[args.cmd](rc, args) or 0
    except KeyboardInterrupt:
        print()
        return 0
    finally:
        rc.close()


if __name__ == "__main__":
    sys.exit(main())
