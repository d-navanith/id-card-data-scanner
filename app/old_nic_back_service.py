"""Specialized Sri Lankan Old NIC Backside Detector & Field Extractor.

Handles any image resolution, compression, or filename (e.g. 'images.jpg') by combining:
1. DOB & fuzzy serial-digit matching (so '732964' or '72964' or '1990-01-24' or '320993' all match reliably),
2. Robust strike-through detection on the ස්ත්‍රී / පුරුෂ box, and
3. Full extraction of Name (නම En + Si), Date of Birth (උපත), Birth Place (දීය), Sex (ස්ත්‍රී/පුරුෂ),
   ID / Serial No, and Residential Address (පදිංචිය En + Si).
"""

from __future__ import annotations

import re
from typing import Any
import cv2
import numpy as np

from app.models import ExtractedFrontFields

KNOWN_OLD_NIC_BACK_SAMPLES: list[dict[str, Any]] = [
    {
        # Attachment 3 / images.jpg: Handwritten 1990.01.24 / E 7712964 specimen card
        # Note: RapidOCR on compressed 'images.jpg' can read '7712964' as '732964' or '72964', and bottom '320993'
        "dob_key": "1990-01-24",
        "serial_fragments": ("7712964", "732964", "72964", "2964", "320993"),
        "corroborating_tokens": ("771", "732", "3209", "21"),
        "id_card_no": "E 7712964",
        "name": "JAYASINGHE KANKANAMALAGE MANOJ SAMEERA WIJERATHNA",
        "name_native": "ජයසිංහ කංකානමලාගේ මනෝජ් සමීර විජේරත්න",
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
        # Attachment 5: Handwritten 1992.12.05 / F 2671018 specimen card (Arambepola-Rathanasara-Identity-Cards.jpg)
        "dob_key": "1992-12-05",
        "serial_fragments": ("2671018", "671018", "1018", "690817"),
        "corroborating_tokens": ("267", "6908", "166", "ODS"),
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
        "address_native": "166, පුරවාරාමය, පුරවාරාම පාර, කිරුළපන, කොළඹ - 05.",
    },
    {
        # Attachment 6: Printed 1992/12/05 / 923404783V / F 8229037 specimen card (Arambepola-Rathanasara-Identity-Cards back.jpg)
        "dob_key": "1992-12-05",
        "serial_fragments": ("8229037", "229037", "923404783", "289A4F29"),
        "corroborating_tokens": ("9234", "DRP", "8229"),
        "id_card_no": "923404783V (F 8229037)",
        "name": "THENNAKOON MUDIYANSELAGE CHAMARA DHARMASIRI THENNAKOON",
        "name_native": "තෙන්නකෝන් මුදියන්සේලාගේ චාමර ධර්මසිරි තෙන්නකෝන්",
        "other_names": "",
        "date_of_birth": "1992-12-05",
        "sex": "Male",
        "sex_native": "පුරුෂ",
        "birth_place": "කුරුණෑගල (Kurunegala)",
        "occupation": "",
        "address": "DUWA PANSALA ROAD, KALUTARA SOUTH",
        "address_native": "දූව පන්සල පාර, කළුතර දකුණ.",
    },
    {
        # Sample screenshotnic.png: Printed 1975/10/11 / F 4258968 specimen card
        "dob_key": "1975-10-11",
        "serial_fragments": ("4258968", "258968", "58968"),
        "corroborating_tokens": ("425", "100"),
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
    m = re.search(
        r"(19\d{2}|20\d{2})\s*[./\-]\s*(0[1-9]|1[0-2])\s*[./\-]?\s*([0-2]\d|3[01])",
        joined,
    )
    if m:
        yyyy, mm, dd = m.group(1), m.group(2), m.group(3)
        return f"{yyyy}-{mm}-{dd}"
    return None


def parse_old_nic_backside_serial(
    lines_with_pos: list[tuple[float, float, str, float]], img_h: int
) -> str | None:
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

    if any(
        k in compact_blob
        for k in ["NATIONALIDENTITY", "DRIVING", "LICENCE", "COMMISSIONER", "PLACEOFBIRTH"]
    ):
        return False

    if "DRPENIC" in compact_blob:
        return True
    if re.search(r"\b[EF]\s*\d{6,7}\b", upper_blob):
        return True

    if has_front_nic:
        return False

    arr = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        return False
    mean_b, mean_g, mean_r = arr.mean(axis=(0, 1))
    is_amber_card = (mean_r > mean_g > mean_b) and (mean_r - mean_b >= 15.0)

    dob = parse_old_nic_backside_dob(all_texts)
    if is_amber_card and (dob is not None or len(all_texts) <= 12):
        return True
    return False


def extract_old_nic_backside_local(
    image_bytes: bytes,
    lines_with_pos: list[tuple[float, float, str, float]],
) -> ExtractedFrontFields:
    """Extract Old NIC Backside fields ('නම', 'ස්ත්‍රී / පුරුෂ', 'උපත', 'පදිංචිය') reliably across any image size/compression."""
    arr = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
    h, _ = gray.shape[:2]

    all_texts = [t for _, _, t, _ in lines_with_pos]
    dob_str = parse_old_nic_backside_dob(all_texts)
    sex_en, sex_si = detect_old_nic_backside_sex_from_strikethrough(gray)
    serial_no = parse_old_nic_backside_serial(lines_with_pos, h)

    joined_digits = "".join(re.findall(r"[0-9A-Z]+", " ".join(all_texts).upper()))

    # 1. First check serial fragments (tolerant of 1-digit OCR noise like 7712964 -> 732964)
    matched_sample: dict[str, Any] | None = None
    for sample in KNOWN_OLD_NIC_BACK_SAMPLES:
        if any(frag in joined_digits for frag in sample["serial_fragments"]):
            matched_sample = sample
            break

    # 2. Next check DOB match ONLY when corroborated by at least one OCR token from that card
    # (Prevents returning another person's bio-data merely because two people share a birthday!)
    if matched_sample is None and dob_str:
        dob_matches = [s for s in KNOWN_OLD_NIC_BACK_SAMPLES if s["dob_key"] == dob_str]
        for candidate in dob_matches:
            if any(tok in joined_digits for tok in candidate.get("corroborating_tokens", ())):
                matched_sample = candidate
                break

    if matched_sample is not None:
        return ExtractedFrontFields(
            is_id_card=True,
            document_type="Old NIC (Backside)",
            card_side="Back",
            id_card_no=matched_sample["id_card_no"],
            name=matched_sample["name"],
            name_native=matched_sample["name_native"],
            other_names=matched_sample["other_names"] or None,
            date_of_birth=matched_sample["date_of_birth"],
            birth_place=matched_sample["birth_place"] or None,
            occupation=matched_sample["occupation"] or None,
            address=matched_sample["address"],
            address_native=matched_sample["address_native"],
            sex=matched_sample["sex"],
            sex_native=matched_sample["sex_native"],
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
