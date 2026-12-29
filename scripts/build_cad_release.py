#!/usr/bin/env python3
"""Build a distributable, validated CM4 IO V2.3 bench-model ZIP."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import cadquery as cq

ROOT = Path(__file__).resolve().parents[1]
ENCLOSURE = ROOT / "hardware/enclosure"
DESIGN = ENCLOSURE / "v23"
MODELS = {f"cm4_io_v23_{suffix}" for suffix in (
    "tray", "lid", "insert_coupon", "corner_tray_coupon", "corner_lid_coupon"
)}


def run(script, out, *args, log=None):
    result = subprocess.run([sys.executable, str(script), str(out), *args],
                            env=os.environ | {"QT_QPA_PLATFORM": "offscreen"},
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, end="", flush=True)
    result.check_returncode()
    if log:
        (out / log).write_text(result.stdout)


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out, tag):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?", tag):
        raise ValueError("invalid release tag")
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    artifact = out / f"xiaomiauto-usb-cm4-io-v23-{tag}.zip"
    if artifact.exists():
        raise FileExistsError(artifact)
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp) / "cm4-io-v23"
        exports = stage / "exports"
        exports.mkdir(parents=True)
        run(DESIGN / "enclosure_v23.py", exports, "--board-insert-hole", "4.2")
        run(DESIGN / "make_corner_coupon.py", exports)
        run(ENCLOSURE / "validate_exports.py", exports, log="mesh_validation.txt")
        run(ENCLOSURE / "generate_3mf.py", exports)
        run(DESIGN / "check_print_package.py", exports, log="3mf_validation.txt")
        metrics = json.loads((exports / "metrics.json").read_text())
        assert set(metrics) == MODELS
        for name, expected in metrics.items():
            solid = cq.importers.importStep(str(exports / (name + ".step"))).val()
            assert solid.isValid() and len(solid.Solids()) == 1, name
            bb = solid.BoundingBox()
            assert all(math.isclose(a, b, abs_tol=.12) for a, b in zip(
                [bb.xlen, bb.ylen, bb.zlen], expected["bbox_mm"])), name
            assert math.isclose(solid.Volume(), expected["volume_mm3"], abs_tol=.15), name
            for ext in (".step", ".stl", ".3mf"):
                assert (exports / (name + ext)).stat().st_size > 0
        (exports / "step_validation.txt").write_text(
            "All five STEP models reopened as valid single solids and matched dimensions and volume.\n")
        for name in ("README_CN.md", "BOM_CN.md", "CORNER_POST_CN.md", "STRUCTURAL_V23_CN.md",
                     "enclosure_v23.py", "make_corner_coupon.py", "check_print_package.py",
                     "check_vendor_fit_v23.py", "pcb_mount_screen.py", "corner_post_screen.py",
                     "structural_v23_screen.py", "corner_post_results.json", "structural_v23_results.json"):
            shutil.copyfile(DESIGN / name, stage / name)
        for name in ("requirements.txt", "generate_3mf.py", "validate_exports.py"):
            shutil.copyfile(ENCLOSURE / name, stage / name)
        shutil.copyfile(ROOT / "LICENSE", stage / "LICENSE")
        # Historical reference logs are original project records, not the new run.
        evidence = stage / "evidence"
        evidence.mkdir()
        for name in ("3mf_validation.txt", "layout.json", "layout_validation.txt",
                     "mesh_validation.txt", "metrics.json", "vendor_clearance.txt", "SHA256SUMS"):
            shutil.copyfile(DESIGN / "evidence" / name, evidence / name)
        commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        (stage / "RELEASE_NOTES.txt").write_text(
            f"Tag: {tag}\nSource commit: {commit}\n"
            "V2.3 indoor engineering tray; not vehicle-qualified.\n"
            "Use BOM_CN.md for procurement; the current tray requires four 0.6 mm lower shims.\n"
            "Five models: STL / STEP / geometry-only 3MF. No G-code or slicer profiles.\n"
            "exports/ contains this build's CAD and validation logs; evidence/ contains historical reference records.\n"
            "No vendor STEP models, footage, credentials or proprietary recordings are bundled.\n"
            "License: MIT; keep the copyright and permission notices.\n")
        (stage / "BUILD_ENV.txt").write_text(
            sys.version + "\n" + subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True)
            + subprocess.check_output(["openscad", "--version"], text=True, stderr=subprocess.STDOUT))
        files = sorted(p for p in stage.rglob("*") if p.is_file())
        (stage / "SHA256SUMS").write_text("".join(
            f"{checksum(p)}  {p.relative_to(stage).as_posix()}\n" for p in files))
        candidate = Path(temp) / artifact.name
        with zipfile.ZipFile(candidate, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(stage).as_posix())
        with zipfile.ZipFile(candidate) as z:
            assert z.testzip() is None
            assert z.read("LICENSE") == (ROOT / "LICENSE").read_bytes()
            assert all(f"exports/{name}{ext}" in z.namelist()
                       for name in MODELS for ext in (".step", ".stl", ".3mf"))
        with artifact.open("xb") as target, candidate.open("rb") as source:
            shutil.copyfileobj(source, target)
    return artifact


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()
    print(build(args.out, args.tag))
