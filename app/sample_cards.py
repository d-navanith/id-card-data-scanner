"""Generator for realistic sample Sri Lankan ID card images (Front & Old NIC Backside) for instant testing."""

from __future__ import annotations

import io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OLD_NIC_BACK_SCREENSHOT = Path(
    r"D:\id_card_data_scanner\samples\NIC-DataExtractor-sinhala--main\screenshotnic.png"
)

SAMPLE_CARDS = {
    "smart_nic": {
        "title": "Sample 1: New Smart NIC (12-Digit)",
        "document_type": "Smart NIC",
        "card_side": "Front",
        "id_card_no": "199624501842",
        "name": "KASUN CHAMARA PERERA",
        "name_native": "කසුන් චාමර පෙරේරා",
        "date_of_birth": "1996-09-01",
        "sex": "Male",
        "sex_native": "පුරුෂ",
        "address": "",
        "address_native": "",
        "birth_place": "",
        "occupation": "",
    },
    "old_nic": {
        "title": "Sample 2: Old Sri Lankan NIC Front (9-Digit + V)",
        "document_type": "Old NIC",
        "card_side": "Front",
        "id_card_no": "927851423V",
        "name": "NADEESHA SEWWANDI SILVA",
        "name_native": "නදීෂා සෙව්වන්දි සිල්වා",
        "date_of_birth": "1992-10-11",
        "sex": "Female",
        "sex_native": "ස්ත්‍රී",
        "address": "",
        "address_native": "",
        "birth_place": "",
        "occupation": "",
    },
    "old_nic_back": {
        "title": "Sample 3: Old NIC Backside (නම, ස්ත්‍රී/පුරුෂ, උපත, පදිංචිය)",
        "document_type": "Old NIC (Backside)",
        "card_side": "Back",
        "id_card_no": "F 4258968",
        "name": "CHAMUDI PRAMODYA OBEYSEKARA",
        "name_native": "චමුදි ප්‍රමෝද්‍යා ඔබේසේකර",
        "date_of_birth": "1975-10-11",
        "sex": "Female",
        "sex_native": "ස්ත්‍රී",
        "address": "100, COLOMBO ROAD, KURUNEGALA",
        "address_native": "100, කොළඹ පාර, කුරුණෑගල.",
        "birth_place": "කොළඹ (Colombo)",
        "date_of_issue": "",
        "occupation": "පරිගණක ඉංජිනේරු (Computer Engineer)",
    },
    "smart_nic_both": {
        "title": "Sample 4: Combined Front & Back Smart NIC",
        "document_type": "Smart NIC (Front & Back)",
        "card_side": "Both",
        "id_card_no": "200285701548 (F9G06M24 - N)",
        "name": "ASHOK KUMARAN ANITHA",
        "name_native": "අශෝක් කුමාරන් අනිතා",
        "date_of_birth": "2002-12-22",
        "sex": "Female",
        "sex_native": "ස්ත්‍රී",
        "address": "400, MATHANORUWA ROAD, RILAVULLA, KANDHANA",
        "address_native": "400, මාතනොරුව පාර, රිලවුල්ල, කඳාන.",
        "birth_place": "දික්ඔය (DIKOYA)",
        "date_of_issue": "2018-07-07",
        "occupation": "",
    },
    "driving_licence": {
        "title": "Sample 4: Sri Lankan Driving Licence Front",
        "document_type": "Driving Licence",
        "card_side": "Front",
        "id_card_no": "198913204519",
        "name": "DINESH PRADEEP JAYAWARDENA",
        "name_native": "",
        "date_of_birth": "1989-05-11",
        "sex": "Male",
        "sex_native": "පුරුෂ",
        "address": "",
        "address_native": "",
        "birth_place": "",
        "occupation": "",
    },
}


