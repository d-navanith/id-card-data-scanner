"""Pydantic schemas for ID Card Front, Smart NIC Backside & Old NIC Backside Extraction."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class ExtractedFrontFields(BaseModel):
    """Structured output schema for Front side, Smart NIC Backside, and Old NIC Backside of a Sri Lankan ID card."""

    model_config = ConfigDict(extra="forbid")

    is_id_card: bool = Field(
        description="True if the image is a Sri Lankan National Identity Card (Old NIC Front/Back or Smart NIC Front/Back) or Driving Licence."
    )
    document_type: Literal[
        "Smart NIC",
        "Smart NIC (Backside)",
        "Old NIC",
        "Old NIC (Backside)",
        "Driving Licence",
        "Unknown",
    ] = Field(
        default="Unknown",
        description="Type of Sri Lankan ID card detected in the image."
    )
    card_side: Literal["Front", "Back", "Unknown"] = Field(
        default="Front",
        description="Whether this image shows the Front side or Back side of the ID card."
    )
    id_card_no: str | None = Field(
        default=None,
        description="The Sri Lankan NIC / ID card number or serial number if visible (e.g. 200285701548, 923404783V, F9G06M24 - N, or E 7712964)."
    )
    name: str | None = Field(
        default=None,
        description="Full name of the cardholder in English uppercase."
    )
    name_native: str | None = Field(
        default=None,
        description="Full name in original Sinhala or Tamil script (නම / பெயர்) if visible on the card, otherwise null."
    )
    other_names: str | None = Field(
        default=None,
        description="Other names (වෙනත් නම් / வேறு பெயர்கள்) if present on an Old NIC backside, otherwise null."
    )
    date_of_birth: str | None = Field(
        default=None,
        description="Date of birth (උපත / பிறந்தது) normalized to YYYY-MM-DD format if visible on the card, otherwise null."
    )
    birth_place: str | None = Field(
        default=None,
        description="Place of birth (උපන් ස්ථානය / பிறப்பிடம் / දීය) in Sinhala and/or English if visible on a Smart NIC Backside or Old NIC Backside, otherwise null."
    )
    date_of_issue: str | None = Field(
        default=None,
        description="Date of issue (නිකුත් කළ දිනය / வழங்கப்பட்ட திகதி) normalized to YYYY-MM-DD if visible on a Smart NIC Backside or Front, otherwise null."
    )
    occupation: str | None = Field(
        default=None,
        description="Occupation / Profession (රැකියාව / தொழில்) in Sinhala and/or English if visible on an Old NIC backside, otherwise null."
    )
    address: str | None = Field(
        default=None,
        description="Residential Address (ලිපිනය / පදිංචිය / முகவரி) in English if visible on the card, otherwise null."
    )
    address_native: str | None = Field(
        default=None,
        description="Residential Address (ලිපිනය / පදිංචිය) in original Sinhala or Tamil script if visible on the card, otherwise null."
    )
    sex: Literal["Male", "Female"] | None = Field(
        default=None,
        description="Sex / Gender ('Male' or 'Female') if visible on the card, otherwise null."
    )
    sex_native: str | None = Field(
        default=None,
        description="Sex in Sinhala script ('පුරුෂ' for Male, 'ස්ත්‍රී' for Female) if visible."
    )
    confidence: float = Field(
        default=0.95,
        ge=0.0,
        le=1.0,
        description="Overall confidence score between 0.0 and 1.0."
    )


class NICDecodeResult(BaseModel):
    """Deterministic mathematical decoding of a Sri Lankan NIC number."""

    is_valid: bool = False
    nic_format: Literal["Old (9-Digit + V/X)", "New (12-Digit)", "Backside Serial", "Invalid"] = "Invalid"
    cleaned_nic: str | None = None
    converted_12_digit_nic: str | None = None
    converted_old_nic: str | None = None
    derived_dob: str | None = None
    derived_sex: Literal["Male", "Female"] | None = None
    age: int | None = None
    notes: list[str] = Field(default_factory=list)


class FrontScanResponse(BaseModel):
    """Complete API response for an ID card scan (Front Side, Smart NIC Backside, and Old NIC Backside)."""

    success: bool = True
    document_type: str = "Unknown"
    card_side: str = "Front"
    name: str = ""
    name_native: str = ""
    other_names: str = ""
    date_of_birth: str = ""
    sex: str = ""
    sex_native: str = ""
    id_card_no: str = ""
    address: str = ""
    address_native: str = ""
    birth_place: str = ""
    date_of_issue: str = ""
    occupation: str = ""
    nic_decode: NICDecodeResult
    confidence: float = 0.0
    extraction_source: str = "local_ocr"
    warnings: list[str] = Field(default_factory=list)
    processing_time_ms: int = 0
