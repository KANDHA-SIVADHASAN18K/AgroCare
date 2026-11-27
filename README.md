# AgroCare

AgroCare is a responsive crop-health education app built with the existing HTML/CSS/JavaScript frontend, Flask API and SQLite catalogue. It includes searchable crop guides, symptom guidance, secure leaf-image upload, detection history, a dashboard and a configurable PyTorch MobileNetV2 inference integration.

**AI detection is enabled only after a real model has been trained locally.** Use the dataset and training commands below to acquire PlantVillage, prepare separate splits and train the existing PyTorch MobileNetV2 integration. Until the resulting weights and validation-derived configuration exist, the API reports that detection is unavailable and never invents a prediction. Dataset files, trained weights and generated metrics are excluded from Git.

AgroCare is educational, not a confirmed field diagnosis. Similar symptoms can have different causes. For treatment decisions, consult a local agricultural extension service and follow applicable regulations. This app does not recommend pesticide products or dosages.

## Existing architecture and data

- `frontend/index.html` and `frontend/src/` provide the single-page HTML/CSS/JavaScript interface.
- `backend/app.py` serves the frontend and JSON endpoints using Flask.
- `database/agrocare.db` is the persistent SQLite catalogue; the crop and disease seed files are imported non-destructively at startup.
- Existing disease rows are retained; initialization only creates missing tables and adds missing seed rows.
- `backend/inference.py` loads the trained PyTorch MobileNetV2 checkpoint and its ordered class mapping when the Flask application starts.
- The database includes the existing crop and disease guides plus PlantVillage crop names needed to select supported model classes. Classes without a matching, sourced disease guide receive cautious generic guidance rather than fabricated disease details.
- Crop records use scientific names and common aliases where recorded, with botanical references to Kew Plants of the World Online (the pulses group cites FAO). The existing disease seed does not contain per-disease references; the API and UI disclose that gap instead of claiming verification.

## Crop and disease catalog import

Crop search is database-backed (`GET /api/crops?q=...&limit=20&offset=0`), searches names, aliases, categories and scientific-name substrings, and returns at most 50 records per page. `crop_aliases`, `diseases`, `disease_references` and the many-to-many `crop_diseases` table support aliases and cross-crop diseases.

No verified 1,000-record crop or larger sourced disease dataset was present in the repository, so AgroCare does **not** make that count up. Add a sourced JSON array with this command (duplicate crop names/IDs and disease IDs are ignored; malformed or unknown crop relationships fail with an error):

```bat
python database\import_data.py --crops C:\data\crops.json --diseases C:\data\diseases.json
```

Crop objects must include `id`, `name`, `category`, `source`, `source_url`, and optional `scientific_name` and `aliases`. Disease objects use the keys in `database/seed/diseases.json`, may set `crops` to multiple canonical crop names, and must include a `source` label and at least one `references` entry of `{ "title": "...", "url": "https://...", "note": "..." }`; `scientificName` and `visualSymptoms` are optional. Import crops before diseases when running the commands separately. Re-run the command safely to add records; existing records are not overwritten.

## Windows setup (Command Prompt)

From the repository folder in VS Code's integrated terminal (`cmd.exe`):

```bat
py -3 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts\download_datasets.py --dataset plantvillage --dataset plantdoc
python scripts\validate_datasets.py datasets\plantvillage\raw\raw\color --output datasets\plantvillage\source-validation.json
python scripts\prepare_datasets.py
python scripts\train_disease_model.py --data-dir datasets\plantvillage --epochs 10 --batch-size 32
python backend\app.py
```

Open **http://127.0.0.1:5000**. Keep the terminal open while using AgroCare; press `Ctrl+C` to stop the server. If the Python launcher is unavailable, replace `py -3` with `python`.

The root `requirements.txt` includes the Flask app and the existing PyTorch MobileNetV2 training/inference dependencies. The app binds to `127.0.0.1` by default and does not enable Flask debug mode. Optional environment variables:

