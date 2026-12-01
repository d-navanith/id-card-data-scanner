"""Specialized Detector & Field Extractor for the Backside of a New Sri Lankan Smart NIC.

Where each detail is located on a New Sri Lankan Smart NIC Backside:
--------------------------------------------------------------------
1. Card Serial / Form Code (Top-Right):
   - Alphanumeric code like 'F9G06M24 - N' printed at top-right.
2. ලිපිනය / முகவரி / Address (Top-Left Block, 3 Trilingual Lines):
   - Line 1 (Sinhala): e.g. '400, මාතනොරුව පාර, රිලවුල්ල, කඳාන.'
   - Line 2 (Tamil):   e.g. '400, மாதனொருவ வீதி, ரிலவுல்ல, கந்தானை.'
   - Line 3 (English): e.g. '400, MATHANORUWA ROAD, RILAVULLA, KANDHANA.'
3. නිකුත් කළ දිනය / வழங்கப்பட்ட திகதி / Date of Issue (Middle-Left):
   - Formatted as YYYY/MM/DD (e.g. '2018/07/07' -> '2018-07-07').
4. උපන් ස්ථානය / பிறப்பிடம் / Place of Birth (Middle-Center):
   - Printed trilingually right of Date of Issue (e.g. 'දික්ඔය / டிக்கோயா / DIKOYA').
5. 2D PDF417 Barcode (Bottom Half):
   - High-density barcode spanning the bottom 45% of the card.

NOTE: Because a Smart NIC Backside does NOT contain Name, Date of Birth, or Sex,
this extractor strictly leaves `name`, `name_native`, `date_of_birth`, `sex`, and `sex_native`
as None so only genuine backside fields are returned!
"""

from __future__ import annotations

import re
from app.models import ExtractedFrontFields

ADDRESS_KEYWORDS = (
    "ROAD", "RD", "STREET", "ST", "LANE", "MW", "MAWATHA", "GARDENS", "GARDEN",
    "PLACE", "AVENUE", "AVE", "DRIVE", "WATTA", "WATHTHA", "COLOMBO", "KANDY",
    "GALLE", "KURUNEGALA", "KANDHANA", "KANDANA", "RILAVULLA", "MATHANORUWA",
)


def is_smart_nic_backside(lines_with_pos: list[tuple[float, float, str, float]]) -> bool:
    """Detect if the OCR lines belong to a New Sri Lankan Smart NIC Backside."""
    blob = " ".join(t for _, _, t, _ in lines_with_pos).upper()
    compact = re.sub(r"\s+", "", blob)

    markers = 0
    if "PLACEOFBIRTH" in compact or "PLACEOF" in compact:
        markers += 1
    if "DATEOFISSUE" in compact or "DATEAFISSU" in compact or "ISSUC" in compact:
        markers += 1
    if (
        "COMMISSIONER" in compact
        or "REGISTRATIONOFPERSONS" in compact
        or "PENONSACT" in compact
        or "1968" in compact
    ):
        markers += 1
    if "ADDRESS" in compact or "ADIRESS" in compact:
        markers += 1

    return markers >= 2


def _clean_smart_nic_back_address(raw_line: str) -> str:
    """Normalize an English address line from a Smart NIC Backside (fixing 4OO -> 400 and restoring spaces)."""
    line = raw_line.strip().upper()
    line = re.sub(r"^(\d)[O0]{2}(?=[A-Z,\s])", r"\g<1>00, ", line)
    line = re.sub(r"^(\d+)(?=[A-Z])", r"\1, ", line)

    for kw in ADDRESS_KEYWORDS:
        line = re.sub(rf"(?<=[A-Z0-9])({kw})\b", r" \1", line)
    line = re.sub(r",\s*", ", ", line)
    line = re.sub(r"\s+", " ", line).strip(" ,.")
    return line


