"""Generate a reviewable, bench-only ConfigFS plan. No privileged writes.

Only an explicitly created disposable regular file may back the gadget.
The operator must confirm a free UDC, peripheral connector and isolated power.
"""
import argparse
import os
import shlex
from pathlib import Path

from xiaomiauto_usb.identity import GADGET_NAME, PRODUCT_NAME

GADGET = "/sys/kernel/config/usb_gadget/" + GADGET_NAME
# Only a migration guard, never created by the current version.
LEGACY_GADGET = "/sys/kernel/config/usb_gadget/xiaomiauto_bench"

def commands(image, udc, *, fixed_media=False):
    image = Path(image)
    if image.is_symlink():
        raise ValueError("no symlinks")
    image = image.resolve(strict=True)
    if not image.is_file() or image.stat().st_nlink != 1 or image.name != "disposable.img":
        raise ValueError("expected regular disposable.img (not a device or hardlink)")
    if not udc or "/" in udc or udc in (".",".."):
        raise ValueError("invalid UDC")
    q = shlex.quote
    # No autoselection: enumerating a board and checking the UDC are manual.
    # A device already bound to any gadget must not be disrupted.
    return [
        "test -d /sys/class/udc/" + q(udc),
        "test ! -e " + GADGET,
        "test ! -e " + LEGACY_GADGET,
        "for f in /sys/kernel/config/usb_gadget/*/UDC; do [ ! -f \"$f\" ] || [ \"$(cat \"$f\")\" != " + q(udc) + " ] || exit 1; done",
        "mkdir " + GADGET,
        "cd " + GADGET,
        # Lab-only IDs: not a production allocation or spoof of the original drive.
        "printf 0x1d6b > idVendor",
        "printf 0x0104 > idProduct",
        "mkdir -p strings/0x409 configs/c.1/strings/0x409",
        "printf %s " + q(PRODUCT_NAME) + " > strings/0x409/product",
        "printf bench-only > strings/0x409/serialnumber",
        "printf test > configs/c.1/strings/0x409/configuration",
        "mkdir functions/mass_storage.0",
        "printf 0 > functions/mass_storage.0/lun.0/ro",
        f"printf {0 if fixed_media else 1} > functions/mass_storage.0/lun.0/removable",
        "printf 0 > functions/mass_storage.0/lun.0/nofua",
        "printf %s " + q(str(image)) + " > functions/mass_storage.0/lun.0/file",
        "ln -s functions/mass_storage.0 configs/c.1/",
        "printf %s " + q(udc) + " > UDC",
    ]

def teardown_commands(image,udc, *, fixed_media=False):
    # Same strict image and UDC validation, even for teardown.
    commands(image,udc,fixed_media=fixed_media)
    q=shlex.quote
    image=Path(image).resolve(strict=True)
    return [
        "cd "+GADGET,
        "test \"$(cat UDC)\" = "+q(udc),
        "test \"$(cat strings/0x409/serialnumber)\" = bench-only",
        "test \"$(cat strings/0x409/product)\" = "+q(PRODUCT_NAME),
        f'test "$(cat functions/mass_storage.0/lun.0/removable)" = {0 if fixed_media else 1}',
        "test \"$(cat functions/mass_storage.0/lun.0/file)\" = "+q(str(image))+
        ("" if fixed_media else " || test -z \"$(cat functions/mass_storage.0/lun.0/file)\""),
        "printf '\\n' > UDC",
        "rm configs/c.1/mass_storage.0",
        "rmdir functions/mass_storage.0",
        "rmdir configs/c.1/strings/0x409 configs/c.1",
        "rmdir strings/0x409",
        "cd ..",
        "rmdir "+GADGET,
    ]


def main():
    p=argparse.ArgumentParser()
    p.add_argument("image",type=Path)
    p.add_argument("udc")
    p.add_argument("--fixed-media",action="store_true",help="explicit fixed logical medium experiment (same flag for setup and teardown)")
    p.add_argument("--teardown-after-host-eject",action="store_true",help="generate teardown only after safe host flush and release (eject if supported)")
    a=p.parse_args()
    if a.image.is_symlink():
        p.error("no symlinks")
    print("#!/bin/sh\nset -eu")
    generate=teardown_commands if a.teardown_after_host_eject else commands
    print("\n".join(generate(a.image,a.udc,fixed_media=a.fixed_media)))
    print("# Teardown only after safe host flush and release; never force eject.")
    print("# Never detach an active recording host.")

if __name__ == "__main__":
    main()
