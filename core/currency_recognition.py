
import re
import logging
import unicodedata

from .ocr_service import extract_text_from_image
from .currency_service import convert_to_inr

logger = logging.getLogger(__name__)

CURRENCY_DATA = {
    "USD": {
        "name": "US Dollar",
        "symbol": "$",
        "country": "United States",
        "keywords": [
            "USD", "UNITED STATES", "FEDERAL RESERVE",
            "US DOLLAR", "US DOLLARS",
        ],
        "denominations": [1, 2, 5, 10, 20, 50, 100],
    },
    "EUR": {
        "name": "Euro",
        "symbol": "â‚¬",
        "country": "Eurozone",
        "keywords": ["EUR", "EURO", "EUROS"],
        "denominations": [5, 10, 20, 50, 100, 200, 500],
    },
    "GBP": {
        "name": "British Pound",
        "symbol": "Â£",
        "country": "United Kingdom",
        "keywords": [
            "GBP", "UNITED KINGDOM", "BANK OF ENGLAND",
            "POUND STERLING", "POUNDS",
        ],
        "denominations": [5, 10, 20, 50],
    },
    "AED": {
        "name": "UAE Dirham",
        "symbol": "Ø¯.Ø¥",
        "country": "United Arab Emirates",
        "keywords": [
            "AED", "UNITED ARAB EMIRATES", "UAE",
            "DIRHAM", "DIRHAMS",
        ],
        "denominations": [5, 10, 20, 50, 100, 200, 500, 1000],
    },
    "SAR": {
        "name": "Saudi Riyal",
        "symbol": "ï·¼",
        "country": "Saudi Arabia",
        "keywords": [
            "SAR", "SAUDI ARABIA", "SAUDI RIYAL",
            "RIYAL", "RIYALS",
        ],
        "denominations": [5, 10, 50, 100, 200, 500],
    },
    "CAD": {
        "name": "Canadian Dollar",
        "symbol": "C$",
        "country": "Canada",
        "keywords": [
            "CAD", "CANADA", "CANADIAN DOLLAR",
            "CANADIAN DOLLARS",
        ],
        "denominations": [5, 10, 20, 50, 100],
    },
    "AUD": {
        "name": "Australian Dollar",
        "symbol": "A$",
        "country": "Australia",
        "keywords": [
            "AUD", "AUSTRALIA", "AUSTRALIAN DOLLAR",
            "AUSTRALIAN DOLLARS",
        ],
        "denominations": [5, 10, 20, 50, 100],
    },
    "JPY": {
        "name": "Japanese Yen",
        "symbol": "Â¥",
        "country": "Japan",
        "keywords": [
            "JPY", "JAPAN", "JAPANESE YEN", "YEN",
            "Ã¦â€”Â¥Ã¦Å“Â¬Ã©Å â‚¬Ã¨Â¡Å’", "Ã¦â€”Â¥Ã¦Å“Â¬Ã©Å â‚¬Ã¨Â¡Å’Ã¥Ë†Â¸", "Ã¦â€”Â¥Ã¦Å“Â¬",
            "Ã¥â€ â€ ", "Ã¥Æ’Ã¥â€ â€ ", "Ã¤Â¸â€¡Ã¥â€ â€ ",
        ],
        "denominations": [1000, 2000, 5000, 10000],
    },
    "CHF": {
        "name": "Swiss Franc",
        "symbol": "CHF",
        "country": "Switzerland",
        "keywords": [
            "CHF", "SWITZERLAND", "SWISS FRANC",
            "SWISS FRANCS",
        ],
        "denominations": [10, 20, 50, 100, 200, 1000],
    },
    "SGD": {
        "name": "Singapore Dollar",
        "symbol": "S$",
        "country": "Singapore",
        "keywords": [
            "SGD", "SINGAPORE", "SINGAPORE DOLLAR",
            "SINGAPORE DOLLARS",
        ],
        "denominations": [2, 5, 10, 50, 100, 1000],
    },
    "INR": {
        "name": "Indian Rupee",
        "symbol": "\u20b9",
        "country": "India",
        "keywords": [
            "INR", "INDIA", "RESERVE BANK OF INDIA",
            "INDIAN RUPEE", "INDIAN RUPEES",
        ],
        "denominations": [10, 20, 50, 100, 200, 500],
    },
}


def normalize_ocr_text(text):
    if not isinstance(text, str):
        return ""

    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_currency(text):
    if not isinstance(text, str) or not text.strip():
        return None

    normalized_text = normalize_ocr_text(text).upper()
    matches = set()

    for code, details in CURRENCY_DATA.items():
        for keyword in details["keywords"]:
            if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", keyword):
                if keyword in normalized_text:
                    matches.add(code)
                    break
                continue

            pattern = (
                r"(?<![A-Z])"
                + re.escape(keyword)
                + r"(?![A-Z])"
            )

            if re.search(pattern, normalized_text):
                matches.add(code)
                break

    # Indian banknote-specific wording.
    # Use multiple phrases together to avoid relying on one generic phrase.
    clean_text = re.sub(
        r"[^A-Z0-9]+",
        " ",
        normalized_text,
    )

    indian_note_phrases = (
        "GUARANTEED BY THE CENTRAL GOVERNMENT" in clean_text
        and "PROMISE TO PAY THE BEARER" in clean_text
        and re.search(r"\bRUPEES?\b", clean_text) is not None
    )

    if indian_note_phrases:
        matches.add("INR")

    if len(matches) != 1:
        return None

    return matches.pop()


