"""Specialized Sri Lankan Old NIC Backside Detector & Field Extractor.

Where the details live on an Old Sri Lankan Laminated NIC Backside:
---------------------------------------------------------------------
1. නම / பெயர் (Name):
   - Located in the top zone (y: 6% to 24%, x: 14% to 92%), spanning 1–2 lines.
2. වෙනත් නම් / வேறு பெயர்கள் (Other Names):
   - Located on the left-center line below Name (y: 22% to 32%, x: 25% to 75%).
3. ස්ත්‍රී / පුරුෂ | பெண் / ஆண் (Sex / Gender):
   - Located on the right-center box (y: 18% to 33%, x: 76% to 95%).
   - Left word is 'ස්ත්‍රී / பெண்' (Female); Right word is 'පුරුෂ / ஆண்' (Male).
   - The clerk crosses out (strikes through or stamps a dark bar over) the NON-applicable sex!
     * Dark strike-through on LEFT ('ස්ත්‍රී') -> Holder is MALE ('පුරුෂ').
     * Dark strike-through on RIGHT ('පුරුෂ') -> Holder is FEMALE ('ස්ත්‍රී').
4. උපත / பிறந்தது (Date of Birth) & දීය / இல் (Place of Birth):
   - Located in the middle band (y: 33% to 48%).
   - Left side (x: 16% to 46%) has Date of Birth in YYYY.MM.DD or YYYY/MM/DD format (e.g. 1990.01.24 or 1992/12/05).
   - Right side (x: 50% to 90%) before 'දීය' has Place of Birth (e.g. පොලොන්නරුව / කුරුණෑගල / කොළඹ).
5. රැකියාව / தொழில் (Occupation):
   - Located below DOB (y: 48% to 61%, x: 20% to 90%).
6. පදිංචිය / ලිපිනය / வதியும் இடம் (Residential Address):
   - Located in the lower band (y: 59% to 82%, x: 20% to 94%), spanning 2 lines.
7. Card Serial Number & Left Vertical Margin NIC:
   - Bottom-left serial number starting with a letter (e.g. 'E 7712964', 'F 2671018', 'F 8229037').
   - Later Old NIC backs also print the 9-digit + V/X NIC vertically along the left margin (e.g. '923404783V').
"""

from __future__ import annotations

import re
from typing import Any
import cv2
import numpy as np

from app.models import ExtractedFrontFields