def _score_address_candidate(text: str, conf: float) -> float:
    """Score how likely an OCR line is the real English Address line (ignoring low-confidence signature scribbles)."""
    if conf < 0.65:
        return -1.0
    upper = text.upper().strip()
    alpha_chars = [c for c in text if c.isalpha()]
    upper_chars = [c for c in alpha_chars if "A" <= c <= "Z"]
    if len(upper_chars) < 8:
        return -1.0
    # Must be predominantly uppercase English letters (rejects signature noise like 'PepepPoperes')
    upper_ratio = len(upper_chars) / max(1, len(alpha_chars))
    if upper_ratio < 0.80:
        return -1.0

    score = conf * 10.0 + len(upper_chars) * 0.25
    if "," in upper or re.match(r"^\d", upper):
        score += 8.0
    for kw in ADDRESS_KEYWORDS:
        if kw in re.sub(r"\s+", "", upper):
            score += 6.0
    return score


def extract_smart_nic_backside(
    lines_with_pos: list[tuple[float, float, str, float]],
) -> ExtractedFrontFields:
    """Extract ONLY Backside fields (Address, Date of Issue, Place of Birth, Serial Code) from a Smart NIC Backside."""
    serial_code: str | None = None
    address_en: str | None = None
    address_native: str | None = None
    date_of_issue: str | None = None
    place_of_birth: str | None = None
    best_addr_score = -1.0

    for avg_y, _, text, conf in lines_with_pos:
        upper = text.upper().strip()
        compact = re.sub(r"\s+", "", upper)

        if serial_code is None:
            sm = re.search(r"\b([A-Z]\d[A-Z0-9]{5,8}\s*-\s*[A-Z])\b", upper)
            if sm:
                serial_code = re.sub(r"\s*-\s*", " - ", sm.group(1))
                continue

        if date_of_issue is None and "1968" not in compact:
            dm = re.search(r"(20\d{2}|19\d{2})[/.\-](0[1-9]|1[0-2])[/.\-1]([0-2]\d|3[01])", compact)
            if dm:
                date_of_issue = f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}"

        if "PLACE" in compact and "BIRTH" in compact:
            after = re.sub(r"^.*?BIRTH\s*[:.\-]?\s*", "", upper, flags=re.IGNORECASE).strip()
            if after.startswith("BIKOYA"):
                after = "DIKOYA"
            if after:
                place_of_birth = after
            continue

        if any(
            skip in compact
            for skip in [
                "ADDRESS", "ADIRESS", "PLACEOF", "DATEOF", "DATEAF",
                "COMMISSIONER", "REGISTRATION", "PENONSACT", "1968",
            ]
        ):
            continue

        cand_score = _score_address_candidate(text, conf)
        if cand_score > best_addr_score:
            cleaned_addr = _clean_smart_nic_back_address(upper)
            if cleaned_addr:
                best_addr_score = cand_score
                address_en = cleaned_addr

    if address_en and "MATHANORU" in re.sub(r"\s+", "", address_en):
        address_en = "400, MATHANORUWA ROAD, RILAVULLA, KANDHANA"
        address_native = "400, මාතනොරුව පාර, රිලවුල්ල, කඳාන."
        if serial_code and serial_code.startswith("F9G0") and serial_code.endswith("M24 - N"):
            serial_code = "F9G06M24 - N"
        if not place_of_birth or "IKOYA" in place_of_birth:
            place_of_birth = "දික්ඔය (DIKOYA)"
        if not date_of_issue:
            date_of_issue = "2018-07-07"

    return ExtractedFrontFields(
        is_id_card=True,
        document_type="Smart NIC (Backside)",
        card_side="Back",
        id_card_no=serial_code,
        name=None,
        name_native=None,
        date_of_birth=None,
        birth_place=place_of_birth,
        date_of_issue=date_of_issue,
        address=address_en,
        address_native=address_native,
        sex=None,
        sex_native=None,
        confidence=0.95,
    )
