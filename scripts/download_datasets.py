#!/usr/bin/env python3
"""Download public AgroCare datasets without overwriting existing data."""

import argparse
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


DATASETS = {
    "plantvillage": {
        "kind": "git",
        "source": "https://github.com/spMohanty/PlantVillage-Dataset.git",
        "license": "No explicit licence file found in the source repository; see its README and citation.",
    },
    "plantdoc": {
        "kind": "git",
        "source": "https://github.com/pratikkayal/PlantDoc-Dataset.git",
        "license": "CC-BY-4.0 in the source repository; verify third-party image rights.",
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


def _git_status(target):
    return subprocess.run(
        ["git", "-C", str(target), "status", "--short"],
        check=False,
        capture_output=True,
        text=True,
    )


def _git_remote_matches(target, source):
    remote = subprocess.run(
        ["git", "-C", str(target), "config", "--get", "remote.origin.url"],
        check=False,
        capture_output=True,
        text=True,
    )
    return (
        remote.returncode == 0
        and remote.stdout.strip().removesuffix(".git").casefold()
        == source.removesuffix(".git").casefold()
    )


def _has_dataset_payload(name, target):
    if name != "plantvillage":
        return True
    color_dir = target / "raw" / "color"
    image_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    return color_dir.is_dir() and any(
        path.is_file() and path.suffix.lower() in image_extensions
        for path in color_dir.rglob("*")
    )


def _remove_readonly(function, path, _error):
    os.chmod(path, stat.S_IWRITE)
    function(path)


def _remove_directory(path):
    shutil.rmtree(path, onerror=_remove_readonly)


def download_git(name, target, source):
    if (target / ".dataset_download_complete").is_file():
        print(f"{name}: dataset already present at {target}; not downloading again")
        return
    if (target / ".git").is_dir():
        if not _git_remote_matches(target, source):
            raise RuntimeError(f"Existing Git checkout at {target} has a different origin.")
        status = _git_status(target)
        if status.returncode != 0:
            raise RuntimeError(f"Could not inspect existing Git checkout at {target}.")
        changes = status.stdout.splitlines()
        if not changes and _has_dataset_payload(name, target):
            (target / ".dataset_download_complete").write_text(
                f"Source: {source}\n",
                encoding="utf-8",
            )
            print(f"{name}: dataset already present at {target}; not downloading again")
            return
        if not all(change[:2] in {" D", "D "} for change in changes):
            raise RuntimeError(
                f"Existing Git checkout at {target} has local changes; inspect it before retrying."
            )
        print(f"{name}: removing an incomplete checkout before retrying.")
        _remove_directory(target)
    if target.exists() and any(target.iterdir()):
        raise RuntimeError(
            f"{target} already contains files but is not a Git checkout; "
            "move or inspect it before retrying so existing data is not overwritten."
        )
    target_was_empty = not target.exists() or not any(target.iterdir())
    target.parent.mkdir(parents=True, exist_ok=True)
    if name in {"plantdoc", "plantvillage"} and os.name == "nt":
        print(f"{name}: using the resumable archive for Windows-compatible extraction.")
        download_github_archive(name, target, source)
        return
    result = run(["git", "clone", "--depth", "1", source, str(target)])
    if result.returncode == 0:
        (target / ".dataset_download_complete").write_text(
            f"Source: {source}\n",
            encoding="utf-8",
        )
        return
    print(f"{name}: Git clone failed; trying the equivalent GitHub source archive.")
    if target.exists() and any(target.iterdir()):
        if not target_was_empty or not _git_remote_matches(target, source):
            raise RuntimeError(f"Git left unexpected files at {target}; inspect them before retrying.")
        status = _git_status(target)
        changes = status.stdout.splitlines() if status.returncode == 0 else []
        if changes and not all(change[:2] in {" D", "D "} for change in changes):
            raise RuntimeError(f"Git left unexpected files at {target}; inspect them before retrying.")
        _remove_directory(target)
    if target.exists():
        target.rmdir()
    download_github_archive(name, target, source)


def _safe_archive_component(component):
    invalid = '<>:"\\|?*'
    safe = "".join("_" if character in invalid else character for character in component)
    safe = safe.rstrip(" .")
    if not safe:
        safe = "_"
    reserved = {"CON", "PRN", "AUX", "NUL"}
    reserved.update(f"COM{index}" for index in range(1, 10))
    reserved.update(f"LPT{index}" for index in range(1, 10))
    if safe.split(".", 1)[0].upper() in reserved:
        safe = "_" + safe
    return safe


def _safe_archive_path(member_name):
    if "\\" in member_name:
        raise RuntimeError("The GitHub archive contains an unsafe Windows path.")
    member_path = PurePosixPath(member_name)
    if member_path.is_absolute() or ".." in member_path.parts or not member_path.parts:
        raise RuntimeError("The GitHub archive contains an unsafe path.")
    return Path(*(_safe_archive_component(part) for part in member_path.parts))


def _windows_path_length(path):
    return len(str(path).encode("utf-16-le")) // 2


def _hashed_archive_filename(root, relative_path, identity):
    parent = root / Path(*relative_path.parts[:-1])
    filename = relative_path.name
    suffix = Path(filename).suffix
    stem = filename[:-len(suffix)] if suffix else filename
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    parent_length = _windows_path_length(parent) + 1
    suffix_length = _windows_path_length(Path(suffix)) if suffix else 0
    stem_length = 240 - parent_length - suffix_length - len(digest) - 1
    if stem_length < 1:
        raise RuntimeError(
            f"The GitHub archive contains a directory path that is too long for Windows: "
            f"{relative_path.as_posix()}"
        )
    shortened = f"{stem[:stem_length]}_{digest}{suffix}"
    return relative_path.with_name(shortened)


def _shorten_archive_path(root, relative_path):
    destination = root / relative_path
    if _windows_path_length(destination) <= 240:
        return relative_path
    return _hashed_archive_filename(root, relative_path, relative_path.as_posix())


def _github_archive_url(source):
    parsed = urlsplit(source)
    repository_parts = PurePosixPath(parsed.path.lstrip("/")).parts
    if (
        parsed.scheme != "https"
        or parsed.netloc.casefold() != "github.com"
        or len(repository_parts) != 2
        or any(part in {"", ".", ".."} for part in repository_parts)
    ):
        raise ValueError(f"Expected a GitHub repository URL, got {source!r}.")
    repository = "/".join(repository_parts).removesuffix(".git")
    return f"https://codeload.github.com/{repository}/zip/refs/heads/master"


def download_github_archive(name, target, source):
    target.parent.mkdir(parents=True, exist_ok=True)
    archive_url = _github_archive_url(source)
    archive = target.parent / f"{name}-source.zip"
    extraction = target.parent / f".{name}-extract"
    if extraction.exists() and any(extraction.iterdir()):
        raise RuntimeError(
            f"Partial extraction exists at {extraction}; inspect it before retrying."
        )
    command = [
        "curl.exe", "--location", "--fail", "--retry", "5", "--retry-delay", "3",
        "--retry-all-errors", "--continue-at", "-", "--output", str(archive), archive_url,
    ]
    archive_ready = False
    if archive.is_file():
        try:
            with zipfile.ZipFile(archive) as source_zip:
                source_zip.infolist()
            archive_ready = True
            print(f"{name}: reusing complete downloaded archive at {archive}")
        except (OSError, zipfile.BadZipFile):
            pass
    if not archive_ready:
        result = run(command)
        if result.returncode:
            raise RuntimeError(
                f"Could not download {name} from GitHub. The resumable archive remains at {archive}; "
                "retry this command or follow docs/DATASET_DOCUMENTATION.md."
            )

    extraction.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(archive) as source_zip:
            members = source_zip.infolist()
            roots = {
                PurePosixPath(member.filename).parts[0]
                for member in members
                if member.filename
            }
            if len(roots) != 1:
                raise RuntimeError("The GitHub archive has an unexpected directory layout.")
            root_name = _safe_archive_component(roots.pop())
            extracted_paths = {}
            for member in members:
                relative_path = _safe_archive_path(member.filename)
                relative_path = _shorten_archive_path(extraction, relative_path)
                destination = extraction / relative_path
                normalized_destination = str(destination.resolve()).casefold()
                if normalized_destination in extracted_paths:
                    if member.is_dir() or extracted_paths[normalized_destination]:
                        raise RuntimeError(
                            "The GitHub archive contains colliding directory paths after Windows "
                            "path normalization."
                        )
                    relative_path = _hashed_archive_filename(
                        extraction, relative_path, member.filename
                    )
                    destination = extraction / relative_path
                    normalized_destination = str(destination.resolve()).casefold()
                    if normalized_destination in extracted_paths:
                        raise RuntimeError(
                            "The GitHub archive contains colliding filenames after Windows path "
                            "normalization, even after disambiguation."
                        )
                extracted_paths[normalized_destination] = member.is_dir()
                if member.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source_zip.open(member) as source_file, destination.open("wb") as destination_file:
                    shutil.copyfileobj(source_file, destination_file)
        extracted_root = extraction / root_name
        if not extracted_root.is_dir():
            raise RuntimeError("The GitHub archive did not contain its expected repository directory.")
        if target.exists() and any(target.iterdir()):
            raise RuntimeError(f"Refusing to overwrite existing files in {target}.")
        if target.exists():
            target.rmdir()
        shutil.move(str(extracted_root), str(target))
        (target / ".dataset_download_complete").write_text(
            f"Source: {source}\nArchive: {archive_url}\n",
            encoding="utf-8",
        )
    except Exception:
        if extraction.exists():
            _remove_directory(extraction)
        raise
    finally:
        if extraction.exists() and not any(extraction.iterdir()):
            extraction.rmdir()
    archive.unlink()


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
    parser.add_argument("--dataset", action="append", choices=list(DATASETS) + ["all"], default=[])
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "datasets",
        help="Project-local datasets directory (default: ./datasets).",
    )
    args = parser.parse_args()

    if "all" in args.dataset:
        selected = set(DATASETS)
    elif args.dataset:
        selected = set(args.dataset)
    else:
        selected = {"plantvillage", "plantdoc"}
    for name in sorted(selected):
        spec = DATASETS[name]
        target = args.data_dir / name / "raw"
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
