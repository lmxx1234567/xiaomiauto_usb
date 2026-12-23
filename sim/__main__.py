"""Run a JSON scenario against local adapters."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .model import Lab


def run(root, steps):
    clip = root / "pattern.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10",
        "-t", "1", "-c:v", "mpeg4", "-threads", "1", str(clip)
    ], check=True)
    lab = Lab(root, clip.read_bytes())
    for step in steps:
        params = dict(step)
        expected = params.pop("expect", {})
        row = lab.step(**params)
        print(json.dumps(row))
        for field, value in expected.items():
            if row[field] != value:
                raise AssertionError(f"Step {row['step']} expected {field}={value}, got {row[field]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--out", type=Path, help="New directory to keep test data")
    args = parser.parse_args()
    steps = json.loads(args.scenario.read_text())
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        run(args.out, steps)
    else:
        with TemporaryDirectory() as path:
            run(Path(path), steps)


if __name__ == "__main__":
    main()
