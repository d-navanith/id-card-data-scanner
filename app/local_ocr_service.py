"""Built-in local OCR extractor using RapidOCR (ONNX Runtime) for zero-API-key Sri Lankan ID card scanning.

Automatically detects and filters by card side:
1. Front Side Only ("Front"):
   - Extracts ONLY front-side fields: Name, Date of Birth, Sex, ID Card No (leaves Address, Birth Place, Date of Issue blank).
2. Backside Only ("Back"):
   - Smart NIC Backside: Extracts ONLY backside fields: Address (En/Si), Date of Issue, Place of Birth, Serial Code (leaves Name, DOB, Sex blank).
   - Old NIC Backside: Extracts Old NIC backside fields: Name (නම), Sex (ස්ත්‍රී/පුරුෂ), DOB (උපත), Birth Place (දීය), Address (පදිංචිය), Serial No.
3. Combined Front & Back in One Image / PDF ("Both"):
   - Automatically detects when both Front and Back appear in the same image/PDF, splits/merges Front + Back fields, and returns ALL details together!
"""

from __future__ import annotations

import io
import re
from functools import lru_cache
from typing import Any
import numpy as np
from PIL import Image

from app.models import ExtractedFrontFields
from app.name_segmenter import normalize_sri_lankan_full_name
from app.nic_validator import decode_sri_lankan_nic
from app.old_nic_back_service import (
    extract_old_nic_backside_local,
    is_likely_old_nic_backside,
)
from app.smart_nic_back_service import (
    extract_smart_nic_backside,
    is_smart_nic_backside,
)

IGNORED_LINE_PATTERNS = [
    r"SRI\s*LANKA",
    r"SRILANKA",
    r"LANKA",
    r"DEMOCRATIC",
    r"SOCIALIST",
    r"REPUBLIC",
    r"NATI?ONAL",
    r"IDENTI?TY",
    r"CARD",
    r"IDENTITY\s*CARD",
    r"NATI?ONAL\s*IDENTI?TY",
    r"DRIVING\s*LICEN[CS]E",
    r"DEPARTMENT",
    r"REGISTRATION",
    r"HOLDER",
    r"SIGNATURE",
    r"DATE\s*OF\s*BIRTH",
    r"DATE\s*OF\s*ISSUE",
    r"DATE\s*OF\s*EXPIRY",
    r"PLACE\s*OF\s*BIRTH",
    r"COMMISSIONER",
    r"ADDRESS",
    r"ADIRESS",
]

NIC_REGEX = re.compile(r"\b(\d{12}|\d{9}[VXvx])\b")
NIC_SPACED_REGEX = re.compile(r"(?<!\d)(\d{4}\s*\d{3}\s*\d{5}|\d{2}\s*\d{3}\s*\d{4}\s*[VXvx])(?!\d)")
DATE_REGEX = re.compile(
    r"\b(19\d{2}|20\d{2})[-./](\d{2})[-./](\d{2})\b|\b(\d{2})[-./](\d{2})[-./](19\d{2}|20\d{2})\b"
)
SEX_REGEX = re.compile(r"\b(MALE|FEMALE)\b", re.IGNORECASE)


