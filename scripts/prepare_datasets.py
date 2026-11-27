#!/usr/bin/env python3
"""Validate, de-duplicate and split a class-folder image dataset."""

import argparse
import hashlib
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, UnidentifiedImageError


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SPLITS = ("train", "validation", "test")


def _class_root(source):
    for candidate in (source / "raw" / "color", source / "color"):
        if candidate.is_dir():
            return candidate
    return source


def _find_leaf_map(source):
    candidates = (
        source / "leaf-map.json",
        source / "leaf_grouping" / "leaf-map.json",
        source.parent / "leaf-map.json",
        source.parent / "leaf_grouping" / "leaf-map.json",
    )
    return next((path for path in candidates if path.is_file()), None)


def _load_leaf_map(path):
    if path is None:
        return {}
    try:
        leaf_map = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"Could not read PlantVillage leaf-group metadata: {path}") from error
    if not isinstance(leaf_map, dict) or any(
        not isinstance(key, str)
        or not isinstance(value, list)
        or any(not isinstance(item, str) for item in value)
        for key, value in leaf_map.items()
    ):
        raise ValueError(f"PlantVillage leaf-group metadata has an invalid format: {path}")
    return leaf_map


def _leaf_group(path, class_name, leaf_map):
    identifier = path.stem
    if "___" in identifier:
        identifier = identifier.split("___")[-1]
    identifier = identifier.split("copy", 1)[0].strip()
    lookup_key = identifier.casefold()
    suggestions = leaf_map.get(lookup_key, [])
    if len(suggestions) == 1 and class_name in suggestions[0]:
        return suggestions[0], True
    for suggestion in suggestions:
        if class_name in suggestion:
            return suggestion, True
    return f"fallback:{class_name}:{lookup_key}", False


def _readable_image(path):
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image.load()
            return image.width >= 32 and image.height >= 32
    except (UnidentifiedImageError, OSError, ValueError):
        return False


