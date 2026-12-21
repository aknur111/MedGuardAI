"""The patient's own profile data and the rules that apply to it (FR-04)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Patient

# One message for both, so that registration does not reveal which of the two is taken.
DUPLICATE = "An account with this login or phone number already exists"


def normalise_phone(value: str) -> str:
    """Keep the digits; a leading 8 of a Kazakhstan number is the same as +7."""
    if any(ch not in "0123456789+()- " for ch in value):
        raise ValueError("The phone number has unexpected characters")
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    if not 10 <= len(digits) <= 15:
        raise ValueError("The phone number must have 10 to 15 digits")
    return "+" + digits


def phone_is_taken(session: Session, phone: str, except_patient: int | None = None) -> bool:
    # Stored numbers may contain spaces, so only the digits are compared.
    digits = func.regexp_replace(Patient.phone, "[^0-9]", "", "g")
    query = select(Patient.id).where(digits == phone.lstrip("+"))
    if except_patient is not None:
        query = query.where(Patient.id != except_patient)
    return session.scalar(query.limit(1)) is not None


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    birth_date: date
    sex: Literal["f", "m"]
    phone: str = Field(max_length=32)

    @field_validator("full_name")
    @classmethod
    def name_is_not_blank(cls, value: str) -> str:
        if len(value.strip()) < 2:
            raise ValueError("The name is too short")
        return value.strip()

    @field_validator("birth_date")
    @classmethod
    def birth_date_is_plausible(cls, value: date) -> date:
        if not date(1900, 1, 1) <= value <= date.today():
            raise ValueError("The date of birth is not plausible")
        return value

    @field_validator("phone")
    @classmethod
    def phone_is_normalised(cls, value: str) -> str:
        return normalise_phone(value)
