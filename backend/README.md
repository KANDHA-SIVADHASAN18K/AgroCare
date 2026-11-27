# AgroCare backend

`app.py` provides the Flask API, serves the existing frontend and migrates SQLite without replacing existing disease rows. It maintains crop records and aliases, many-to-many crop/disease relationships, disease references, and paginated crop search. The API validates image extensions, MIME types, decoded image format and content, and enforces a 10 MiB file limit.

Install the base dependencies and start from the project root:

```bat
python -m pip install -r backend\requirements.txt
python backend\app.py
```

Train the local MobileNetV2 model from the project root using the instructions in `docs\MODEL_DOCUMENTATION.md`. The training script writes `backend\models\model.pth`, `class_names.json` and `model_config.json`, plus held-out metrics in `training_results\`. Images and weights are ignored by Git. At startup Flask loads and validates the configured model; without a usable checkpoint it remains available but reports `model_unavailable` rather than returning a fabricated result. Crop-scoped confidence is calibrated on the held-out validation split.

The root `requirements.txt` installs the compatible backend and existing PyTorch training/inference dependencies. If the selected Windows CPU or CUDA `torch` / `torchvision` wheels are unavailable from pip, choose the compatible pair using the official PyTorch selector, then install the remaining entries from `backend\requirements-model.txt`.

The database currently has 13 crop/group entries and 20 disease guides. Add sourced records with `python database\import_data.py --crops C:\data\crops.json --diseases C:\data\diseases.json`. See `database\README.md` for the JSON shape and current citation limitations.

Run backend tests from the project root with `python -m unittest discover -s backend\tests -v`. Success-path tests mock the inference adapter and do not establish model accuracy.
