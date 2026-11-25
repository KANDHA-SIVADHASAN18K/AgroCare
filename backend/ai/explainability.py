"""Grad-CAM utilities for the MobileNetV2 disease classifier."""

import base64
from io import BytesIO

import numpy as np
from PIL import Image


def gradcam_overlay(predictor, image_bytes, target_index=None):
    """Generate a Grad-CAM PNG overlay or raise a clear integration error."""
    try:
        import torch
        import torchvision.transforms.functional as F
    except (ImportError, OSError, RuntimeError) as error:
        raise RuntimeError("Grad-CAM requires PyTorch and torchvision.") from error

    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    tensor = predictor.transform(image).unsqueeze(0)
    tensor.requires_grad_(True)

    activations = []
    gradients = []
    handle_forward = predictor.model.features[-1].register_forward_hook(
        lambda module, inputs, output: activations.append(output)
    )
    handle_backward = predictor.model.features[-1].register_full_backward_hook(
        lambda module, grad_input, grad_output: gradients.append(grad_output[0])
    )
    try:
        output = predictor.model(tensor)
        class_index = int(output.argmax(1).item()) if target_index is None else int(target_index)
        predictor.model.zero_grad(set_to_none=True)
        output[0, class_index].backward()
        pooled = gradients[0].mean(dim=(2, 3), keepdim=True)
        cam = (pooled * activations[0]).sum(dim=1).squeeze()
        cam = torch.relu(cam)
        cam -= cam.min()
        if cam.max() > 0:
            cam /= cam.max()
        heatmap = cam.detach().cpu().numpy()
    finally:
        handle_forward.remove()
        handle_backward.remove()

    heatmap_image = Image.fromarray(np.uint8(255 * heatmap), mode="L").resize(
        image.size, resample=Image.Resampling.BILINEAR
    )
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots()
    axis.imshow(image)
    axis.imshow(np.asarray(heatmap_image), cmap="jet", alpha=0.45)
    axis.axis("off")
    buffer = BytesIO()
    figure.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0)
    plt.close(figure)
    buffer.seek(0)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return {"data_uri": f"data:image/png;base64,{encoded}", "disclaimer": "Visual model attention only; not a confirmed diagnosis."}
