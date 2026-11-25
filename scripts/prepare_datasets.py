#!/usr/bin/env python3
"""Prepare a flat class-directory dataset into fixed 70/15/15 splits."""

import argparse
import json
import random
import shutil
from pathlib import Path


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def copy_split(source, output, seed=42):
    rng = random.Random(seed)
    for class_dir in sorted(path for path in source.iterdir() if path.is_dir()):
        images = [path for path in class_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS]
        rng.shuffle(images)
        train_end = int(len(images) * 0.70)
        val_end = int(len(images) * 0.85)
        split_items = {
            "train": images[:train_end],
            "val": images[train_end:val_end],
            "test": images[val_end:],
        }
        for split, items in split_items.items():
            destination = output / split / class_dir.name
            destination.mkdir(parents=True, exist_ok=True)
            for index, source_path in enumerate(items):
                shutil.copy2(source_path, destination / f"{index:06d}{source_path.suffix.lower()}")
    output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "seed": seed,
        "splits": {"train": 0.70, "val": 0.15, "test": 0.15},
        "source": str(source.resolve()),
        "output": str(output.resolve()),
    }
    (output / "split_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/processed/disease"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error("Source directory does not exist.")
    copy_split(args.source, args.output, args.seed)
    print(f"Prepared splits in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
