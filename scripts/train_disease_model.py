#!/usr/bin/env python3
"""Train and evaluate an AgroCare MobileNetV2 classifier."""

import argparse
import json
import random
import re
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont, ImageOps
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms


MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def load_rgb_image(path):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def crop_name_for_class(class_name):
    crop = class_name.split("___", 1)[0].replace("_", " ")
    crop = re.sub(r"\s*\([^)]*\)", "", crop).strip().rstrip(",")
    crop = crop.replace(", bell", "").strip()
    if crop.casefold() == "pepper":
        return "Bell Pepper"
    return crop


def class_mapping(classes):
    result = []
    for class_name in classes:
        crop = crop_name_for_class(class_name)
        if "___" in class_name:
            disease_name = class_name.split("___", 1)[1]
        else:
            disease_name = class_name
        disease_name = disease_name.replace("_", " ").strip(" ,")
        healthy = disease_name.casefold() == "healthy"
        disease_name = "Healthy" if healthy else disease_name
        name = f"{crop} - {disease_name}"
        result.append({
            "name": name,
            "disease_name": disease_name,
            "class_name": class_name,
            "crop": crop,
            "disease_id": None,
            "healthy": healthy,
        })
    return result


def make_loader(data, batch_size, shuffle, device):
    return DataLoader(
        data,
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=0,
        pin_memory=device.type == "cuda",
    )


def run_epoch(model, loader, criterion, device, optimizer=None):
    training = optimizer is not None
    model.train(training)
    loss_total = 0.0
    correct = 0
    logits_list = []
    targets_list = []
    context = torch.enable_grad() if training else torch.inference_mode()
    with context:
        for images, targets in loader:
            images, targets = images.to(device), targets.to(device)
            if training:
                optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, targets)
            if training:
                loss.backward()
                optimizer.step()
            loss_total += loss.item() * images.size(0)
            correct += (logits.argmax(1) == targets).sum().item()
            logits_list.append(logits.detach().cpu())
            targets_list.append(targets.detach().cpu())
    return {
        "loss": loss_total / len(loader.dataset),
        "accuracy": correct / len(loader.dataset),
        "logits": torch.cat(logits_list),
        "targets": torch.cat(targets_list),
    }


def crop_scoped_predictions(logits, targets, mapping):
    crop_indices = {}
    for index, item in enumerate(mapping):
        crop_indices.setdefault(item["crop"].casefold(), []).append(index)
    predictions = []
    confidences = []
    for sample_logits, target in zip(logits, targets):
        crop = mapping[int(target)]["crop"].casefold()
        indexes = crop_indices[crop]
        probabilities = torch.softmax(sample_logits[indexes], dim=0)
        local_index = int(probabilities.argmax())
        predictions.append(indexes[local_index])
        confidences.append(float(probabilities[local_index]))
    return np.asarray(predictions), np.asarray(confidences)


