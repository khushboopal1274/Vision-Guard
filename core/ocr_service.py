
import pytesseract
from PIL import Image
from pathlib import Path

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def extract_text_from_image(image_path):
    path = Path(image_path)

    if not path.exists():
        raise FileNotFoundError("Image file not found.")

    with Image.open(path) as image:
        image = image.convert("RGB")
        text = pytesseract.image_to_string(
            image,
            lang="eng"
        )

    return text.strip()