def detect_denomination(text, currency_code):
    if not isinstance(text, str):
        return None

    if currency_code not in CURRENCY_DATA:
        return None

    normalized_text = normalize_ocr_text(text).upper()
    normalized_text = normalized_text.replace(",", "")

    supported_values = CURRENCY_DATA[currency_code]["denominations"]
    found_values = set()

    if currency_code == "JPY":
        japanese_values = {
            1000: ["Ã¥Æ’Ã¥â€ â€ ", "Ã¥Â£Â±Ã¥Æ’Ã¥â€ â€ ", "Ã¤Â¸â‚¬Ã¥Æ’Ã¥â€ â€ "],
            2000: ["Ã¤ÂºÅ’Ã¥Æ’Ã¥â€ â€ ", "Ã¥Â¼Æ’Ã¥â€ â€ "],
            5000: ["Ã¤Âºâ€Ã¥Æ’Ã¥â€ â€ ", "Ã¤Â¼Ã¥Æ’Ã¥â€ â€ "],
            10000: ["Ã¤Â¸â‚¬Ã¤Â¸â€¡Ã¥â€ â€ ", "Ã¥Â£Â±Ã¤Â¸â€¡Ã¥â€ â€ ", "Ã¥Ã¥Æ’Ã¥â€ â€ "],
        }

        for value, patterns in japanese_values.items():
            if value in supported_values:
                if any(p in normalized_text for p in patterns):
                    found_values.add(value)

    # Numeric denomination detection
    for value in supported_values:
        pattern = r"(?<!\d)" + str(value) + r"(?!\d)"

        if re.search(pattern, normalized_text):
            found_values.add(value)

    # English denomination detection for Indian banknotes
    if currency_code == "INR":
        clean_text = re.sub(
            r"[^A-Z0-9]+",
            " ",
            normalized_text,
        )

        word_denominations = {
            10: ["TEN"],
            20: ["TWENTY"],
            50: ["FIFTY"],
            100: ["ONE HUNDRED"],
            200: ["TWO HUNDRED"],
            500: ["FIVE HUNDRED"],
        }

        has_rupees = re.search(r"\bRUPEES?\b", clean_text)

        if has_rupees:
            for value, phrases in word_denominations.items():
                if value not in supported_values:
                    continue

                for phrase in phrases:
                    pattern = r"\b" + re.escape(phrase) + r"\b"

                    if re.search(pattern, clean_text):
                        found_values.add(value)
                        break

    if len(found_values) == 1:
        return found_values.pop()

    return None


def recognize_currency_from_text(text):
    text = normalize_ocr_text(text)

    if not text:
        return {
            "success": False,
            "message": "No readable text found in the image.",
            "currency_code": None,
            "currency_name": None,
            "currency_symbol": None,
            "country": None,
            "denomination": None,
            "confidence": None,
            "ocr_text": "",
            "conversion": None,
        }

    currency_code = detect_currency(text)

    if currency_code is None:
        return {
            "success": False,
            "message": (
                "Currency could not be identified unambiguously. "
                "Please upload a clearer image of the banknote."
            ),
            "currency_code": None,
            "currency_name": None,
            "currency_symbol": None,
            "country": None,
            "denomination": None,
            "confidence": None,
            "ocr_text": text,
            "conversion": None,
        }

    details = CURRENCY_DATA[currency_code]
    denomination = detect_denomination(text, currency_code)

    if denomination is None:
        message = (
            "Currency identified, but denomination "
            "could not be determined reliably."
        )
    else:
        message = (
            "Currency and possible denomination identified. "
            "Please verify the banknote."
        )

    return {
        "success": True,
        "message": message,
        "currency_code": currency_code,
        "currency_name": details["name"],
        "currency_symbol": details["symbol"],
        "country": details["country"],
        "denomination": denomination,
        "confidence": None,
        "ocr_text": text,
        "conversion": None,
    }


def analyze_currency_image(image_path):
    try:
        ocr_results = []

        try:
            english_text = extract_text_from_image(
                image_path,
                language="eng",
            )

            if english_text:
                ocr_results.append(english_text)

        except Exception:
            logger.exception("English OCR failed.")

        try:
            japanese_text = extract_text_from_image(
                image_path,
                language="jpn",
            )

            if japanese_text:
                ocr_results.append(japanese_text)

        except Exception:
            logger.warning(
                "Japanese OCR unavailable. "
                "Install the Tesseract jpn language data."
            )

        combined_text = "\n".join(
            str(item) for item in ocr_results
        )

        if not combined_text.strip():
            return recognize_currency_from_text("")

        result = recognize_currency_from_text(combined_text)

        if not result["success"]:
            return result

        if result["denomination"] is None:
            return result

        try:
            conversion = convert_to_inr(
                result["denomination"],
                result["currency_code"],
            )

            result["conversion"] = {
                "amount": str(conversion["amount"]),
                "from_currency": conversion["from_currency"],
                "to_currency": conversion["to_currency"],
                "exchange_rate": str(conversion["exchange_rate"]),
                "converted_amount": str(conversion["converted_amount"]),
                "rate_date": str(conversion["rate_date"]),
            }

            result["message"] = (
                "Currency and possible denomination identified. "
                "INR conversion completed. Please verify the banknote."
            )

        except Exception:
            logger.exception("Currency to INR conversion failed.")

            result["conversion"] = None
            result["message"] = (
                "Currency identified, but INR conversion "
                "is currently unavailable."
            )

        return result

    except Exception:
        logger.exception(
            "International currency image analysis failed."
        )
        raise

