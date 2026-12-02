"""Extraction service for Sri Lankan ID cards (Front Side, Backside, and Combined Front+Back).

Strictly filters extracted fields based on the detected side:
1. Front Side ("Front"):
   - Populates ONLY Front fields: Name, Date of Birth, Sex, ID Card No.
   - Clears Backside fields (Address, Birth Place, Date of Issue) so no stale/wrong data leaks in.
2. Backside ("Back"):
   - Smart NIC Backside: Populates ONLY Backside fields: Address (En + Si), Date of Issue, Birth Place, Serial Code.
     Clears Name, Date of Birth, and Sex.
   - Old NIC Backside ("නම, ස්ත්‍රී / පුරුෂ, උපත, පදිංචිය"): Populates Name (En + Si), Sex (En + Si), DOB, Birth Place, Address (En + Si), Serial No.
3. Combined Front & Back in one PNG/JPG/PDF ("Both"):
   - Populates ALL Front and Backside fields together!
"""

from __future__ import annotations

import base64
import os
import time
from datetime import datetime

from app.image_service import PreparedImage
from app.local_ocr_service import extract_with_local_ocr
from app.models import ExtractedFrontFields, FrontScanResponse
from app.name_segmenter import normalize_sri_lankan_full_name
from app.nic_validator import decode_sri_lankan_nic, normalize_nic_string
from app.sinhala_transliterator import transliterate_english_name_to_sinhala

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

EXTRACTION_PROMPT = """
You are an expert OCR and Document Intelligence specialist for Sri Lankan Identification Cards:
- New Smart National Identity Card (Front side, Backside, or Both sides in one image/PDF)
- Old Laminated National Identity Card (Front side, Backside, or Both sides in one image/PDF)
- Sri Lankan Driving Licence

First determine `card_side`:
- "Front" if ONLY the Front side of the card is shown.
- "Back" if ONLY the Back side of the card is shown.
- "Both" if BOTH the Front and Back sides of the card are visible in the image.

Strict Side-Filtering Rules:
1. When `card_side` is "Front":
   - Extract ONLY front-side details (`id_card_no`, `name`, `name_native`, `date_of_birth`, `sex`, `sex_native`).
   - Return null for `address`, `address_native`, `birth_place`, `date_of_issue`.
2. When `card_side` is "Back" and `document_type` is "Smart NIC (Backside)":
   - Extract ONLY backside details (`address`, `address_native`, `date_of_issue`, `birth_place`, and top-right serial `id_card_no`).
   - Return null for `name`, `name_native`, `date_of_birth`, `sex`, `sex_native`.
3. When `card_side` is "Back" and `document_type` is "Old NIC (Backside)":
   - Read ONLY the exact characters visibly written/printed on the card (NEVER guess or alter Sinhala spelling/pronunciation: pay close attention to `්` al-lakuna vs full vowel, `ල` vs `ළ`, `න` vs `ණ`, short `ු`/`ැ` vs long `ූ`/`ෑ`, e.g. `කංකානමලාගේ` vs `කංකානම්ලාගේ`, `පුරවාරාමය` vs `පූර්වාරාමය`).
   - If the `වෙනත් නම්` label is crossed out, line 2 continues the holder's full `නම` — combine it into `name_native` and `name`.
   - Extract `name`, `name_native` (නම), `other_names` (වෙනත් නම්), `sex`/`sex_native` (ස්ත්‍රී/පුරුෂ — remember the crossed-out word is the NON-applicable gender!), `date_of_birth` (උපත), `birth_place` (දීය), `occupation` (රැකියාව), `address`/`address_native` (පදිංචිය), and bottom serial `id_card_no`.
4. When `card_side` is "Both":
   - Extract and combine ALL front-side AND back-side fields together.
""".strip()


def normalize_date_string(raw_date: str | None) -> str:
    """Normalize common Sri Lankan ID date formats (DD/MM/YYYY, YYYY.MM.DD, etc.) to YYYY-MM-DD."""
    if not raw_date:
        return ""
    cleaned = raw_date.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return cleaned


