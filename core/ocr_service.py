
import os
import logging
import shutil
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps, ImageEnhance, ImageFilter

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent


# ==================================================
# TESSERACT EXECUTABLE
# ==================================================

TESSERACT_PATH = os.getenv("TESSERACT_CMD", "").strip()

if TESSERACT_PATH and Path(TESSERACT_PATH).is_file():
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
else:
    detected = shutil.which("tesseract")

    if detected:
        pytesseract.pytesseract.tesseract_cmd = detected
    else:
        windows_path = Path(
            r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        )

        if windows_path.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(windows_path)


# ==================================================
# TESSDATA
# ==================================================

configured_tessdata = os.getenv("TESSDATA_DIR", "").strip()

TESSDATA_CANDIDATES = []

if configured_tessdata:
    TESSDATA_CANDIDATES.append(Path(configured_tessdata))

TESSDATA_CANDIDATES.extend([
    BASE_DIR / "tessdata",
    Path("/usr/share/tesseract-ocr/5/tessdata"),
    Path("/usr/share/tesseract-ocr/4.00/tessdata"),
    Path("/usr/share/tesseract-ocr/tessdata"),
])

TESSDATA_DIR = next(
    (p for p in TESSDATA_CANDIDATES if p.is_dir()),
    None
)

if TESSDATA_DIR:
    os.environ["TESSDATA_PREFIX"] = str(TESSDATA_DIR)


# ==================================================
# IMAGE PREPROCESSING
# ==================================================

def preprocess_image(image):
    image = ImageOps.exif_transpose(image)
    image = image.convert("RGB")
    image = ImageOps.grayscale(image)

    # Enlarge image for better character recognition
    width, height = image.size
    image = image.resize((width * 2, height * 2))

    image = ImageEnhance.Contrast(image).enhance(1.8)
    image = ImageEnhance.Sharpness(image).enhance(1.5)
    image = image.filter(ImageFilter.SHARPEN)

    return image


# ==================================================
# OCR TEXT EXTRACTION
# ==================================================

def extract_text_from_image(image_path, language="eng"):

    try:
        image_path = Path(image_path)

        if not image_path.is_file():
            raise FileNotFoundError(
                f"Image not found: {image_path}"
            )

        if not pytesseract.pytesseract.tesseract_cmd:
            raise FileNotFoundError(
                "Tesseract executable not found."
            )

        if TESSDATA_DIR is None:
            raise FileNotFoundError(
                "Tesseract tessdata directory not found."
            )

        languages = [
            lang.strip() for lang in language.split("+")
        ]

        for lang in languages:
            if not lang:
                raise ValueError("Invalid OCR language.")

            if not (TESSDATA_DIR / f"{lang}.traineddata").is_file():
                raise FileNotFoundError(
                    f"Missing OCR language: {lang}"
                )

        with Image.open(image_path) as source:
            image = preprocess_image(source)

            # PSM 3 performed best in the actual currency test.
            config = "--oem 3 --psm 3"

            extracted_text = pytesseract.image_to_string(
                image,
                lang=language,
                config=config
            )

        return extracted_text.strip()

    except Exception:
        logger.exception("OCR text extraction failed.")
        raise
