#!/usr/bin/env python3
"""Download public AgroCare datasets without overwriting existing data."""

import argparse
import subprocess
import sys
from pathlib import Path


DATASETS = {
    "plantvillage": {
        "kind": "git",
        "source": "https://github.com/spMohanty/PlantVillage-Dataset.git",
        "license": "Verify the repository licence before use.",
    },
    "plantdoc": {
        "kind": "git",
        "source": "https://github.com/pratikkayal/PlantDoc-Dataset.git",
        "license": "Verify the repository licence before use.",
    },
    "fieldplant": {
        "kind": "kaggle",
        "source": "bloox2/fieldplant",
        "license": "Requires Kaggle access verification.",
    },
    "ip102": {
        "kind": "git",
        "source": "https://github.com/xpwu95/IP102.git",
        "license": "See the source repository and associated paper.",
    },
}


def run(command, cwd=None):
    print("+", " ".join(str(item) for item in command))
    return subprocess.run(command, cwd=cwd, check=False)


def download_git(name, target, source):
    if (target / ".git").is_dir():
        print(f"{name}: repository already present at {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    result = run(["git", "clone", "--depth", "1", source, str(target)])
    if result.returncode:
        raise RuntimeError(f"Could not clone {name}; git exited with {result.returncode}.")


def download_kaggle(name, target, source):
    target.mkdir(parents=True, exist_ok=True)
    marker = target / ".download_complete"
    if marker.is_file():
        print(f"{name}: Kaggle download marker already present at {target}")
        return
    result = run([sys.executable, "-m", "kaggle", "datasets", "download", "-d", source, "-p", str(target), "--unzip"])
    if result.returncode:
        raise RuntimeError(
            f"Could not download {name}. Configure ~/.kaggle/kaggle.json or "
            "KAGGLE_USERNAME/KAGGLE_KEY; Kaggle terms and dataset access may also apply."
        )
    marker.write_text(f"Kaggle dataset: {source}\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", action="append", choices=list(DATASETS) + ["all"], default=["all"])
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    args = parser.parse_args()

    selected = set(DATASETS) if "all" in args.dataset else set(args.dataset)
    for name in sorted(selected):
        spec = DATASETS[name]
        target = args.data_dir / "raw" / name
        print(f"{name}: source={spec['source']}; licence={spec['license']}")
        try:
            if spec["kind"] == "git":
                download_git(name, target, spec["source"])
            else:
                download_kaggle(name, target, spec["source"])
        except (RuntimeError, FileNotFoundError) as error:
            print(f"{name}: FAILED: {error}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
