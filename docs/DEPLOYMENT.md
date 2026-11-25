# AgroCare Deployment Preparation

## Local Windows

```bat
py -3 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r backend\requirements.txt
python backend\app.py
```

Open `http://127.0.0.1:5000`.

## Optional model runtime

Install PyTorch and torchvision using a compatible official wheel pair for the selected Python and hardware. The CPU-only environment in this workspace can use:

```bat
python -m pip install -r backend\requirements-model.txt
```

No model will be inferred until `backend/models/model_config.json`, `backend/models/class_names.json` and a matching state dictionary exist.

## Docker

```bat
docker build -t agrocare .
docker run --rm -p 8000:8000 -v "%CD%\database:/app/database" agrocare
```

Model weights and datasets must be mounted or downloaded outside the image and must not be committed to Git.

## Production requirements

The current application is suitable for local development but not public production until authentication, CSRF protection, rate limiting, private history access, TLS termination and role authorization are implemented. Run the Flask development server only on a trusted local network.
