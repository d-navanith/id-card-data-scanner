"""Extraction service for Sri Lankan ID cards (Front Side AND Old NIC Backside).

Supports both:
1. Front-side ID cards (Smart NIC, Old NIC Front, Driving Licence):
   - Name, Date of Birth, Sex, ID Card No
2. Old NIC Backside ("නම, ස්ත්‍රී / පුරුෂ, උපත, පදිංචිය"):
   - Name (නම - Sinhala/Tamil & English transliteration)
   - Sex (ස්ත්‍රී / පුරුෂ - detected from strike-through box + Sinhala label)
   - Date of Birth (උපත - YYYY.MM.DD -> YYYY-MM-DD) & Birth Place (දීය)
   - Residential Address (පදිංචිය - Sinhala/Tamil & English)
   - Occupation (රැකියාව) & Card Serial No (e.g. E 7712964)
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

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

EXTRACTION_PROMPT = """
You are an expert OCR and Document Intelligence specialist for Sri Lankan Identification Cards:
- New Smart National Identity Card (Smart NIC Front)
- Old Laminated National Identity Card — BOTH Front side and Backside (Sinhala/Tamil handwritten or typed)
- Sri Lankan Driving Licence

Understand the exact layout of an Old Sri Lankan NIC Backside when a backside image is uploaded:
1. නම / பெயர் (Name): Top 2 lines on the card. Extract the original Sinhala/Tamil script into `name_native` AND transliterate the full name into English uppercase in `name`.
2. වෙනත් නම් / வேறு பெயர்கள் (Other Names): Line below Name on the left. Extract into `other_names` if written.
3. ස්ත්‍රී / පුරුෂ | பெண் / ஆண் (Sex): Located on the middle-right box.
   - IMPORTANT RULE: On Old Sri Lankan NIC backs, the issuing clerk crosses out (strikes through with a pen line or black bar) the word that does NOT apply!
   - If the left word ('ස්ත්‍රී' / 'பெண்' = Female) is crossed out/struck through and 'පුරුෂ' is left clear, the holder's Sex is "Male" (`sex_native`: "පුරුෂ").
   - If the right word ('පුරුෂ' / 'ஆண்' = Male) is crossed out/struck through and 'ස්ත්‍රී' is left clear, the holder's Sex is "Female" (`sex_native`: "ස්ත්‍රී").
4. උපත / பிறந்தது (Date of Birth): Middle-left line (e.g. 1990.01.24 or 1975/10/11). Convert strictly to YYYY-MM-DD in `date_of_birth`.
5. දීය / இல் (Place of Birth): Middle-right line on the same level as Date of Birth (e.g. පොලොන්නරුව / කොළඹ). Put into `birth_place`.
6. රැකියාව / தொழில் (Occupation): Line below Date of Birth. Put into `occupation` if filled.
7. පදිංචිය / வதியும் இடம் (Residential Address): Bottom 2 handwritten/typed lines above the serial number. Put the original Sinhala/Tamil script into `address_native` AND the English translation/transliteration into `address`.
8. Card Serial / ID Number: If it is a front card, extract the 9-digit+V/X or 12-digit NIC into `id_card_no`. If it is an Old NIC backside, extract the bottom-left serial number (e.g. "E 7712964" or "F 4258968") into `id_card_no`.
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
    """Call Gemini Interactions API with structured output to extract Front or Old NIC Backside fields."""
    from google import genai

    model = (model_name or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip() or DEFAULT_GEMINI_MODEL
    if model.startswith(("gemini-2.5", "gemini-2.0", "gemini-1.5")):
        model = DEFAULT_GEMINI_MODEL

    client = genai.Client(api_key=api_key)
    b64_image = base64.b64encode(image.data).decode("utf-8")

    interaction = client.interactions.create(
        model=model,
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

    if not interaction.output_text:
        raise RuntimeError("Gemini returned an empty response.")

    return ExtractedFrontFields.model_validate_json(interaction.output_text)


def scan_id_card_front(
    image: PreparedImage,
    api_key: str | None = None,
    filename_hint: str = "",
) -> FrontScanResponse:
    """Run extraction on a prepared ID card image (Front Side or Old NIC Backside)."""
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
    cleaned_nic = normalize_nic_string(raw_id)
    nic_decode = decode_sri_lankan_nic(cleaned_nic)

    # Preserve spacing in backside serial numbers like "E 7712964" while normalizing standard NICs
    if nic_decode.is_valid:
        final_id_no = nic_decode.cleaned_nic or cleaned_nic
    else:
        final_id_no = raw_id

    final_name = normalize_sri_lankan_full_name((extracted.name or "").strip())
    final_name_native = (extracted.name_native or "").strip()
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
    doc_type = extracted.document_type
    card_side = extracted.card_side

    # Enrich missing DOB or Sex using the Sri Lankan NIC mathematical algorithm,
    # NEVER overwriting a visibly printed Date of Birth or Sex on the card!
    if nic_decode.is_valid:
        if doc_type == "Unknown":
            doc_type = "Smart NIC" if nic_decode.nic_format == "New (12-Digit)" else "Old NIC"

        if not final_dob and nic_decode.derived_dob:
            final_dob = nic_decode.derived_dob
            warnings.append(
                f"Date of Birth was not visible on this side; auto-filled ({final_dob}) from NIC number."
            )

        if not final_sex and nic_decode.derived_sex:
            final_sex = nic_decode.derived_sex
            final_sex_native = "පුරුෂ" if final_sex == "Male" else "ස්ත්‍රී"
            warnings.append(
                f"Sex was not visible on this side; auto-filled ({final_sex}) from NIC number."
            )

    if doc_type == "Old NIC (Backside)" and not final_name and not final_name_native and not effective_key:
        warnings.append(
            "Detected Old Sri Lankan NIC Backside (DOB & Sex extracted automatically). To read handwritten Sinhala Name (නම) & Address (පදිංචිය) on custom cards, paste a Gemini API key in the top bar."
        )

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