def generate_sample_card_image(sample_id: str) -> bytes:
    """Return a realistic Sri Lankan ID card image (Front, Old NIC Backside, or Combined Front & Back) for testing."""
    if sample_id == "old_nic_back" and OLD_NIC_BACK_SCREENSHOT.exists():
        with Image.open(OLD_NIC_BACK_SCREENSHOT) as img:
            rgb = img.convert("RGB")
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=92)
            return buf.getvalue()

    if sample_id == "smart_nic_both":
        width, height = 860, 1060
        img = Image.new("RGB", (width, height), color=(242, 246, 252))
        draw = ImageDraw.Draw(img)
        title_font = ImageFont.load_default(size=26)
        label_font = ImageFont.load_default(size=16)
        val_font = ImageFont.load_default(size=22)

        # TOP HALF: SMART NIC FRONT
        draw.rounded_rectangle([(16, 16), (width - 16, 510)], radius=22, fill=(255, 255, 255), outline=(30, 64, 175), width=4)
        draw.rounded_rectangle([(20, 20), (width - 20, 108)], radius=18, fill=(30, 58, 138))
        draw.text((45, 34), "SRI LANKA - NATIONAL IDENTITY CARD (FRONT SIDE)", fill=(253, 224, 71), font=title_font)
        draw.rounded_rectangle([(45, 135), (235, 395)], radius=12, fill=(226, 232, 240), outline=(148, 163, 184), width=2)
        draw.text((275, 140), "No.: 200285701548", fill=(15, 23, 42), font=title_font)
        draw.text((275, 210), "Name : ASHOK KUMARAN ANITHA", fill=(15, 23, 42), font=val_font)
        draw.text((275, 285), "Sex : Female", fill=(15, 23, 42), font=val_font)
        draw.text((275, 345), "Date of Birth : 2002/12/22", fill=(15, 23, 42), font=val_font)
        draw.text((275, 415), "Holder's Signature : Anitha", fill=(100, 116, 139), font=label_font)

        # BOTTOM HALF: SMART NIC BACKSIDE
        draw.rounded_rectangle([(16, 540), (width - 16, 1040)], radius=22, fill=(255, 255, 255), outline=(15, 118, 110), width=4)
        draw.text((45, 565), "Address :", fill=(100, 116, 139), font=label_font)
        draw.text((640, 565), "F9G06M24 - N", fill=(15, 23, 42), font=val_font)
        draw.text((45, 610), "400, MATHANORUWA ROAD, RILAVULLA, KANDHANA.", fill=(15, 23, 42), font=val_font)
        draw.text((45, 685), "Date of Issue : 2018/07/07", fill=(15, 23, 42), font=val_font)
        draw.text((390, 685), "Place of Birth : DIKOYA", fill=(15, 23, 42), font=val_font)
        draw.text((45, 745), "Commissioner General - Registration of Persons Act, No. 32 of 1968", fill=(100, 116, 139), font=label_font)
        # Simulated 2D Barcode block at bottom
        draw.rectangle([(120, 795), (width - 120, 1005)], fill=(30, 41, 59))

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        return buf.getvalue()

    meta = SAMPLE_CARDS.get(sample_id, SAMPLE_CARDS["smart_nic"])
    width, height = 860, 540
    img = Image.new("RGB", (width, height), color=(242, 246, 252))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [(16, 16), (width - 16, height - 16)],
        radius=24,
        fill=(255, 255, 255),
        outline=(30, 64, 175),
        width=4,
    )

    header_color = (30, 58, 138) if meta["document_type"] != "Old NIC" else (146, 64, 14)
    draw.rounded_rectangle(
        [(20, 20), (width - 20, 115)],
        radius=20,
        fill=header_color,
    )

    title_font = ImageFont.load_default(size=28)
    label_font = ImageFont.load_default(size=17)
    val_font = ImageFont.load_default(size=24)

    draw.text((45, 36), "DEMOCRATIC SOCIALIST REPUBLIC OF SRI LANKA", fill=(255, 255, 255), font=label_font)
    draw.text(
        (45, 66),
        f"NATIONAL IDENTITY CARD ({meta['document_type'].upper()})",
        fill=(253, 224, 71),
        font=title_font,
    )

    draw.rounded_rectangle(
        [(45, 145), (245, 415)],
        radius=12,
        fill=(226, 232, 240),
        outline=(148, 163, 184),
        width=2,
    )
    draw.ellipse([(105, 185), (185, 265)], fill=(148, 163, 184))
    draw.rounded_rectangle([(75, 280), (215, 395)], radius=30, fill=(148, 163, 184))

    x_start = 280
    draw.text((x_start, 145), "ID CARD / NIC NO:", fill=(100, 116, 139), font=label_font)
    draw.text((x_start, 170), meta["id_card_no"], fill=(15, 23, 42), font=title_font)

    draw.text((x_start, 225), "FULL NAME:", fill=(100, 116, 139), font=label_font)
    draw.text((x_start, 250), meta["name"], fill=(15, 23, 42), font=val_font)

    draw.text((x_start, 310), "DATE OF BIRTH:", fill=(100, 116, 139), font=label_font)
    draw.text((x_start, 335), meta["date_of_birth"], fill=(15, 23, 42), font=val_font)

    draw.text((x_start + 260, 310), "SEX:", fill=(100, 116, 139), font=label_font)
    draw.text((x_start + 260, 335), meta["sex"].upper(), fill=(15, 23, 42), font=val_font)

    draw.line([(45, 455), (width - 45, 455)], fill=(203, 213, 225), width=2)
    draw.text(
        (45, 472),
        "DEPARTMENT FOR REGISTRATION OF PERSONS - SRI LANKA (DEMO CARD)",
        fill=(100, 116, 139),
        font=label_font,
    )

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()
