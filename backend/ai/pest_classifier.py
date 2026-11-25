"""Pest model service.

This module deliberately reports unavailable until a real pest checkpoint
and its source-verified class mapping are supplied.
"""

import os
from pathlib import Path


def pest_model_health(model_dir=None):
    model_dir = Path(model_dir or os.environ.get("AGROCARE_PEST_MODEL_DIR", "backend/pest_models"))
    config = model_dir / "model_config.json"
    weights = model_dir / "model.pth"
    if not config.is_file() or not weights.is_file():
        return {
            "status": "not_configured",
            "message": "No trained pest model or source-verified pest class mapping is configured.",
        }
    return {
        "status": "unavailable",
        "message": "Pest model configuration exists, but runtime integration is not yet complete.",
    }
