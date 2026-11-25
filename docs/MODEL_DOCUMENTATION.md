# AgroCare Model Documentation

## Current status

No real disease or pest checkpoint is committed or configured. AgroCare deliberately returns `model_unavailable` until a validated checkpoint is supplied.

## Disease training

Requirements:

1. Prepare a class-directory dataset with `train`, `val` and `test` directories.
2. Run the training script:

```bat
.venv\Scripts\python.exe scripts\train_disease_model.py --data-dir data\processed\disease --epochs 10 --batch-size 16
```

3. Map `training_class_names.json` to existing catalogue disease IDs.
4. Calibrate the threshold on held-out validation data.
5. Write `backend/models/model_config.json` and `backend/models/class_names.json`.
6. Evaluate the independent test set:

```bat
.venv\Scripts\python.exe scripts\evaluate_models.py --test-dir data\processed\disease\test --checkpoint models\disease\model.pth
```

The training script freezes the pretrained backbone for the head phase. Fine-tuning and comparison of EfficientNetB0/MobileNetV3 remain future manual experiments.

## Pest status

The pest service is explicitly unavailable. IP102 cannot be used as a valid bounding-box detector until annotations are verified. Classification is a separate task and must not be represented as object detection.

## Explainability

Grad-CAM support is provided as an integration module. It must not be interpreted as proof of a diagnosis.

## Reports

Evaluation scripts must produce real independent-test metrics. They must not be populated with sample numbers.
