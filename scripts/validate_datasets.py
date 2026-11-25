#!/usr/bin/env python3
"""Validate image files and report class distributions for a dataset directory."""

import argparse
import json
from collections import Counter
from pathlib import Path

from PIL import Image, UnidentifiedImageError


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def validate(root):
    report = {"root": str(root.resolve()), "valid_images": 0, "invalid_images": [], "class_counts": {}}
    counts = Counter()
    if not root.is_dir():
        report["error"] = "Dataset directory does not exist."
        return report
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                image.load()
                if image.width < 32 or image.height < 32:
                    raise ValueError("Image is smaller than 32x32.")
        except (UnidentifiedImageError, OSError, ValueError) as error:
            report["invalid_images"].append({"path": str(path), "reason": str(error)})
            continue
        report["valid_images"] += 1
        counts[path.parent.name] += 1
    report["class_counts"] = dict(sorted(counts.items()))
    report["class_count"] = len(counts)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate(args.root)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    return 1 if report.get("error") or report["invalid_images"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
