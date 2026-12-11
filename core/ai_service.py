
from pathlib import Path
from ultralytics import YOLO

# YOLO model
MODEL_PATH = "yolov8n.pt"
_model = None


def get_model():
    global _model

    if _model is None:
        _model = YOLO(MODEL_PATH)

    return _model


def get_object_position(x_center, image_width):
    """Find whether an object is on the left, center or right."""

    relative_position = x_center / image_width

    if relative_position < 0.35:
        return "left"

    elif relative_position > 0.65:
        return "right"

    return "center"


def get_apparent_size(box_area, image_area):
    """
    Describe how much of the image an object occupies.
    This is NOT a real-world distance measurement.
    """

    ratio = box_area / image_area

    if ratio > 0.25:
        return "large in the camera view"

    elif ratio > 0.08:
        return "medium in the camera view"

    return "small in the camera view"


def analyze_image(image_path):

    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError("Image file not found.")

    model = get_model()

    results = model.predict(
        source=str(image_path),
        conf=0.25,
        verbose=False
    )

    detected_objects = []

    for result in results:

        image_height, image_width = result.orig_shape
        image_area = image_width * image_height

        for box in result.boxes:

            class_id = int(box.cls[0])
            label = result.names[class_id]
            confidence = float(box.conf[0])

            x1, y1, x2, y2 = [
                float(value) for value in box.xyxy[0].tolist()
            ]

            x_center = (x1 + x2) / 2
            box_area = max(0, x2 - x1) * max(0, y2 - y1)

            position = get_object_position(
                x_center,
                image_width
            )

            apparent_size = get_apparent_size(
                box_area,
                image_area
            )

            detected_objects.append({
                "label": label,
                "confidence": round(confidence, 3),
                "position": position,
                "apparent_size": apparent_size,
                "bbox": {
                    "x1": round(x1, 1),
                    "y1": round(y1, 1),
                    "x2": round(x2, 1),
                    "y2": round(y2, 1)
                }
            })

    if detected_objects:

        descriptions = []

        for item in detected_objects:

            sentence = (
                f"{item['label']} detected "
                f"on the {item['position']}"
            )

            descriptions.append(sentence)

        description = ". ".join(descriptions) + "."

    else:

        description = (
            "No recognizable objects were detected. "
            "Please try another image."
        )

    return {
        "description": description,
        "objects": detected_objects,
        "total_objects": len(detected_objects)
    }
