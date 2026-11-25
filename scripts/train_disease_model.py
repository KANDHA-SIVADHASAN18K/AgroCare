#!/usr/bin/env python3
"""Train the AgroCare MobileNetV2 disease classifier."""

import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("models/disease"))
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    train_dir = args.data_dir / "train"
    val_dir = args.data_dir / "val"
    test_dir = args.data_dir / "test"
    if not all(path.is_dir() for path in (train_dir, val_dir, test_dir)):
        parser.error("Expected train, val and test directories under --data-dir.")

    seed_everything(args.seed)
    mean = [0.485, 0.456, 0.406]
    std = [0.229, 0.224, 0.225]
    train_transform = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.85, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(10),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.10),
        transforms.ToTensor(),
        transforms.Normalize(mean, std),
    ])
    eval_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean, std),
    ])
    train_data = datasets.ImageFolder(train_dir, train_transform)
    val_data = datasets.ImageFolder(val_dir, eval_transform)
    test_data = datasets.ImageFolder(test_dir, eval_transform)
    if not train_data.classes:
        parser.error("No training classes found.")
    if train_data.classes != val_data.classes or train_data.classes != test_data.classes:
        parser.error("Train, validation and test class sets do not match.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    loader_workers = 0
    train_loader = DataLoader(train_data, batch_size=args.batch_size, shuffle=True, num_workers=loader_workers)
    val_loader = DataLoader(val_data, batch_size=args.batch_size, shuffle=False, num_workers=loader_workers)
    model = models.mobilenet_v2(weights=models.MobileNet_V2_Weights.DEFAULT)
    for parameter in model.features.parameters():
        parameter.requires_grad = False
    model.classifier[1] = nn.Linear(model.last_channel, len(train_data.classes))
    model = model.to(device)
    optimizer = torch.optim.AdamW(model.classifier.parameters(), lr=1e-3)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)
    criterion = nn.CrossEntropyLoss()
    history = []
    best_state = None
    best_accuracy = -1.0

    for epoch in range(args.epochs):
        model.train()
        train_loss = 0.0
        for images, targets in train_loader:
            images, targets = images.to(device), targets.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, targets)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * images.size(0)
        model.eval()
        correct = 0
        val_loss = 0.0
        with torch.inference_mode():
            for images, targets in val_loader:
                images, targets = images.to(device), targets.to(device)
                logits = model(images)
                val_loss += criterion(logits, targets).item() * images.size(0)
                correct += (logits.argmax(1) == targets).sum().item()
        train_loss /= len(train_data)
        val_loss /= len(val_data)
        accuracy = correct / len(val_data)
        history.append({"epoch": epoch + 1, "train_loss": train_loss, "val_loss": val_loss, "val_accuracy": accuracy})
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            best_state = {key: value.detach().cpu() for key, value in model.state_dict().items()}
        scheduler.step()
        print(f"Epoch {epoch + 1}/{args.epochs}: val_accuracy={accuracy:.4f}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    if best_state is None:
        raise RuntimeError("Training did not produce a model checkpoint.")
    torch.save({"state_dict": best_state}, args.output_dir / "model.pth")
    (args.output_dir / "training_class_names.json").write_text(
        json.dumps(train_data.classes, indent=2),
        encoding="utf-8",
    )
    (args.output_dir / "training_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    (args.output_dir / "dataset.json").write_text(json.dumps({
        "classes": train_data.classes,
        "train_count": len(train_data),
        "val_count": len(val_data),
        "test_count": len(test_data),
        "seed": args.seed,
    }, indent=2), encoding="utf-8")
    print(f"Saved checkpoint to {args.output_dir / 'model.pth'}")
    print("Manual step: map every class to an existing disease ID and create model_config.json with a held-out calibrated threshold.")


if __name__ == "__main__":
    main()
