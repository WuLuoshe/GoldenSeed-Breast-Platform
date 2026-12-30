"""Preserve the JSON spelling of measurements until their bounds have been checked."""
import json
from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import BeforeValidator, Field

from .contracts import Strict


class _JSONFloat(float):
    # Keep float semantics for non-measurement fields (including discrete grades).
    def __new__(cls, token):
        number = super().__new__(cls, token)
        number.token = token
        return number


def measurement_json(raw):
    return json.loads(raw, parse_float=_JSONFloat)


class MeasurementInput(Strict):
    @classmethod
    def model_validate_json(cls, json_data, **kwargs):
        try:
            values = measurement_json(json_data)
        except (TypeError, ValueError, RecursionError):
            # Preserve Pydantic's error format for malformed JSON.
            return super().model_validate_json(json_data, **kwargs)
        return cls.model_validate(values, **kwargs)


def measurement(upper: int, lower: int = 0):
    def validate(value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("Measurement must not be a boolean")
        raw = value.token if isinstance(value, _JSONFloat) else value
        if isinstance(raw, (str, Decimal)):
            try:
                number = Decimal(raw)
            except InvalidOperation as exc:
                # Zero stays exact even when the exponent exceeds Decimal's limits.
                mantissa = str(raw).lower().partition("e")[0].strip().lstrip("+-")
                if "0" in mantissa and not mantissa.strip("0."):
                    return value
                raise ValueError("Invalid measurement") from exc
            if not number.is_finite() or not lower <= number <= upper:
                raise ValueError("Measurement outside supported range")
        return value
    return BeforeValidator(validate)


Percent = Annotated[float, Field(ge=0, le=100), measurement(100)]