def extract_with_gemini(image: PreparedImage, api_key: str, model_name: str | None = None) -> ExtractedFrontFields:
    """Call Gemini Interactions API with structured output and automatic resilience fallback."""
    from google import genai

    primary = (model_name or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip() or DEFAULT_GEMINI_MODEL
    if primary.startswith(("gemini-2.5", "gemini-2.0", "gemini-1.5")):
        primary = DEFAULT_GEMINI_MODEL

    models_to_try = [primary] + [
        m
        for m in ("gemini-3-flash-preview", "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
        if m != primary
    ]
    client = genai.Client(api_key=api_key)
    b64_image = base64.b64encode(image.data).decode("utf-8")

    last_exc: Exception | None = None
    for candidate_model in models_to_try:
        try:
            interaction = client.interactions.create(
                model=candidate_model,
                input=[
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {
                        "type": "image",
                        "data": b64_image,
                        "mime_type": image.mime_type,
                    },
                ],
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": ExtractedFrontFields.model_json_schema(),
                },
                store=False,
            )
            if interaction.output_text:
                return ExtractedFrontFields.model_validate_json(interaction.output_text)
            last_exc = RuntimeError(f"{candidate_model} returned an empty response.")
        except Exception as exc:
            last_exc = exc
            err_s = str(exc).upper()
            if not any(k in err_s for k in ("503", "UNAVAILABLE", "429", "404", "NOT_FOUND")):
                raise

    raise last_exc or RuntimeError("Gemini extraction failed.")


def scan_id_card_front(
    image: PreparedImage,
    api_key: str | None = None,
    filename_hint: str = "",
) -> FrontScanResponse:
    """Run extraction on a prepared ID card image (Front, Back, or Combined Front+Back)."""
    start_time = time.perf_counter()
    warnings: list[str] = []

    if image.is_blurry:
        warnings.append(
            f"Image appears slightly blurry (sharpness score: {image.blur_score}). Please verify extracted characters."
        )

    effective_key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()

    extracted: ExtractedFrontFields | None = None
    extraction_source = "local_ocr"

    if effective_key:
        try:
            extracted = extract_with_gemini(image=image, api_key=effective_key)
            extraction_source = "gemini"
        except Exception as exc:
            warnings.append(f"Gemini API error ({exc}); switched automatically to Built-in Local OCR.")

    if extracted is None:
        extracted = extract_with_local_ocr(image.data)
        extraction_source = "local_ocr"

    raw_id = (extracted.id_card_no or "").strip()
    # Extract primary NIC token if combined like "200285701548 (F9G06M24 - N)"
    primary_nic_token = raw_id.split("(")[0].strip()
    cleaned_nic = normalize_nic_string(primary_nic_token)
    nic_decode = decode_sri_lankan_nic(cleaned_nic)

    if nic_decode.is_valid and "(" not in raw_id:
        final_id_no = nic_decode.cleaned_nic or cleaned_nic
    else:
        final_id_no = raw_id

    doc_type = extracted.document_type
    card_side = extracted.card_side

    final_name = normalize_sri_lankan_full_name((extracted.name or "").strip())
    final_name_native = (extracted.name_native or "").strip()
    # Automatically populate Sinhala Name (නම) whenever English Name is extracted and Sinhala Name is blank!
    if final_name and not final_name_native:
        final_name_native = transliterate_english_name_to_sinhala(final_name)
    final_other_names = (extracted.other_names or "").strip()
    final_dob = normalize_date_string(extracted.date_of_birth)
    final_sex = (extracted.sex or "").strip()
    final_sex_native = (extracted.sex_native or "").strip()
    if not final_sex_native and final_sex:
        final_sex_native = "පුරුෂ" if final_sex.lower() == "male" else ("ස්ත්‍රී" if final_sex.lower() == "female" else "")

    final_address = (extracted.address or "").strip()
    final_address_native = (extracted.address_native or "").strip()
    final_birth_place = (extracted.birth_place or "").strip()
    final_date_of_issue = normalize_date_string(extracted.date_of_issue)
    final_occupation = (extracted.occupation or "").strip()

    # STRICT SIDE FILTERING:
    # 1. If Front Side Only -> Never output Backside fields (Address, Birth Place, Date of Issue)
    if card_side == "Front":
        final_address = ""
        final_address_native = ""
        final_birth_place = ""
        final_date_of_issue = ""
        final_occupation = ""
    # 2. If New Smart NIC Backside Only -> Never output Front-side fields (Name, DOB, Sex)
    elif card_side == "Back" and doc_type == "Smart NIC (Backside)":
        final_name = ""
        final_name_native = ""
        final_dob = ""
        final_sex = ""
        final_sex_native = ""

    # Enforce mathematically guaranteed DOB & Sex from valid Sri Lankan NIC on Front or Combined ("Both") cards
    if nic_decode.is_valid and card_side in {"Front", "Both"}:
        if doc_type == "Unknown":
            doc_type = "Smart NIC" if nic_decode.nic_format == "New (12-Digit)" else "Old NIC"

        if nic_decode.derived_dob:
            if not final_dob:
                final_dob = nic_decode.derived_dob
                warnings.append(
                    f"Date of Birth was not visible on this side; auto-filled ({final_dob}) from NIC number."
                )
            elif final_dob != nic_decode.derived_dob:
                final_dob = nic_decode.derived_dob

        if nic_decode.derived_sex:
            if not final_sex:
                warnings.append(
                    f"Sex was not visible on this side; auto-filled ({nic_decode.derived_sex}) from NIC number."
                )
            final_sex = nic_decode.derived_sex
            final_sex_native = "පුරුෂ" if final_sex == "Male" else "ස්ත්‍රී"

    elapsed_ms = int((time.perf_counter() - start_time) * 1000)

    return FrontScanResponse(
        success=True,
        document_type=doc_type,
        card_side=card_side,
        name=final_name,
        name_native=final_name_native,
        other_names=final_other_names,
        date_of_birth=final_dob,
        sex=final_sex,
        sex_native=final_sex_native,
        id_card_no=final_id_no,
        address=final_address,
        address_native=final_address_native,
        birth_place=final_birth_place,
        date_of_issue=final_date_of_issue,
        occupation=final_occupation,
        nic_decode=nic_decode,
        confidence=round(extracted.confidence, 2),
        extraction_source=extraction_source,
        warnings=warnings,
        processing_time_ms=elapsed_ms,
    )
