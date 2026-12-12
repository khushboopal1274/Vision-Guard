
import os
import logging
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps, ImageEnhance

logger = logging.getLogger(__name__)

# Tesseract path: environment variable preferred,
# otherwise use the common Windows installation path.
TESSERACT_PATH = os.environ.get("TESSERACT_CMD")

if TESSERACT_PATH:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
else:
    windows_path = Path(
        r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )

    if windows_path.exists():
        pytesseract.pytesseract.tesseract_cmd = str(windows_path)


def extract_text_from_image(image_path, language="eng"):
    """
    Extract readable text from an image using Tesseract OCR.
    Returns extracted text as a string.
    """

    try:
        image_path = Path(image_path)

        if not image_path.exists():
            raise FileNotFoundError(
                f"Image file not found: {image_path}"
            )

        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGB")

            # Improve contrast and readability before OCR.
            image = ImageOps.grayscale(image)
            image = ImageEnhance.Contrast(image).enhance(1.5)

            extracted_text = pytesseract.image_to_string(
                image,
                lang=language,
                config="--psm 6"
            )

        return extracted_text.strip()

    except Exception:
        logger.exception("OCR text extraction failed.")
        raise