```bat
set AGROCARE_MODEL_DIR=C:\path\to\agrocare-model
set FLASK_HOST=127.0.0.1
set FLASK_PORT=5000
```

Run the included launcher with:

```bat
run_agrocare.bat
```

## Dataset, model training and results

The local source, licence notes, download fallback and validation procedure are documented in [docs/DATASET_DOCUMENTATION.md](docs/DATASET_DOCUMENTATION.md). PlantVillage images are not committed. The source repository reports 54,306 images; use the local validation and split manifests for actual readable image counts.

The existing model architecture is **PyTorch MobileNetV2** rather than TensorFlow/Keras; it is retained because the Flask inference adapter already uses PyTorch. Training uses torchvision ImageNet weights, image augmentation, early stopping, fine-tuning of the final feature blocks and a validation-calibrated confidence threshold. It evaluates the independent test split and writes:

- `backend\models\model.pth`, `class_names.json` and `model_config.json`
- `training_results\accuracy.png`, `loss.png` and `confusion_matrix.png`
- `training_results\evaluation_report.txt`, `evaluation_report.json` and `training_history.json`

These are local generated files. **Do not report model accuracy unless training actually completed and the local test report exists.** See [docs/MODEL_DOCUMENTATION.md](docs/MODEL_DOCUMENTATION.md) for retraining, CPU/GPU, class mappings and calibration details. The model recognizes only the dataset classes. It cannot reliably reject unrelated photos without suitable negative examples and validation. When a predicted class has no curated disease guide in the database, AgroCare states that limitation and returns general safety guidance.

## Run and test

Start the backend as above, then:

- Dashboard: http://127.0.0.1:5000/#dashboard
- Detection: http://127.0.0.1:5000/#detect
- API health: http://127.0.0.1:5000/api/health
- Disease catalogue: http://127.0.0.1:5000/api/diseases

Run the focused automated backend suite from the repository root:

```bat
python -m unittest discover -s backend\tests -v
```

These tests verify upload validation, unavailable-model behavior, database/history/dashboard handling, uncertainty threshold handling, generic guidance for unmapped model classes, dataset image validation, exact-duplicate exclusion, leaf-group split integrity, confidence-threshold fallback and deletion. The API success-path tests use a test-only mocked inference adapter to validate persistence and response wiring; they do **not** validate model accuracy. Use the local test evaluation report for measured model metrics after training.

## API

All detection requests use `multipart/form-data`. The `image` file and `crop` field are required; `save_image=true` opts into saving the uploaded image, and is false by default.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | SQLite catalogue and model readiness |
| `GET` | `/api/dashboard` | Crop/disease totals and genuine saved-result statistics |
| `GET` | `/api/crops?q=...&limit=20&offset=0` | Paginated crop search with scientific names and aliases |
| `GET` | `/api/diseases?crop=...&category=...&q=...` | Search/filter disease catalogue |
| `GET` | `/api/diseases/<id>` | One disease guide |
| `POST` | `/api/symptom-guidance` | Educational crop/symptom guide matches |
| `POST` | `/api/predict` | Validate uploaded image, run configured model and return the disease prediction and confidence |
| `POST` | `/api/detection` | Backward-compatible alias for `/api/predict` |
| `GET` | `/api/history?limit=50` | Recent saved detections (maximum 100) |
| `DELETE` | `/api/history/<id>` | Delete a history row and any opted-in image |
| `GET` | `/api/history/<id>/report.pdf` | Download a PDF report for a saved detection |
| `GET` | `/api/uploads/<filename>` | Retrieve an image explicitly saved with a detection |

Example requests in Windows Command Prompt:

```bat
curl.exe http://127.0.0.1:5000/api/health
curl.exe "http://127.0.0.1:5000/api/diseases?crop=Mango"
curl.exe -F "image=@C:\images\mango-leaf.jpg" -F "crop=Mango" -F "save_image=false" http://127.0.0.1:5000/api/predict
curl.exe http://127.0.0.1:5000/api/history
```