def calibrate_threshold(confidences, targets, predictions, target_precision=0.90):
    thresholds = np.unique(confidences)[::-1]
    minimum_support = min(20, max(1, len(confidences) // 20))
    selected = None
    for threshold in thresholds:
        accepted = confidences >= threshold
        count = int(accepted.sum())
        if count < minimum_support:
            continue
        precision = float(np.mean(targets[accepted] == predictions[accepted]))
        if precision >= target_precision:
            selected = {
                "threshold": float(threshold),
                "precision": precision,
                "accepted": count,
            }
    if selected:
        return max(0.000001, min(1.0, selected["threshold"])), {
            "target_precision": target_precision,
            "observed_precision": selected["precision"],
            "accepted": selected["accepted"],
            "validation_count": len(confidences),
            "status": "calibrated",
        }
    return 1.0, {
        "target_precision": target_precision,
        "observed_precision": 0.0,
        "accepted": 0,
        "validation_count": len(confidences),
        "status": "no_threshold_met_target_precision",
    }


def classification_metrics(targets, predictions, class_names):
    matrix = np.zeros((len(class_names), len(class_names)), dtype=np.int64)
    for target, prediction in zip(targets, predictions):
        matrix[int(target), int(prediction)] += 1
    report = {}
    for index, name in enumerate(class_names):
        true_positive = int(matrix[index, index])
        support = int(matrix[index, :].sum())
        predicted_count = int(matrix[:, index].sum())
        precision = true_positive / predicted_count if predicted_count else 0.0
        recall = true_positive / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        report[name] = {
            "precision": precision,
            "recall": recall,
            "f1-score": f1,
            "support": support,
        }
    count = int(matrix.sum())
    accuracy = float(np.trace(matrix) / count) if count else 0.0
    macro = {
        metric: float(np.mean([item[metric] for item in report.values()]))
        for metric in ("precision", "recall", "f1-score")
    }
    weighted = {
        metric: (
            float(sum(item[metric] * item["support"] for item in report.values()) / count)
            if count else 0.0
        )
        for metric in ("precision", "recall", "f1-score")
    }
    report["accuracy"] = accuracy
    report["macro avg"] = {**macro, "support": count}
    report["weighted avg"] = {**weighted, "support": count}
    return report, matrix


def format_classification_report(report, class_names):
    lines = [f"{'class':42} {'precision':>9} {'recall':>9} {'f1-score':>9} {'support':>9}"]
    for name in class_names:
        item = report[name]
        lines.append(
            f"{name[:42]:42} {item['precision']:9.3f} {item['recall']:9.3f} "
            f"{item['f1-score']:9.3f} {item['support']:9d}"
        )
    for name in ("accuracy", "macro avg", "weighted avg"):
        item = report[name]
        if name == "accuracy":
            lines.append(f"{name:42} {'':9} {'':9} {item:9.3f} {report['macro avg']['support']:9d}")
        else:
            lines.append(
                f"{name:42} {item['precision']:9.3f} {item['recall']:9.3f} "
                f"{item['f1-score']:9.3f} {item['support']:9d}"
            )
    return "\n".join(lines)


def _draw_line_chart(path, history, fields, title, y_label):
    width, height = 900, 560
    left, top, right, bottom = 85, 55, 35, 75
    chart_width, chart_height = width - left - right, height - top - bottom
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    epochs = [item["epoch"] for item in history]
    values = [item[field] for field, _label, _color in fields for item in history]
    y_max = max(values) if values else 1.0
    y_max = max(1.0, y_max) if y_label == "Accuracy" else max(0.1, y_max * 1.1)
    draw.text((left, 18), title, fill="#243b2c", font=font)
    for step in range(6):
        fraction = step / 5
        y = top + round(chart_height * fraction)
        value = y_max * (1 - fraction)
        draw.line((left, y, left + chart_width, y), fill="#e1e6dc", width=1)
        draw.text((15, y - 5), f"{value:.1f}", fill="#586557", font=font)
    draw.line((left, top, left, top + chart_height), fill="#71806d", width=1)
    draw.line((left, top + chart_height, left + chart_width, top + chart_height), fill="#71806d", width=1)
    x_positions = [
        left + round(chart_width * index / max(1, len(epochs) - 1))
        for index in range(len(epochs))
    ]
    for epoch, x in zip(epochs, x_positions):
        draw.text((x - 3, top + chart_height + 12), str(epoch), fill="#586557", font=font)
    draw.text((left + chart_width // 2, height - 23), "Epoch", fill="#586557", font=font)
    draw.text((12, top - 20), y_label, fill="#586557", font=font)
    for index, (field, label, color) in enumerate(fields):
        points = [
            (
                x,
                top + chart_height - round(chart_height * item[field] / y_max),
            )
            for x, item in zip(x_positions, history)
        ]
        if len(points) > 1:
            draw.line(points, fill=color, width=3)
        for point in points:
            draw.ellipse((point[0] - 3, point[1] - 3, point[0] + 3, point[1] + 3), fill=color)
        legend_x = left + index * 155
        draw.line((legend_x, height - 48, legend_x + 22, height - 48), fill=color, width=3)
        draw.text((legend_x + 28, height - 53), label, fill="#39483a", font=font)
    image.save(path)


def save_plots(history, matrix, class_names, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    _draw_line_chart(
        output_dir / "accuracy.png",
        history,
        [
            ("train_accuracy", "Training", "#3f7650"),
            ("validation_accuracy", "Validation", "#c1813c"),
        ],
        "MobileNetV2 training and validation accuracy",
        "Accuracy",
    )
    _draw_line_chart(
        output_dir / "loss.png",
        history,
        [
            ("train_loss", "Training", "#3f7650"),
            ("validation_loss", "Validation", "#c1813c"),
        ],
        "MobileNetV2 training and validation loss",
        "Loss",
    )

    cell = max(10, min(22, 700 // max(1, len(class_names))))
    margin = 180
    side = margin + cell * len(class_names) + 35
    image = Image.new("RGB", (side, side), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    draw.text((margin, 12), "Confusion matrix (rows: true; columns: predicted)", fill="#243b2c", font=font)
    maximum = max(1, int(matrix.max()))
    for row in range(len(class_names)):
        y = margin + row * cell
        draw.text((8, y + max(0, (cell - 10) // 2)), class_names[row][:26], fill="#39483a", font=font)
        for column in range(len(class_names)):
            x = margin + column * cell
            intensity = int(240 - 175 * matrix[row, column] / maximum)
            draw.rectangle(
                (x, y, x + cell - 1, y + cell - 1),
                fill=(intensity - 12, intensity, intensity - 12),
            )
    image.save(output_dir / "confusion_matrix.png")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def main():
    project_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=project_dir / "datasets" / "plantvillage")
    parser.add_argument("--output-dir", type=Path, default=project_dir / "backend" / "models")
    parser.add_argument("--results-dir", type=Path, default=project_dir / "training_results")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--fine-tune-after", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--target-precision", type=float, default=0.90)
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1 or args.patience < 1:
        parser.error("Epochs, batch size and patience must be positive.")
    if not 0 < args.target_precision <= 1:
        parser.error("--target-precision must be in (0, 1].")

    train_dir = args.data_dir / "train"
    validation_dir = args.data_dir / "validation"
    if not validation_dir.is_dir():
        validation_dir = args.data_dir / "val"
    test_dir = args.data_dir / "test"
    if not all(path.is_dir() for path in (train_dir, validation_dir, test_dir)):
        parser.error("Expected train, validation (or val) and test directories under --data-dir.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    seed_everything(args.seed)
    train_transform = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.80, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(12),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.10),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    eval_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    train_data = datasets.ImageFolder(train_dir, train_transform, loader=load_rgb_image)
    train_eval_data = datasets.ImageFolder(train_dir, eval_transform, loader=load_rgb_image)
    validation_data = datasets.ImageFolder(validation_dir, eval_transform, loader=load_rgb_image)
    test_data = datasets.ImageFolder(test_dir, eval_transform, loader=load_rgb_image)
    if (
        not train_data.classes
        or train_data.classes != train_eval_data.classes
        or train_data.classes != validation_data.classes
        or train_data.classes != test_data.classes
    ):
        parser.error("Train, validation and test class sets must be non-empty and identical.")
    mapping = class_mapping(train_data.classes)
    crops = {item["crop"].casefold() for item in mapping}
    if any(not item["crop"] for item in mapping):
        parser.error("One or more dataset class names could not be mapped to a crop.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train_loader = make_loader(train_data, args.batch_size, True, device)
    train_eval_loader = make_loader(train_eval_data, args.batch_size, False, device)
    validation_loader = make_loader(validation_data, args.batch_size, False, device)
    test_loader = make_loader(test_data, args.batch_size, False, device)
    try:
        model = models.mobilenet_v2(weights=models.MobileNet_V2_Weights.DEFAULT)
    except Exception as error:
        parser.error(f"Could not load pretrained MobileNetV2 weights: {error}")
    for parameter in model.features.parameters():
        parameter.requires_grad = False
    model.classifier[1] = nn.Linear(model.last_channel, len(train_data.classes))
    model = model.to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.classifier.parameters(), lr=1e-3)
    history = []
    best_state = None
    best_checkpoint_path = args.output_dir / ".best_training_checkpoint.pth"
    best_accuracy = -1.0
    best_validation_loss = float("inf")
    early_stopping_loss = float("inf")
    epochs_without_improvement = 0
    fine_tuned = False

    for epoch in range(args.epochs):
        if (
            not fine_tuned
            and epoch >= args.fine_tune_after
            and args.fine_tune_after < args.epochs
        ):
            for block in model.features[-2:]:
                for parameter in block.parameters():
                    parameter.requires_grad = True
            optimizer = torch.optim.AdamW(
                [
                    {"params": model.features[-2:].parameters(), "lr": 1e-5},
                    {"params": model.classifier.parameters(), "lr": 1e-4},
                ],
                weight_decay=1e-4,
            )
            fine_tuned = True

        training = run_epoch(model, train_loader, criterion, device, optimizer)
        validation = run_epoch(model, validation_loader, criterion, device)
        training_predictions, _ = crop_scoped_predictions(
            training["logits"], training["targets"], mapping
        )
        training_accuracy = float(np.mean(training_predictions == training["targets"].numpy()))
        val_predictions, _ = crop_scoped_predictions(
            validation["logits"], validation["targets"], mapping
        )
        val_accuracy = float(np.mean(val_predictions == validation["targets"].numpy()))
        history.append({
            "epoch": epoch + 1,
            "train_loss": training["loss"],
            "train_accuracy": training_accuracy,
            "validation_loss": validation["loss"],
            "validation_accuracy": val_accuracy,
            "fine_tuning": fine_tuned,
        })
        print(
            f"Epoch {epoch + 1}/{args.epochs}: "
            f"train_accuracy={training_accuracy:.4f} "
            f"validation_accuracy={val_accuracy:.4f} "
            f"validation_loss={validation['loss']:.4f}",
            flush=True,
        )

        improved = val_accuracy > best_accuracy or (
            val_accuracy == best_accuracy and validation["loss"] < best_validation_loss
        )
        if improved:
            best_accuracy = val_accuracy
            best_validation_loss = validation["loss"]
            best_state = {key: value.detach().cpu() for key, value in model.state_dict().items()}
            temporary_best = best_checkpoint_path.with_suffix(".pth.tmp")
            torch.save({"state_dict": best_state}, temporary_best)
            temporary_best.replace(best_checkpoint_path)
        if validation["loss"] < early_stopping_loss - 1e-4:
            early_stopping_loss = validation["loss"]
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
        if epochs_without_improvement >= args.patience:
            print(f"Early stopping after epoch {epoch + 1}.", flush=True)
            break

    if best_state is None:
        raise RuntimeError("Training did not produce a model checkpoint.")
    model.load_state_dict(best_state, strict=True)
    model.eval()
    training = run_epoch(model, train_eval_loader, criterion, device)
    validation = run_epoch(model, validation_loader, criterion, device)
    test = run_epoch(model, test_loader, criterion, device)
    training_predictions, _ = crop_scoped_predictions(
        training["logits"], training["targets"], mapping
    )
    validation_predictions, validation_confidences = crop_scoped_predictions(
        validation["logits"], validation["targets"], mapping
    )
    test_predictions, _ = crop_scoped_predictions(test["logits"], test["targets"], mapping)
    validation_targets = validation["targets"].numpy()
    test_targets = test["targets"].numpy()
    threshold, calibration = calibrate_threshold(
        validation_confidences,
        validation_targets,
        validation_predictions,
        args.target_precision,
    )
    class_labels = [item["name"] for item in mapping]
    report, matrix = classification_metrics(test_targets, test_predictions, class_labels)
    validation_report, _validation_matrix = classification_metrics(
        validation_targets, validation_predictions, class_labels
    )
    metrics = {
        "architecture": "MobileNetV2",
        "pretrained_weights": "ImageNet",
        "device": str(device),
        "class_names": class_labels,
        "class_count": len(class_labels),
        "crop_count": len(crops),
        "train_count": len(train_data),
        "validation_count": len(validation_data),
        "test_count": len(test_data),
        "training_accuracy_crop_scoped": float(
            np.mean(training_predictions == training["targets"].numpy())
        ),
        "best_validation_accuracy_crop_scoped": best_accuracy,
        "validation_accuracy_crop_scoped": float(np.mean(validation_predictions == validation_targets)),
        "test_accuracy_crop_scoped": float(np.mean(test_predictions == test_targets)),
        "validation_macro_f1": validation_report["macro avg"]["f1-score"],
        "test_macro_f1": report["macro avg"]["f1-score"],
        "confidence_calibration": calibration,
        "classification_report": report,
        "validation_classification_report": validation_report,
        "confusion_matrix": matrix.tolist(),
        "training_history": history,
        "seed": args.seed,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.results_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = args.output_dir / "model.pth"
    temporary_checkpoint = checkpoint_path.with_suffix(".pth.tmp")
    torch.save({"state_dict": best_state}, temporary_checkpoint)
    temporary_checkpoint.replace(checkpoint_path)
    write_json(args.output_dir / "class_names.json", mapping)
    calibration_note = (
        f"PlantVillage held-out validation split, crop-scoped top-1 precision target "
        f"{args.target_precision:.0%}; observed {calibration['observed_precision']:.3f} "
        f"on {calibration['accepted']} accepted of {calibration['validation_count']} samples."
        if calibration["status"] == "calibrated"
        else "No confidence threshold met the requested held-out validation precision; "
             "the 1.0 threshold is intentionally conservative and predictions will be uncertain."
    )
    write_json(args.output_dir / "model_config.json", {
        "architecture": "mobilenet_v2",
        "weights_file": "model.pth",
        "class_names_file": "class_names.json",
        "image_size": 224,
        "mean": MEAN,
        "std": STD,
        "confidence_threshold": threshold,
        "threshold_validation": calibration_note,
        "dataset": "PlantVillage",
        "dataset_split_manifest": str((args.data_dir / "split_manifest.json").resolve()),
    })
    write_json(args.results_dir / "training_history.json", history)
    write_json(args.results_dir / "evaluation_report.json", metrics)
    save_plots(history, matrix, class_labels, args.results_dir)
    text_report = [
        "AgroCare MobileNetV2 test evaluation",
        f"Training accuracy (crop-scoped): {metrics['training_accuracy_crop_scoped']:.4f}",
        f"Test accuracy (crop-scoped): {metrics['test_accuracy_crop_scoped']:.4f}",
        f"Validation accuracy (crop-scoped): {metrics['validation_accuracy_crop_scoped']:.4f}",
        f"Validation macro F1: {metrics['validation_macro_f1']:.4f}",
        f"Test macro F1: {metrics['test_macro_f1']:.4f}",
        f"Classes: {len(class_labels)}",
        f"Crops: {len(crops)}",
        f"Train / validation / test images: {len(train_data)} / {len(validation_data)} / {len(test_data)}",
        f"Confidence threshold: {threshold:.6f}",
        f"Calibration: {calibration_note}",
        "",
        "Test classification report:",
        format_classification_report(report, class_labels),
    ]
    (args.results_dir / "evaluation_report.txt").write_text(
        "\n".join(text_report),
        encoding="utf-8",
    )
    best_checkpoint_path.unlink(missing_ok=True)
    print(json.dumps({
        "model": str(checkpoint_path),
        "class_mapping": str(args.output_dir / "class_names.json"),
        "training_results": str(args.results_dir),
        "classes": len(class_labels),
        "crops": len(crops),
        "training_accuracy": metrics["training_accuracy_crop_scoped"],
        "validation_accuracy": metrics["validation_accuracy_crop_scoped"],
        "test_accuracy": metrics["test_accuracy_crop_scoped"],
        "confidence_threshold": threshold,
        "device": str(device),
    }, indent=2))


if __name__ == "__main__":
    main()
