"""Uncertainty policy for model predictions."""


UNCERTAINTY_MESSAGE = (
    "Unable to confidently identify this crop condition. "
    "Please upload a clearer image or consult an agricultural expert."
)


def apply_uncertainty(result):
    predicted = result["predicted"]
    confidence = float(predicted["confidence"])
    threshold = float(result["confidence_threshold"])
    uncertain = confidence < threshold
    return {
        "uncertain": uncertain,
        "status": "uncertain" if uncertain else ("healthy" if predicted["healthy"] else "diseased"),
        "message": UNCERTAINTY_MESSAGE if uncertain else None,
    }
