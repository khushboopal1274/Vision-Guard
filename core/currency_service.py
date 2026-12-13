
import json
import logging

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


logger = logging.getLogger(__name__)

API_BASE_URL = "https://api.frankfurter.dev/v2"


def get_exchange_rate(from_currency, to_currency="INR"):
    """
    Fetch the latest available reference exchange rate.
    """

    if not isinstance(from_currency, str):
        raise ValueError("Invalid source currency code.")

    if not isinstance(to_currency, str):
        raise ValueError("Invalid target currency code.")

    from_currency = from_currency.strip().upper()
    to_currency = to_currency.strip().upper()

    if not from_currency.isalpha() or len(from_currency) != 3:
        raise ValueError("Invalid source currency code.")

    if not to_currency.isalpha() or len(to_currency) != 3:
        raise ValueError("Invalid target currency code.")

    if from_currency == to_currency:
        return {
            "rate": Decimal("1"),
            "date": None,
        }

    url = (
        f"{API_BASE_URL}/rate/"
        f"{from_currency}/{to_currency}"
    )

    request = Request(
        url,
        headers={
            "User-Agent": "Vision-Guard/1.0",
            "Accept": "application/json",
        },
    )

    try:
        with urlopen(request, timeout=15) as response:
            data = json.loads(
                response.read().decode("utf-8"),
                parse_float=Decimal,
            )

        rate = Decimal(str(data["rate"]))

        if not rate.is_finite() or rate <= 0:
            raise ValueError("Invalid exchange rate received.")

        return {
            "rate": rate,
            "date": data.get("date"),
        }

    except HTTPError as error:
        logger.exception("Exchange rate API HTTP error.")

        raise ValueError(
            f"Exchange rate API returned HTTP {error.code}."
        ) from error

    except (URLError, TimeoutError, OSError) as error:
        logger.exception("Exchange rate connection failed.")

        raise ValueError(
            "Could not connect to exchange rate service."
        ) from error

    except (KeyError, InvalidOperation, json.JSONDecodeError) as error:
        logger.exception("Invalid exchange rate API response.")

        raise ValueError(
            "Invalid exchange rate response."
        ) from error


def convert_to_inr(amount, from_currency):
    """
    Convert a foreign currency amount into INR.
    """

    try:
        amount = Decimal(str(amount))

    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError("Invalid currency amount.") from error

    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be greater than zero.")

    if not isinstance(from_currency, str):
        raise ValueError("Invalid source currency code.")

    from_currency = from_currency.strip().upper()

    exchange = get_exchange_rate(
        from_currency,
        "INR",
    )

    converted_amount = (
        amount * exchange["rate"]
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    return {
        "amount": amount,
        "from_currency": from_currency,
        "to_currency": "INR",
        "exchange_rate": exchange["rate"],
        "converted_amount": converted_amount,
        "rate_date": exchange["date"],
    }