Current health response when model files have not been added:

```json
{
  "status": "ok",
  "database": {
    "status": "ok",
    "engine": "sqlite",
    "crop_count": 27,
    "disease_count": 24
  },
  "model": {
    "status": "not_configured",
    "message": "No trained crop-disease model is configured."
  }
}
```

With the same unconfigured model, a valid image request returns:

```http
HTTP/1.1 503 SERVICE UNAVAILABLE
Content-Type: application/json
```

```json
{
  "error": "model_unavailable",
  "message": "Image detection is unavailable. Configure a trained, validated model before analyzing images."
}
```

An image request without a usable model returns HTTP `503` with an `error` code and a clear message; it does not save a result. A successful response contains the actual model's `detection_id`, `crop`, `predicted_disease`, `status` (`healthy`, `diseased` or `uncertain`), `confidence`, `confidence_threshold`, `top_predictions`, catalogue guidance when available, and an `image_url` only when the image was explicitly saved. Confidence is not a calibrated probability of field diagnosis.

## Dashboard, history, language and privacy

- The dashboard totals are calculated from SQLite. Recent detections counts saved results from the last 7 days. Healthy/diseased totals include only saved, above-threshold model results; uncertain results are counted in total detections but excluded from those two totals.
- Images are validated and processed in memory and are not retained by default. Opt in to save an image when analyzing; removing its history entry also deletes the saved file.
- History and saved uploads are local to the SQLite installation. This application does not implement accounts or per-farmer access control; do not expose an unauthenticated instance to a public network.
- English and Tamil UI controls and detection/dashboard/history workflows are available from the language selector. Existing disease-catalogue content is currently authored in English and is not automatically translated.
- PDF files contain the saved detection and available catalogue guidance. They are educational records, not diagnostic certificates.

## Project layout

```text
backend/
  app.py                         Flask routes, SQLite setup, upload/history/report APIs
  inference.py                   Lazy MobileNetV2 inference adapter
  requirements.txt               Core backend, Pillow and PDF dependencies
  requirements-model.txt         Optional PyTorch/torchvision dependencies
  model_config.example.json      Model configuration template
  class_names.example.json       Ordered class-mapping template
  tests/test_app.py              API and database tests
database/
  agrocare.db                    Persistent local database (ignored by Git)
  schema.sql                     Reference schema
  import_data.py                 Validated JSON crop/disease importer
  seed/crops.json                Sourced crop names, taxonomy and aliases

  seed/diseases.json             Non-destructive initial disease catalogue
frontend/
  index.html                     Single-page application shell
  src/main.js                    Routing, UI, bilingual controls and API calls
  src/styles/global.css          Responsive styling
```

## Additional workflows and honest limitations

- Dataset acquisition and validation: `scripts/download_datasets.py`, `scripts/validate_datasets.py`, `scripts/check_duplicates.py`, `scripts/prepare_datasets.py`
- Reproducible disease training: `scripts/train_disease_model.py`
- Independent-test evaluation: `scripts/evaluate_models.py`
- Pest status: `GET /api/pests/status`; no pest model is configured.
- Weather: `GET /api/weather/risk?latitude=<value>&longitude=<value>&crop=<name>` using Open-Meteo.
- Weather risk is not calculated until crop-specific, source-verified thresholds are configured.
- Authentication, expert validation and geospatial reporting schemas are prepared, but production authorization is not yet implemented.
- The homepage is served at `/`; direct page routes include `/about`, `/services`, `/detect`, `/pest-detection`, `/weather`, `/crop-guidance`, `/history`, `/contact`, `/login`, `/register`, and `/dashboard`. Pest identification and account access are clearly marked unavailable until implemented.
- See `docs/PROJECT_AUDIT.md`, `docs/DATASET_DOCUMENTATION.md`, `docs/MODEL_DOCUMENTATION.md`, and `docs/DEPLOYMENT.md`.
