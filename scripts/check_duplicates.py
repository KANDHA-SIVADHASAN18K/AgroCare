#!/usr/bin/env python3
"""Report exact and perceptual duplicate hashes for a dataset directory."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps


def phash(image, size=8):
    gray = ImageOps.fit(image.convert("L"), (size + 1, size), method=Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    rows = [pixels[index:index + size + 1] for index in range(0, len(pixels), size + 1)]
    differences = []
    for row in rows:
        differences.extend(a > b for a, b in zip(row, row[1:]))
    return sum(bit << index for index, bit in enumerate(differences))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    exact = defaultdict(list)
    near = defaultdict(list)
    for path in sorted(args.root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            exact[digest].append(str(path))
            with Image.open(path) as image:
                near[phash(image)].append(str(path))
        except Exception:
            continue
    report = {
        "exact_duplicates": [paths for paths in exact.values() if len(paths) > 1],
        "near_duplicates": [paths for paths in near.values() if len(paths) > 1],
    }
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
