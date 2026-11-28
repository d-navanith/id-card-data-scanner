"""Deterministic Sri Lankan NIC number decoder and validator.

In Sri Lanka, both Old (9 digits + V/X) and New Smart NIC (12 digits) numbers
encode the holder's exact Date of Birth and Sex using a 366-day leap-year calendar:
- Days 001..366 -> Male
- Days 501..866 -> Female (subtract 500 to get day of year)
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from app.models import NICDecodeResult

# Sri Lankan NIC day-of-year calculation always uses a 366-day month length table
# (as if every year were a leap year, with Feb having 29 days).
SL_MONTH_DAYS = [
    (1, 31),
    (2, 29),
    (3, 31),
    (4, 30),
    (5, 31),
    (6, 30),
    (7, 31),
    (8, 31),
    (9, 30),
    (10, 31),
    (11, 30),
    (12, 31),
]

OLD_NIC_PATTERN = re.compile(r"^(\d{2})(\d{3})(\d{4})([VXvx])$")
NEW_NIC_PATTERN = re.compile(r"^(\d{4})(\d{3})(\d{5})$")


def normalize_nic_string(raw: str | None) -> str:
    """Remove spaces, hyphens, and punctuation from an extracted NIC string."""
    if not raw:
        return ""
    cleaned = re.sub(r"[^0-9A-Za-z]", "", raw).upper()
    return cleaned


def decode_sri_lankan_nic(raw_nic: str | None) -> NICDecodeResult:
    """Decode and validate a Sri Lankan Old (10-char) or New (12-digit) NIC number."""
    cleaned = normalize_nic_string(raw_nic)
    if not cleaned:
        return NICDecodeResult(
            is_valid=False,
            notes=["No NIC number provided."],
        )

    old_match = OLD_NIC_PATTERN.match(cleaned)
    new_match = NEW_NIC_PATTERN.match(cleaned)

    if old_match:
        yy, ddd_str, serial, suffix = old_match.groups()
        birth_year = 1900 + int(yy)
        day_code = int(ddd_str)
        nic_format = "Old (9-Digit + V/X)"
        converted_12 = f"{birth_year}{ddd_str}0{serial}"
        converted_old = f"{yy}{ddd_str}{serial}{suffix.upper()}"
    elif new_match:
        yyyy, ddd_str, serial5 = new_match.groups()
        birth_year = int(yyyy)
        if not (1900 <= birth_year <= 2030):
            return NICDecodeResult(
                is_valid=False,
                cleaned_nic=cleaned,
                notes=[f"Invalid birth year ({birth_year}) in 12-digit NIC number."],
            )
        day_code = int(ddd_str)
        nic_format = "New (12-Digit)"
        converted_12 = cleaned
        if 1900 <= birth_year <= 1999 and serial5.startswith("0"):
            converted_old = f"{yyyy[2:]}{ddd_str}{serial5[1:]}V"
        else:
            converted_old = None
    else:
        return NICDecodeResult(
            is_valid=False,
            cleaned_nic=cleaned,
            notes=[
                "NIC does not match Sri Lankan Old (9 digits + V/X) or New (12 digits) format."
            ],
        )

    # Determine sex and day-of-year (1..366)
    if 1 <= day_code <= 366:
        sex = "Male"
        day_of_year = day_code
    elif 501 <= day_code <= 866:
        sex = "Female"
        day_of_year = day_code - 500
    else:
        return NICDecodeResult(
            is_valid=False,
            nic_format=nic_format,
            cleaned_nic=cleaned,
            notes=[f"Invalid day-of-year code ({day_code:03d}) in NIC number."],
        )

    # Convert Sri Lankan 366-day calendar index to month and day
    remaining_days = day_of_year
    month = 1
    day = 1
    for m, days_in_m in SL_MONTH_DAYS:
        if remaining_days <= days_in_m:
            month = m
            day = remaining_days
            break
        remaining_days -= days_in_m

    try:
        dob_date = date(birth_year, month, day)
    except ValueError:
        return NICDecodeResult(
            is_valid=False,
            nic_format=nic_format,
            cleaned_nic=cleaned,
            notes=[
                f"Decoded date ({birth_year:04d}-{month:02d}-{day:02d}) is not a valid calendar date."
            ],
        )

    today = date.today()
    age = today.year - dob_date.year - (
        (today.month, today.day) < (dob_date.month, dob_date.day)
    )

    return NICDecodeResult(
        is_valid=True,
        nic_format=nic_format,
        cleaned_nic=cleaned,
        converted_12_digit_nic=converted_12,
        converted_old_nic=converted_old,
        derived_dob=dob_date.isoformat(),
        derived_sex=sex,
        age=age,
        notes=[
            f"Valid {nic_format} NIC. Decoded DOB: {dob_date.isoformat()}, Sex: {sex}."
        ],
    )
