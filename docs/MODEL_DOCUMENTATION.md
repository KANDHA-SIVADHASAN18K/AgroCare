# AgroCare Model Documentation

## Architecture and runtime

The existing backend uses PyTorch and torchvision. Training and inference use
the same MobileNetV2 architecture, ImageNet RGB normalization, and 224 x 224
input size. The pretrained torchvision weights are used for transfer learning;
the classifier head is trained on the local PlantVillage classes and the last
feature blocks are fine-tuned. PyTorch is retained instead of introducing a
second inference runtime that the existing application does not use.

The local model is not checked into Git. The model loader validates its
configuration, ordered class mapping, weights and validation-derived
confidence threshold, then loads it when the Flask application starts. When
model files are missing or invalid, the Flask API remains available and
returns an explicit unavailable status; it never creates a prediction.

## Prepare, train and evaluate

From the project root on Windows:

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\download_datasets.py --dataset plantvillage
.venv\Scripts\python.exe scripts\validate_datasets.py datasets\plantvillage\raw\raw\color --output datasets\plantvillage\source-validation.json
.venv\Scripts\python.exe scripts\prepare_datasets.py
.venv\Scripts\python.exe scripts\train_disease_model.py --data-dir datasets\plantvillage --epochs 10 --batch-size 32
```

`scripts\prepare_datasets.py` creates separate `train`, `validation` and `test`
directories and refuses to replace existing splits. Use a new `--output`
directory to create another split. Training selects a checkpoint by
crop-scoped validation accuracy, uses early stopping and fine-tunes the final
MobileNetV2 feature blocks after the head-only phase. It then evaluates the
best checkpoint on the separate test set and calibrates the confidence
threshold against held-out validation predictions for the same crop-scoped
probabilities used in inference.

Generated local files:

```text
backend/models/model.pth
backend/models/class_names.json
backend/models/model_config.json
training_results/accuracy.png
training_results/loss.png
training_results/confusion_matrix.png
training_results/evaluation_report.json
training_results/evaluation_report.txt
training_results/training_history.json
```

The classifier returns a class label, not a laboratory diagnosis. If the class
does not have a corresponding sourced disease guide in the existing AgroCare
catalogue, the API explicitly marks its class-specific guidance as unavailable
and provides only general, cautious next steps. Add reviewed, cited disease
guides before presenting disease-specific management advice.

Do not report metrics until training has completed and the local evaluation
report exists. The training report contains the actual train, validation and
test sample counts, crop-scoped accuracy, per-class precision/recall/F1,
confusion matrix, threshold-calibration evidence and training history.

## Model files and API integration

`backend/models/model_config.json` and the ordered `class_names.json` are
created by the training script. Each output entry includes a unique display
name, the original training class name, a canonical crop, `healthy`, and a
`disease_id` when a reviewed catalogue mapping exists. The model output index
must always match the mapping order exactly.

The inference API applies EXIF orientation, RGB conversion, 224 x 224 resize,
tensor conversion and ImageNet normalization. `POST /api/predict` and the
backward-compatible `POST /api/detection` accept multipart fields `image` and
`crop`; low-confidence predictions are returned as `uncertain` and are not
counted as healthy or diseased in dashboard totals. Images are not saved unless
`save_image=true` is submitted.

Install a compatible CPU or CUDA `torch` / `torchvision` pair using the
[official PyTorch selector](https://pytorch.org/get-started/locally/) if the
optional model dependencies cannot be installed from the requirements file.
No API tokens or paid inference services are required.

## Retraining

After preparing another independent split in a separate directory, run:

```bat
.venv\Scripts\python.exe scripts\train_disease_model.py --data-dir C:\path\to\plantvillage-splits --output-dir C:\path\to\model-output --results-dir C:\path\to\training-results --epochs 10 --batch-size 32
```

The defaults overwrite the configured local model files only after successful
training and test evaluation. Keep the matching model weights, class mapping
and configuration together. Re-run the Flask server after replacing the model.

PlantVillage does not include representative local field conditions; PlantDoc
is a smaller independent field-photo dataset. Do not treat random holdout
accuracy as evidence of generalization to new regions, cultivars, cameras,
lighting or non-leaf images.