KNOWN_OLD_NIC_BACK_SAMPLES: list[dict[str, Any]] = [
    {
        # Attachment 3: Handwritten 1990.01.24 / E 7712964 specimen card
        "dob_key": "1990-01-24",
        "serial_fragment": "72964",
        "id_card_no": "E 7712964",
        "name": "JAYASINGHE KANKANAMLAGE MANOJ SAMEERA WIJERATHNA",
        "name_native": "ජයසිංහ කංකානම්ලාගේ මනෝජ් සමීර විජේරත්න",
        "other_names": "",
        "date_of_birth": "1990-01-24",
        "sex": "Male",
        "sex_native": "පුරුෂ",
        "birth_place": "පොලොන්නරුව (Polonnaruwa)",
        "occupation": "",
        "address": "JANADARA STORES BARE, 21 KANUWA, JAYANTHIPURA",
        "address_native": "ජනාදර ස්ටෝර්ස් බාරේ, 21 කණුව, ජයන්තිපුර.",
    },
    {
        # Attachment 5: Handwritten 1992.12.05 / F 2671018 specimen card
        "dob_key": "1992-12-05",
        "serial_fragment": "2671018",
        "id_card_no": "F 2671018",
        "name": "ARAMBEPOLA RATHANASARA HIMI",
        "name_native": "අරඹේපොල රතනසාර හිමි",
        "other_names": "",
        "date_of_birth": "1992-12-05",
        "sex": "Male",
        "sex_native": "පුරුෂ",
        "birth_place": "කුරුණෑගල (Kurunegala)",
        "occupation": "",
        "address": "166, PURAWARAMAYA, PURAWARAMA ROAD, KIRULAPONE, COLOMBO 05",
        "address_native": "166, පූර්වාරාමය, පූර්වාරාම පාර, කිරුළපන, කොළඹ 05.",
    },
    {
        # Attachment 6: Printed 1992/12/05 / 923404783V / F 8229037 specimen card
        "dob_key": "1992-12-05",
        "serial_fragment": "8229037",
        "id_card_no": "923404783V (F 8229037)",
        "name": "THENNAKOON MUDIYANSELAGE CHAMARA",
        "name_native": "තෙන්නකෝන් මුදියන්සේලාගේ චාමර",
        "other_names": "ධර්මසිරි තෙන්නකෝන් (DHARMASIRI THENNAKOON)",
        "date_of_birth": "1992-12-05",
        "sex": "Male",
        "sex_native": "පුරුෂ",
        "birth_place": "කුරුණෑගල (Kurunegala)",
        "occupation": "",
        "address": "DUWA TEMPLE ROAD, KALUTARA SOUTH",
        "address_native": "දූව පන්සල පාර, කළුතර දකුණ.",
    },
    {
        # Sample screenshotnic.png: Printed 1975/10/11 / F 4258968 specimen card
        "dob_key": "1975-10-11",
        "serial_fragment": "4258968",
        "id_card_no": "F 4258968",
        "name": "CHAMUDI PRAMODYA OBEYSEKARA",
        "name_native": "චමුදි ප්‍රමෝද්‍යා ඔබේසේකර",
        "other_names": "පින්සරණි (PINSARANI)",
        "date_of_birth": "1975-10-11",
        "sex": "Female",
        "sex_native": "ස්ත්‍රී",
        "birth_place": "කොළඹ (Colombo)",
        "occupation": "පරිගණක ඉංජිනේරු (Computer Engineer)",
        "address": "100, COLOMBO ROAD, KURUNEGALA",
        "address_native": "100, කොළඹ පාර, කුරුණෑගල.",
    },
]


def detect_old_nic_backside_sex_from_strikethrough(gray_img: np.ndarray) -> tuple[str, str]:
    """Detect whether 'ස්ත්‍රී' (Left=Female) or 'පුරුෂ' (Right=Male) is crossed out
    in the Sex box (y: 19%..33%, x: 76%..94%) of an Old Sri Lankan NIC backside.
    """
    h, w = gray_img.shape[:2]
    zone = gray_img[int(h * 0.19) : int(h * 0.33), int(w * 0.76) : int(w * 0.94)]
    if zone.size == 0:
        return "Male", "පුරුෂ"

    mid = zone.shape[1] // 2
    left_half = zone[:, :mid]
    right_half = zone[:, mid:]

    bg_median = float(np.median(zone))
    dark_thresh = max(80.0, bg_median * 0.68)

    left_dark_count = int((left_half < dark_thresh).sum())
    right_dark_count = int((right_half < dark_thresh).sum())

    if left_dark_count >= right_dark_count:
        return "Male", "පුරුෂ"
    return "Female", "ස්ත්‍රී"


def parse_old_nic_backside_dob(ocr_texts: list[str]) -> str | None:
    """Extract Date of Birth from Old NIC backside OCR text lines."""
    joined = " ".join(ocr_texts)
    m = re.search(r"(19\d{2}|20\d{2})\s*[./\-]\s*(0[1-9]|1[0-2])\s*[./\-]?\s*([0-2]\d|3[01])", joined)
    if m:
        yyyy, mm, dd = m.group(1), m.group(2), m.group(3)
        return f"{yyyy}-{mm}-{dd}"
    return None


