
from pathlib import Path
import logging

from django.conf import settings

logger = logging.getLogger(__name__)

# YOLO model file project root में रखी होनी चाहिए:
# Vision-Guard/yolov8n.pt
MODEL_PATH = Path(settings.BASE_DIR) / "yolov8n.pt"

_model = None


def load_model():
    """Load YOLO model only once."""
    global _model

    if _model is not None:
        return _model

    try:
        from ultralytics import YOLO

        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                f"YOLO model not found: {MODEL_PATH}"
            )

        _model = YOLO(str(MODEL_PATH))
        logger.info("YOLO model loaded successfully.")
        return _model

    except Exception:
        logger.exception("Could not load YOLO model.")
        raise


def analyze_image(image_path):
    """Detect objects and generate a simple scene description."""

    model = load_model()
    results = model.predict(
        source=str(image_path),
        conf=0.25,
        verbose=False
    )

    objects = []

    for result in results:
        boxes = result.boxes

        if boxes is None:
            continue

        image_width = (
            result.orig_shape[1]
            if result.orig_shape
            else 0
        )

        for box in boxes:
            class_id = int(box.cls[0].item())
            confidence = float(box.conf[0].item())
            label = model.names.get(class_id, str(class_id))

            x1, y1, x2, y2 = [
                float(value)
                for value in box.xyxy[0].tolist()
            ]

            center_x = (x1 + x2) / 2

            if image_width and center_x < image_width / 3:
                position = "left"
            elif image_width and center_x > (image_width * 2 / 3):
                position = "right"
            else:
                position = "center"

            box_width = max(0, x2 - x1)
            box_height = max(0, y2 - y1)
            box_area = box_width * box_height
            image_area = (
                image_width * result.orig_shape[0]
                if image_width and result.orig_shape
                else 0
            )

            area_ratio = (
                box_area / image_area
                if image_area
                else 0
            )

            if area_ratio >= 0.25:
                apparent_size = "large"
            elif area_ratio >= 0.08:
                apparent_size = "medium"
            else:
                apparent_size = "small"

            objects.append({
                "label": label,
                "confidence": round(confidence, 3),
                "position": position,
                "apparent_size": apparent_size,
                "bbox": {
                    "x1": round(x1, 2),
                    "y1": round(y1, 2),
                    "x2": round(x2, 2),
                    "y2": round(y2, 2),
                },
            })

    if objects:
        counts = {}
        for item in objects:
            counts[item["label"]] = (
                counts.get(item["label"], 0) + 1
            )

        description_parts = [
            f"{count} {label}{'s' if count > 1 else ''}"
            for label, count in counts.items()
        ]

        description = (
            "I can see " + ", ".join(description_parts) + "."
        )
    else:
        description = "No objects were detected in this image."

    return {
        "description": description,
        "objects": objects,
        "total_objects": len(objects),
    }