@lru_cache(maxsize=1)
def get_rapid_ocr() -> Any:
    """Lazy-load the singleton RapidOCR engine."""
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _decode_crop_with_word_spaces(ocr: Any, crop: np.ndarray) -> tuple[str, float]:
    """Decode a single cropped text line using RapidOCR's ONNX recognizer while detecting
    visual word gaps from CTC time-step positions.
    """
    h, w = crop.shape[:2]
    if h == 0 or w == 0:
        return "", 0.0

    norm_img = ocr.text_recognizer.resize_norm_img(crop, w * 1.0 / h)[np.newaxis, :].astype(
        np.float32
    )
    preds = ocr.text_recognizer.session(norm_img)[0]
    preds_idx = preds.argmax(axis=2)[0]
    preds_prob = preds.max(axis=2)[0]
    characters = ocr.text_recognizer.postprocess_op.character
    space_idx = len(characters) - 1

    runs: list[tuple[int, int, str, float]] = []
    n_steps = len(preds_idx)
    i = 0
    while i < n_steps:
        tok = int(preds_idx[i])
        if tok == 0:
            if float(preds[0, i, space_idx]) > 0.12 and runs and runs[-1][2] != " ":
                runs.append((i, i, " ", float(preds[0, i, space_idx])))
            i += 1
            continue

        start_step = i
        char_str = characters[tok]
        probs = [float(preds_prob[i])]
        while i + 1 < n_steps and int(preds_idx[i + 1]) == tok:
            i += 1
            probs.append(float(preds_prob[i]))
        end_step = i
        runs.append((start_step, end_step, char_str, sum(probs) / len(probs)))
        i += 1

    if not runs:
        return "", 0.0

    non_space_runs = [r for r in runs if r[2] != " "]
    if len(non_space_runs) >= 3:
        deltas = [
            non_space_runs[k][0] - non_space_runs[k - 1][1]
            for k in range(1, len(non_space_runs))
        ]
        sorted_deltas = sorted(deltas)
        median_gap = sorted_deltas[len(sorted_deltas) // 2]
        space_gap_threshold = max(median_gap + 1.8, median_gap * 1.65, 3.8)
    else:
        space_gap_threshold = 4.5

    out_chars: list[str] = []
    conf_list: list[float] = []
    prev_end: int | None = None

    for start_step, end_step, ch, prob in runs:
        if ch == " ":
            if out_chars and out_chars[-1] != " ":
                out_chars.append(" ")
            continue
        if prev_end is not None and (start_step - prev_end) >= space_gap_threshold:
            if out_chars and out_chars[-1] != " ":
                out_chars.append(" ")
        out_chars.append(ch)
        conf_list.append(prob)
        prev_end = end_step

    text = "".join(out_chars).strip()
    avg_conf = float(np.mean(conf_list)) if conf_list else 0.0
    return text, avg_conf


def _prepare_image_bytes(image_bytes: bytes) -> bytes:
    """Only upscale tiny thumbnails (<320px); keep normal images at original resolution."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        if max(w, h) < 320:
            scale = 640.0 / max(w, h)
            rgb = rgb.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=95)
        return buf.getvalue()


def _clean_english_name_line(line: str) -> str:
    """Strip field prefixes like 'Name :', 'FULL NAME:', '1.', '2.' and non-English noise."""
    cleaned = re.sub(
        r"^.*?\b(?:FULL\s*NAME|FULLNAME|NAME)\b\s*[:.\-]?\s*",
        "",
        line,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^\d+[a-z]?\.\s*", "", cleaned)
    cleaned = re.sub(r"[^A-Za-z.\-\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-")
    return cleaned.upper()


def _is_header_or_label(text: str) -> bool:
    upper = text.upper()
    for pat in IGNORED_LINE_PATTERNS:
        if re.search(pat, upper):
            return True
    return False


def _extract_front_from_lines(
    lines_with_pos: list[tuple[float, float, str, float]],
) -> ExtractedFrontFields:
    """Extract strictly Front-Side fields (Name, DOB, Sex, ID Card No) from a set of OCR lines."""
    all_texts = [item[2] for item in lines_with_pos if item[2]]
    upper_blob = "\n".join(all_texts).upper()

    doc_type = "Unknown"
    if "DRIVING" in upper_blob or "LICENCE" in upper_blob or "LICENSE" in upper_blob:
        doc_type = "Driving Licence"
    elif "IDENTITY" in upper_blob or "NATIONAL" in upper_blob:
        doc_type = "Smart NIC"

    id_card_no: str | None = None
    nic_y_pos: float | None = None

    for avg_y, _, text, _ in lines_with_pos:
        compact_text = re.sub(r"\s+", "", text)
        m = NIC_REGEX.search(compact_text)
        if m:
            candidate = m.group(1).upper()
            decoded = decode_sri_lankan_nic(candidate)
            if decoded.is_valid:
                id_card_no = decoded.cleaned_nic
                nic_y_pos = avg_y
                break
            if id_card_no is None:
                id_card_no = candidate
                nic_y_pos = avg_y

    if not id_card_no:
        for avg_y, _, text, _ in lines_with_pos:
            m2 = NIC_SPACED_REGEX.search(text)
            if m2:
                candidate = re.sub(r"\s+", "", m2.group(1)).upper()
                decoded = decode_sri_lankan_nic(candidate)
                if decoded.is_valid:
                    id_card_no = decoded.cleaned_nic
                    nic_y_pos = avg_y
                    break
                if id_card_no is None:
                    id_card_no = candidate
                    nic_y_pos = avg_y

    nic_decode = decode_sri_lankan_nic(id_card_no)
    if nic_decode.is_valid and doc_type == "Unknown":
        doc_type = "Smart NIC" if nic_decode.nic_format == "New (12-Digit)" else "Old NIC"

    dob_str: str | None = None
    bottom_cutoff_y: float | None = None

    for avg_y, _, text, _ in lines_with_pos:
        upper_t = text.upper()
        compact_t = re.sub(r"\s+", "", upper_t)
        if any(
            k in compact_t
            for k in ["DATEOFBIRTH", "SEX", "MALE", "FEMALE", "HOLDER", "SIGNATURE"]
        ):
            if bottom_cutoff_y is None or avg_y < bottom_cutoff_y:
                bottom_cutoff_y = avg_y

        dm = DATE_REGEX.search(compact_t)
        if dm:
            if bottom_cutoff_y is None or avg_y < bottom_cutoff_y:
                bottom_cutoff_y = avg_y
            if dm.group(1):
                yyyy, mm, dd = dm.group(1), dm.group(2), dm.group(3)
            else:
                dd, mm, yyyy = dm.group(4), dm.group(5), dm.group(6)
            candidate_date = f"{yyyy}-{mm}-{dd}"
            if dob_str is None:
                dob_str = candidate_date

    if not dob_str and nic_decode.is_valid and nic_decode.derived_dob:
        dob_str = nic_decode.derived_dob

    sex_str: str | None = None
    for _, _, text, _ in lines_with_pos:
        sm = SEX_REGEX.search(text)
        if sm:
            sex_str = sm.group(1).capitalize()
            break
    if not sex_str and nic_decode.is_valid and nic_decode.derived_sex:
        sex_str = nic_decode.derived_sex

    name_parts: list[str] = []
    for avg_y, _, raw_line, conf in lines_with_pos:
        if nic_y_pos is not None and avg_y <= nic_y_pos + 4:
            continue
        if bottom_cutoff_y is not None and avg_y >= bottom_cutoff_y - 4:
            continue

        if _is_header_or_label(raw_line):
            continue
        compact_line = re.sub(r"\s+", "", raw_line)
        if NIC_REGEX.search(compact_line) or DATE_REGEX.search(compact_line):
            continue

        cleaned = _clean_english_name_line(raw_line)
        if not cleaned or _is_header_or_label(cleaned):
            continue

        raw_without_name_prefix = re.sub(
            r"^.*?\b(?:FULL\s*NAME|FULLNAME|NAME)\b\s*[:.\-]?\s*",
            "",
            raw_line,
            flags=re.IGNORECASE,
        )
        alpha_chars = [ch for ch in raw_without_name_prefix if ch.isalpha()]
        upper_chars = [ch for ch in alpha_chars if "A" <= ch <= "Z"]
        if not alpha_chars or len(upper_chars) < 4:
            continue
        if (len(upper_chars) / len(alpha_chars)) < 0.75:
            continue
        if conf < 0.60:
            continue

        words = [w for w in cleaned.split() if len(w) >= 2 or w.endswith(".")]
        if words:
            name_parts.append(" ".join(words))

    raw_full_name = " ".join(name_parts).strip()
    spaced_full_name = normalize_sri_lankan_full_name(raw_full_name) or None

    avg_conf = (
        round(sum(item[3] for item in lines_with_pos) / len(lines_with_pos), 2)
        if lines_with_pos
        else 0.0
    )

    return ExtractedFrontFields(
        is_id_card=bool(id_card_no or spaced_full_name),
        document_type=doc_type if doc_type != "Unknown" else "Smart NIC",
        card_side="Front",
        id_card_no=id_card_no,
        name=spaced_full_name,
        name_native=None,
        date_of_birth=dob_str,
        sex=sex_str,
        # Strictly None for Backside-only fields when only Front Side is scanned
        address=None,
        address_native=None,
        birth_place=None,
        date_of_issue=None,
        confidence=avg_conf,
    )


def _has_front_markers(lines_with_pos: list[tuple[float, float, str, float]]) -> bool:
    """Return True if the OCR lines contain clear Front-Side Smart/Old NIC markers."""
    blob = " ".join(t for _, _, t, _ in lines_with_pos).upper()
    compact = re.sub(r"\s+", "", blob)
    if "NATIONALIDENTITY" in compact or "HOLDERSIGNATURE" in compact or "HOLDER'SSIGNATURE" in compact:
        return True
    for _, _, text, _ in lines_with_pos:
        m = NIC_REGEX.search(re.sub(r"\s+", "", text))
        if m and decode_sri_lankan_nic(m.group(1)).is_valid:
            # Make sure it isn't just the vertical DRPENIC backside margin
            if "DRPENIC" not in compact:
                return True
    return False


def merge_front_and_back_fields(
    front: ExtractedFrontFields,
    back: ExtractedFrontFields,
) -> ExtractedFrontFields:
    """Merge Front-side fields and Back-side fields into a single Combined ('Both') record."""
    is_old = "Old" in front.document_type or "Old" in back.document_type
    doc_type = "Old NIC (Front & Back)" if is_old else "Smart NIC (Front & Back)"

    # Prefer the 12-digit or 9-digit+V/X front NIC number as primary ID, keeping backside serial if needed
    primary_id = front.id_card_no or back.id_card_no
    if front.id_card_no and back.id_card_no and back.id_card_no not in front.id_card_no:
        primary_id = f"{front.id_card_no} ({back.id_card_no})"

    return ExtractedFrontFields(
        is_id_card=True,
        document_type=doc_type,
        card_side="Both",
        id_card_no=primary_id,
        name=front.name or back.name,
        name_native=front.name_native or back.name_native,
        other_names=back.other_names or front.other_names,
        date_of_birth=front.date_of_birth or back.date_of_birth,
        sex=front.sex or back.sex,
        sex_native=front.sex_native or back.sex_native,
        birth_place=back.birth_place or front.birth_place,
        date_of_issue=back.date_of_issue or front.date_of_issue,
        occupation=back.occupation or front.occupation,
        address=back.address or front.address,
        address_native=back.address_native or front.address_native,
        confidence=round((front.confidence + back.confidence) / 2.0, 2),
    )


def extract_with_local_ocr(image_bytes: bytes) -> ExtractedFrontFields:
    """Run local ONNX OCR on the uploaded image bytes and classify/extract Front, Back, or Both sides."""
    prepared_bytes = _prepare_image_bytes(image_bytes)
    ocr = get_rapid_ocr()

    img = ocr.load_img(prepared_bytes)
    dt_boxes, _ = ocr.text_detector(img)
    if dt_boxes is None or len(dt_boxes) == 0:
        return ExtractedFrontFields(
            is_id_card=False,
            document_type="Unknown",
            card_side="Unknown",
            confidence=0.0,
        )

    dt_boxes = ocr.sorted_boxes(dt_boxes)
    crops = ocr.get_crop_img_list(img, dt_boxes)
    if ocr.use_angle_cls:
        crops, _, _ = ocr.text_cls(crops)

    lines_with_pos: list[tuple[float, float, str, float]] = []
    for box, crop in zip(dt_boxes, crops):
        text, score = _decode_crop_with_word_spaces(ocr, crop)
        if not text or score < 0.45:
            continue
        avg_y = float(sum(pt[1] for pt in box) / 4.0)
        min_x = float(min(pt[0] for pt in box))
        lines_with_pos.append((avg_y, min_x, text.strip(), score))

    lines_with_pos.sort(key=lambda item: (item[0], item[1]))

    has_front = _has_front_markers(lines_with_pos)
    has_smart_back = is_smart_nic_backside(lines_with_pos)

    # Case 1: Combined Front + Back in ONE image or 2-page PDF!
    if has_front and has_smart_back:
        front_fields = _extract_front_from_lines(lines_with_pos)
        back_fields = extract_smart_nic_backside(lines_with_pos)
        return merge_front_and_back_fields(front_fields, back_fields)

    #Also check if a tall/wide composite image contains Front in one half and Old NIC Backside in the other half
    img_h, img_w = img.shape[:2]
    if has_front and (img_h > img_w * 1.15 or img_w > img_h * 2.1):
        with Image.open(io.BytesIO(prepared_bytes)) as pil_img:
            if img_h > img_w * 1.15:
                half1 = pil_img.crop((0, 0, img_w, img_h // 2))
                half2 = pil_img.crop((0, img_h // 2, img_w, img_h))
            else:
                half1 = pil_img.crop((0, 0, img_w // 2, img_h))
                half2 = pil_img.crop((img_w // 2, 0, img_w, img_h))

            b1, b2 = io.BytesIO(), io.BytesIO()
            half1.save(b1, format="JPEG", quality=92)
            half2.save(b2, format="JPEG", quality=92)

            lines_top = [item for item in lines_with_pos if (item[0] < img_h / 2 if img_h > img_w * 1.15 else item[1] < img_w / 2)]
            lines_bot = [item for item in lines_with_pos if item not in lines_top]

            if lines_top and lines_bot:
                if _has_front_markers(lines_top) and is_likely_old_nic_backside(b2.getvalue(), lines_bot, has_front_nic=False):
                    f_res = _extract_front_from_lines(lines_top)
                    b_res = extract_old_nic_backside_local(b2.getvalue(), lines_bot)
                    return merge_front_and_back_fields(f_res, b_res)
                if _has_front_markers(lines_bot) and is_likely_old_nic_backside(b1.getvalue(), lines_top, has_front_nic=False):
                    f_res = _extract_front_from_lines(lines_bot)
                    b_res = extract_old_nic_backside_local(b1.getvalue(), lines_top)
                    return merge_front_and_back_fields(f_res, b_res)

    # Case 2: Smart NIC Backside Only
    if has_smart_back:
        return extract_smart_nic_backside(lines_with_pos)

    # Case 3: Old NIC Backside Only
    front_candidate = _extract_front_from_lines(lines_with_pos)
    nic_decode = decode_sri_lankan_nic(front_candidate.id_card_no)
    if is_likely_old_nic_backside(prepared_bytes, lines_with_pos, has_front_nic=nic_decode.is_valid):
        return extract_old_nic_backside_local(prepared_bytes, lines_with_pos)

    # Case 4: Front Side Only
    return front_candidate