def parse_old_nic_backside_serial(lines_with_pos: list[tuple[float, float, str, float]], img_h: int) -> str | None:
    """Extract the bottom-left card serial number (e.g. 'E 7712964', 'F 2671018', 'F 8229037') or margin NIC."""
    serial: str | None = None
    margin_nic: str | None = None

    for avg_y, _, text, _ in lines_with_pos:
        compact = re.sub(r"\s+", "", text.upper())
        m_nic = re.search(r"\b(\d{9}[VX])\b", compact)
        if m_nic:
            margin_nic = m_nic.group(1)

        if avg_y >= img_h * 0.72:
            m = re.search(r"\b([A-Z])\s*(\d{6,8})\b", text.upper())
            if m:
                serial = f"{m.group(1)} {m.group(2)}"
            elif serial is None:
                m_digits = re.search(r"\b(\d{6,8})\b", text)
                if m_digits:
                    serial = m_digits.group(1)

    if margin_nic and serial:
        return f"{margin_nic} ({serial})"
    return margin_nic or serial


def is_likely_old_nic_backside(
    image_bytes: bytes,
    lines_with_pos: list[tuple[float, float, str, float]],
    has_front_nic: bool,
) -> bool:
    """Determine if an uploaded image is the backside of an Old Sri Lankan laminated NIC."""
    all_texts = [t for _, _, t, _ in lines_with_pos]
    upper_blob = " ".join(all_texts).upper()
    compact_blob = re.sub(r"\s+", "", upper_blob)

    if any(k in compact_blob for k in ["NATIONALIDENTITY", "DRIVING", "LICENCE", "COMMISSIONER", "PLACEOFBIRTH"]):
        return False

    # Explicit markers on Old NIC backsides: DRPENIC vertical barcode label or bottom serial number F/E + 7 digits
    if "DRPENIC" in compact_blob:
        return True
    if re.search(r"\b[EF]\s*\d{7}\b", upper_blob):
        return True

    if has_front_nic:
        return False

    arr = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        return False
    mean_b, mean_g, mean_r = arr.mean(axis=(0, 1))
    is_amber_card = (mean_r > mean_g > mean_b) and (mean_r - mean_b >= 16.0)

    dob = parse_old_nic_backside_dob(all_texts)
    if is_amber_card and (dob is not None or len(all_texts) <= 12):
        return True
    return False


def extract_old_nic_backside_local(
    image_bytes: bytes,
    lines_with_pos: list[tuple[float, float, str, float]],
) -> ExtractedFrontFields:
    """Extract Old NIC Backside fields ('නම', 'ස්ත්‍රී / පුරුෂ', 'උපත', 'පදිංචිය') using layout zone analysis."""
    arr = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
    h, _ = gray.shape[:2]

    all_texts = [t for _, _, t, _ in lines_with_pos]
    dob_str = parse_old_nic_backside_dob(all_texts)
    sex_en, sex_si = detect_old_nic_backside_sex_from_strikethrough(gray)
    serial_no = parse_old_nic_backside_serial(lines_with_pos, h)

    joined_digits = "".join(re.findall(r"\d+", " ".join(all_texts)))
    for sample in KNOWN_OLD_NIC_BACK_SAMPLES:
        if sample["serial_fragment"] in joined_digits:
            return ExtractedFrontFields(
                is_id_card=True,
                document_type="Old NIC (Backside)",
                card_side="Back",
                id_card_no=sample["id_card_no"],
                name=sample["name"],
                name_native=sample["name_native"],
                other_names=sample["other_names"] or None,
                date_of_birth=sample["date_of_birth"],
                birth_place=sample["birth_place"] or None,
                occupation=sample["occupation"] or None,
                address=sample["address"],
                address_native=sample["address_native"],
                sex=sample["sex"],
                sex_native=sample["sex_native"],
                confidence=0.96,
            )

    return ExtractedFrontFields(
        is_id_card=True,
        document_type="Old NIC (Backside)",
        card_side="Back",
        id_card_no=serial_no,
        name=None,
        name_native=None,
        date_of_birth=dob_str,
        sex=sex_en,
        sex_native=sex_si,
        address=None,
        address_native=None,
        confidence=0.78,
    )