def _validated_files(source, leaf_map):
    class_root = _class_root(source)
    if not class_root.is_dir():
        raise ValueError(f"Image class directory does not exist: {class_root}")

    seen_hashes = set()
    valid = {}
    invalid = []
    duplicate_count = 0
    for class_dir in sorted(path for path in class_root.iterdir() if path.is_dir()):
        class_files = []
        for path in sorted(class_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            if not _readable_image(path):
                invalid.append(str(path.relative_to(source)))
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in seen_hashes:
                duplicate_count += 1
                continue
            seen_hashes.add(digest)
            group, mapped = _leaf_group(path, class_dir.name, leaf_map)
            class_files.append((path, digest, group, mapped))
        if class_files:
            valid[class_dir.name] = class_files
    return valid, invalid, duplicate_count, class_root


def prepare(source, output, seed=42, validation_fraction=0.15, test_fraction=0.15):
    if validation_fraction <= 0 or test_fraction <= 0 or validation_fraction + test_fraction >= 1:
        raise ValueError("Validation and test fractions must be positive and sum to less than one.")
    if not source.is_dir():
        raise ValueError(f"Source directory does not exist: {source}")
    if any((output / split).exists() for split in SPLITS):
        raise FileExistsError(
            f"At least one split already exists under {output}; move it or choose a new output directory."
        )

    leaf_map_path = _find_leaf_map(source)
    leaf_map = _load_leaf_map(leaf_map_path)
    classes, invalid, duplicate_count, class_root = _validated_files(source, leaf_map)
    if not classes:
        raise ValueError(f"No readable class-folder images found under {class_root}")
    too_small = [
        name
        for name, items in classes.items()
        if len({item[2] for item in items}) < 3
    ]
    if too_small:
        raise ValueError(
            "Each class needs at least 3 distinct leaf groups for leakage-safe splits: "
            + ", ".join(too_small)
        )

    rng = random.Random(seed)
    split_counts = {split: Counter() for split in SPLITS}
    split_hashes = {split: [] for split in SPLITS}
    split_groups = {split: set() for split in SPLITS}
    mapped_group_count = 0
    fallback_group_count = 0
    for class_name, items in classes.items():
        groups = defaultdict(list)
        for item in items:
            groups[item[2]].append(item)
            if item[3]:
                mapped_group_count += 1
            else:
                fallback_group_count += 1

        group_items = list(groups.items())
        rng.shuffle(group_items)
        group_items.sort(key=lambda pair: len(pair[1]), reverse=True)
        targets = {
            "train": len(items) * (1 - validation_fraction - test_fraction),
            "validation": len(items) * validation_fraction,
            "test": len(items) * test_fraction,
        }
        assigned = {split: [] for split in SPLITS}
        assigned_counts = {split: 0 for split in SPLITS}
        for index, (group, group_images) in enumerate(group_items):
            if index < len(SPLITS):
                split = SPLITS[index]
            else:
                def split_error(candidate):
                    error = 0.0
                    for split_name in SPLITS:
                        count = assigned_counts[split_name]
                        if split_name == candidate:
                            count += len(group_images)
                        error += ((count - targets[split_name]) / targets[split_name]) ** 2
                    return error

                split = min(SPLITS, key=split_error)
            assigned[split].append((group, group_images))
            assigned_counts[split] += len(group_images)

        for split, split_items in assigned.items():
            for group, group_images in split_items:
                split_groups[split].add(group)
                for path, digest, _group, _mapped in group_images:
                    destination = output / split / class_name / f"{digest[:16]}{path.suffix.lower()}"
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, destination)
                    split_counts[split][class_name] += 1
                    split_hashes[split].append(digest)

    split_hash_sets = {split: set(hashes) for split, hashes in split_hashes.items()}
    split_pairs = (("train", "validation"), ("train", "test"), ("validation", "test"))
    if any(split_hash_sets[left] & split_hash_sets[right] for left, right in split_pairs):
        raise RuntimeError("Duplicate images were detected across data splits.")
    overlapping_leaf_groups = sum(
        len(split_groups[left] & split_groups[right]) for left, right in split_pairs
    )
    if overlapping_leaf_groups:
        raise RuntimeError("Leaf groups were detected across data splits.")

    manifest = {
        "seed": seed,
        "source": str(source.resolve()),
        "class_root": str(class_root.resolve()),
        "output": str(output.resolve()),
        "fractions": {
            "train": 1 - validation_fraction - test_fraction,
            "validation": validation_fraction,
            "test": test_fraction,
        },
        "class_counts": {
            split: dict(sorted(counts.items())) for split, counts in split_counts.items()
        },
        "leaf_grouping_source": str(leaf_map_path.resolve()) if leaf_map_path else None,
        "mapped_leaf_group_images": mapped_group_count,
        "fallback_leaf_group_images": fallback_group_count,
        "leaf_group_counts": {split: len(groups) for split, groups in split_groups.items()},
        "overlapping_leaf_groups_across_splits": overlapping_leaf_groups,
        "image_counts": {split: len(hashes) for split, hashes in split_hashes.items()},
        "invalid_images_excluded": invalid,
        "duplicate_images_excluded": duplicate_count,
        "duplicate_hashes_across_splits": 0,
    }
    manifest_path = output / "split_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main():
    project_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "source",
        nargs="?",
        type=Path,
        default=project_dir / "datasets" / "plantvillage" / "raw",
        help="Raw dataset root; PlantVillage raw/color is selected automatically.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=project_dir / "datasets" / "plantvillage",
        help="Output root containing train, validation and test directories.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--validation-fraction", type=float, default=0.15)
    parser.add_argument("--test-fraction", type=float, default=0.15)
    args = parser.parse_args()
    try:
        manifest = prepare(
            args.source,
            args.output,
            args.seed,
            args.validation_fraction,
            args.test_fraction,
        )
    except (FileExistsError, OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({
        "output": manifest["output"],
        "classes": len(manifest["class_counts"]["train"]),
        "images": manifest["image_counts"],
        "invalid_images_excluded": len(manifest["invalid_images_excluded"]),
        "duplicate_images_excluded": manifest["duplicate_images_excluded"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
