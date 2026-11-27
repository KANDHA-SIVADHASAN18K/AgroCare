import hashlib
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from scripts.download_datasets import (
    _has_dataset_payload,
    _github_archive_url,
    _safe_archive_path,
    download_github_archive,
)
from scripts.prepare_datasets import prepare
from scripts.train_disease_model import (
    calibrate_threshold,
    class_mapping,
    classification_metrics,
    load_rgb_image,
)


class DatasetPreparationTests(unittest.TestCase):
    def test_github_archive_url_is_derived_from_repository_url(self):
        self.assertEqual(
            _github_archive_url("https://github.com/pratikkayal/PlantDoc-Dataset.git"),
            "https://codeload.github.com/pratikkayal/PlantDoc-Dataset/zip/refs/heads/master",
        )

    def test_empty_plantvillage_checkout_is_not_treated_as_complete(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            color_dir = target / "raw" / "color"
            color_dir.mkdir(parents=True)

            self.assertFalse(_has_dataset_payload("plantvillage", target))

            (color_dir / "leaf.jpg").write_bytes(b"image")
            self.assertTrue(_has_dataset_payload("plantvillage", target))

    def test_windows_archive_paths_are_sanitized_without_allowing_traversal(self):
        self.assertEqual(
            _safe_archive_path("test/Bell pepper/IMG_1629.JPG?1507122477.jpg").as_posix(),
            "test/Bell pepper/IMG_1629.JPG_1507122477.jpg",
        )
        with self.assertRaises(RuntimeError):
            _safe_archive_path("../outside.jpg")
        with self.assertRaises(RuntimeError):
            _safe_archive_path("test\\outside.jpg")

    def test_github_archive_fallback_sanitizes_and_disambiguates_windows_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_archive = root / "fixture.zip"
            with zipfile.ZipFile(source_archive, "w") as archive:
                archive.writestr(
                    "repo-master/test/Bell pepper leaf/IMG_1629.JPG?1507122477.jpg",
                    b"test-image",
                )
                long_filename = "disease-photo-" + "x" * 270 + ".jpg"
                archive.writestr(
                    f"repo-master/train/Apple leaf/{long_filename}",
                    b"long-name-image",
                )
                archive.writestr("repo-master/train/Apple leaf/CAR1.jpg", b"upper-case")
                archive.writestr("repo-master/train/Apple leaf/car1.jpg", b"lower-case")

            def copy_fixture(command, cwd=None):
                archive_path = Path(command[command.index("--output") + 1])
                shutil.copyfile(source_archive, archive_path)
                return SimpleNamespace(returncode=0)

            target = root / "plantdoc" / "raw"
            with patch("scripts.download_datasets.run", side_effect=copy_fixture):
                download_github_archive(
                    "plantdoc",
                    target,
                    "https://github.com/pratikkayal/PlantDoc-Dataset.git",
                )

            image = target / "test" / "Bell pepper leaf" / "IMG_1629.JPG_1507122477.jpg"
            self.assertEqual(image.read_bytes(), b"test-image")
            extracted_images = list((target / "train" / "Apple leaf").glob("*.jpg"))
            self.assertEqual(
                {image.read_bytes() for image in extracted_images},
                {b"long-name-image", b"upper-case", b"lower-case"},
            )
            self.assertEqual(
                len({image.name.casefold() for image in extracted_images}),
                len(extracted_images),
            )
            self.assertTrue(
                all(len(str(image).encode("utf-16-le")) // 2 <= 240 for image in extracted_images)
            )
            self.assertTrue((target / ".dataset_download_complete").is_file())

    def test_preparation_excludes_corrupt_and_duplicate_images_before_splitting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            for class_name, base_color in (("Apple___healthy", 20), ("Tomato___healthy", 120)):
                class_dir = source / "raw" / "color" / class_name
                class_dir.mkdir(parents=True)
                for index in range(5):
                    image = Image.new("RGB", (40, 40), (base_color + index, 80, 30))
                    image.save(class_dir / f"{index}.png")
            apple_dir = source / "raw" / "color" / "Apple___healthy"
            (apple_dir / "broken.png").write_bytes(b"not an image")
            (apple_dir / "duplicate.png").write_bytes((apple_dir / "0.png").read_bytes())
            (source / "leaf-map.json").write_text(
                json.dumps({
                    "0": ["Apple___healthy:::leaf-1"],
                    "1": ["Apple___healthy:::leaf-1"],
                }),
                encoding="utf-8",
            )

            output = root / "prepared"
            manifest = prepare(source, output, seed=7)

            self.assertEqual(len(manifest["invalid_images_excluded"]), 1)
            self.assertEqual(manifest["duplicate_images_excluded"], 1)
            self.assertEqual(manifest["mapped_leaf_group_images"], 2)
            self.assertEqual(manifest["fallback_leaf_group_images"], 8)
            self.assertEqual(sum(manifest["leaf_group_counts"].values()), 9)
            self.assertEqual(manifest["overlapping_leaf_groups_across_splits"], 0)
            self.assertEqual(
                set(manifest["class_counts"]["train"]),
                {"Apple___healthy", "Tomato___healthy"},
            )
            split_hashes = {}
            for split in ("train", "validation", "test"):
                split_hashes[split] = {
                    hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in (output / split).rglob("*")
                    if path.is_file()
                }
            self.assertFalse(split_hashes["train"] & split_hashes["validation"])
            self.assertFalse(split_hashes["train"] & split_hashes["test"])
            self.assertFalse(split_hashes["validation"] & split_hashes["test"])
            self.assertEqual(
                json.loads((output / "split_manifest.json").read_text(encoding="utf-8"))[
                    "duplicate_hashes_across_splits"
                ],
                0,
            )
            with self.assertRaises(FileExistsError):
                prepare(source, output, seed=7)

    def test_plantvillage_classes_map_to_catalogue_crop_names(self):
        mapped = class_mapping(
            [
                "Apple___Apple_scab",
                "Corn_(maize)___Common_rust_",
                "Pepper,_bell___healthy",
                "Tomato___healthy",
            ]
        )
        self.assertEqual([item["crop"] for item in mapped], ["Apple", "Corn", "Bell Pepper", "Tomato"])
        self.assertTrue(mapped[2]["healthy"])
        self.assertIsNone(mapped[0]["disease_id"])

    def test_training_loader_applies_exif_orientation_like_inference(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rotated.jpg"
            exif = Image.Exif()
            exif[274] = 6
            Image.new("RGB", (40, 20), (20, 80, 120)).save(path, exif=exif)

            image = load_rgb_image(path)

            self.assertEqual(image.mode, "RGB")
            self.assertEqual(image.size, (20, 40))

    def test_class_metrics_include_per_class_and_macro_results(self):
        report, matrix = classification_metrics([0, 0, 1, 1], [0, 1, 1, 1], ["healthy", "diseased"])
        self.assertEqual(matrix.tolist(), [[1, 1], [0, 2]])
        self.assertEqual(report["accuracy"], 0.75)
        self.assertEqual(report["diseased"]["recall"], 1.0)
        self.assertEqual(report["macro avg"]["support"], 4)

    def test_confidence_calibration_reports_when_no_threshold_meets_target(self):
        threshold, result = calibrate_threshold(
            np.asarray([0.9, 0.8]),
            np.asarray([1, 1]),
            np.asarray([0, 0]),
            target_precision=1.0,
        )
        self.assertEqual(threshold, 1.0)
        self.assertEqual(result["status"], "no_threshold_met_target_precision")
        self.assertEqual(result["validation_count"], 2)


if __name__ == "__main__":
    unittest.main()
