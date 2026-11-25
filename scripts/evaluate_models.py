#!/usr/bin/env python3
"""Evaluate an ImageFolder test set and write honest metrics."""

import argparse
import json
from pathlib import Path

import torch
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-dir", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports/model_evaluation"))
    args = parser.parse_args()
    if not args.test_dir.is_dir():
        parser.error("Test directory does not exist.")

    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    data = datasets.ImageFolder(args.test_dir, transform)
    loader = DataLoader(data, batch_size=16, shuffle=False)
    model = models.mobilenet_v2(weights=None)
    model.classifier[1] = torch.nn.Linear(model.last_channel, len(data.classes))
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint.get("state_dict", checkpoint), strict=True)
    model.eval()
    targets = []
    predictions = []
    with torch.inference_mode():
        for images, labels in loader:
            predictions.extend(model(images).argmax(1).tolist())
            targets.extend(labels.tolist())

    report = classification_report(targets, predictions, target_names=data.classes, output_dict=True, zero_division=0)
    result = {
        "accuracy": accuracy_score(targets, predictions),
        "macro_precision": report["macro avg"]["precision"],
        "macro_recall": report["macro avg"]["recall"],
        "macro_f1": report["macro avg"]["f1-score"],
        "classification_report": report,
        "confusion_matrix": confusion_matrix(targets, predictions).tolist(),
        "class_names": data.classes,
        "test_count": len(data),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "disease_classification_report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("accuracy", "macro_precision", "macro_recall", "macro_f1")}, indent=2))


if __name__ == "__main__":
    main()
