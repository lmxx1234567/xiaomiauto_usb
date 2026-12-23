"""Read-only enumeration of the unique dummy_hcd mass-storage gadget."""
import json
from pathlib import Path

from .host_benchmark import usb_identity


def probe():
    found=[]
    for block in Path("/sys/class/block").iterdir():
        if (block/"partition").exists() or not block.is_dir():
            continue
        try:
            info=usb_identity(block)
        except (ValueError,OSError):
            continue
        if not any("dummy_hcd" in part for part in info["usb_path"].parts):
            continue
        found.append({"block_name":block.name,"speed_mbps":info["speed_mbps"]})
    if len(found)>1:
        raise RuntimeError("ambiguous virtual USB block device")
    return found[0] if found else None


if __name__=="__main__":
    print(json.dumps(probe()))
