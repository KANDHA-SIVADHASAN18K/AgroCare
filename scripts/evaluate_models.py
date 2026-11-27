#!/usr/bin/env python3
"""Evaluate a trained MobileNetV2 checkpoint on an independent ImageFolder test set."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

if __package__:
    from .train_disease_model import (
        STD,
        MEAN,
        class_mapping,
        classification_metrics,
        crop_scoped_predictions,
        format_classification_report,
        load_rgb_image,
    )
else:
    from train_disease_model import (
        STD,
        MEAN,
        class_mapping,
        classification_metrics,
        crop_scoped_predictions,
        format_classification_report,
        load_rgb_image,
    )


def main():
    project_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-dir", type=Path, default=project_dir / "datasets" / "plantvillage" / "test")
    parser.add_argument("--checkpoint", type=Path, default=project_dir / "backend" / "models" / "model.pth")
    parser.add_argument("--output", type=Path, default=project_dir / "training_results")
    args = parser.parse_args()
    if not args.test_dir.is_dir():
        parser.error(f"Test directory does not exist: {args.test_dir}")
    if not args.checkpoint.is_file():
        parser.error(f"Model checkpoint does not exist: {args.checkpoint}")

    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    data = datasets.ImageFolder(args.test_dir, transform, loader=load_rgb_image)
    if not data.classes:
        parser.error("No labeled test images found.")
    mapping = class_mapping(data.classes)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    loader = DataLoader(data, batch_size=32, shuffle=False, num_workers=0)
    model = models.mobilenet_v2(weights=None)
    model.classifier[1] = torch.nn.Linear(model.last_channel, len(data.classes))
    try:
        checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        state_dict = checkpoint.get("state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
        model.load_state_dict(state_dict, strict=True)
    except (OSError, RuntimeError, ValueError, AttributeError) as error:
        parser.error(f"Could not load checkpoint: {error}")
    model.to(device).eval()
    logits_list = []
    targets_list = []
    with torch.inference_mode():
        for images, labels in loader:
            logits_list.append(model(images.to(device)).cpu())
            targets_list.append(labels)
    logits = torch.cat(logits_list)
    targets = torch.cat(targets_list)
    predictions, confidences = crop_scoped_predictions(logits, targets, mapping)
    targets_array = targets.numpy()
    labels = [item["name"] for item in mapping]
    report, matrix = classification_metrics(targets_array, predictions, labels)
    result = {
        "architecture": "MobileNetV2",
        "test_count": len(data),
        "class_count": len(labels),
        "crop_count": len({item["crop"] for item in mapping}),
        "accuracy_crop_scoped": float(np.mean(targets_array == predictions)),
        "macro_f1": report["macro avg"]["f1-score"],
        "mean_top1_confidence": float(np.mean(confidences)),
        "classification_report": report,
        "confusion_matrix": matrix.tolist(),
        "class_names": labels,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "test_evaluation.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (args.output / "test_evaluation.txt").write_text(
        "\n".join(
            [
                f"Test accuracy (crop-scoped): {result['accuracy_crop_scoped']:.4f}",
                f"Test macro F1: {result['macro_f1']:.4f}",
                f"Images: {len(data)}",
                f"Crops: {result['crop_count']}",
                "",
                format_classification_report(report, labels),
            ]
        ),
        encoding="utf-8",
    )
    print(json.dumps({
        "accuracy_crop_scoped": result["accuracy_crop_scoped"],
        "macro_f1": result["macro_f1"],
        "test_count": result["test_count"],
        "output": str(args.output),
    }, indent=2))


if __name__ == "__main__":
    main()
