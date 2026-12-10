"""Bounded PhotoCraft adapter. Requires the upstream photocraft-cli installed locally.
No shell execution, arbitrary engine commands, or user-controlled filesystem paths.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import tempfile

MAX_BYTES = 6 * 1024 * 1024
OPERATIONS = {
    "invert": ["--cmd", "image.adjustments.invert"],
}

def execute(source, destination, operation):
    if operation not in OPERATIONS:
        raise ValueError("unsupported operation")
    source = pathlib.Path(source).resolve(strict=True)
    destination = pathlib.Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError("destination must be new")
    if source.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".psd"}:
        raise ValueError("unsupported input format")
    if destination.suffix.lower() != ".png" or not source.is_file():
        raise ValueError("invalid file")
    if not 0 < source.stat().st_size <= MAX_BYTES:
        raise ValueError("invalid input size")
    binary = shutil.which("photocraft-cli")
    if not binary:
        raise RuntimeError("PhotoCraft CLI is not installed")
    with tempfile.TemporaryDirectory(prefix="craft-photo-") as tmp:
        root = pathlib.Path(tmp)
        inp = root / ("input" + source.suffix.lower())
        out = root / "output.png"
        shutil.copyfile(source, inp)
        argv = [binary, "run", str(inp), *OPERATIONS[operation], "--out", str(out)]
        subprocess.run(argv, cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60, check=True)
        if not out.is_file() or out.is_symlink() or not 8 <= out.stat().st_size <= 20 * 1024 * 1024:
            raise RuntimeError("invalid output")
        with out.open("rb") as file:
            if file.read(8) != bytes.fromhex("89504e470d0a1a0a"):
                raise RuntimeError("output is not PNG")
        with destination.open("xb") as target, out.open("rb") as result:
            shutil.copyfileobj(result, target)
    return destination

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=sorted(OPERATIONS))
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    execute(args.source, args.destination, args.operation)
