# Sri Lanka ID Card Data Scanner 🇱🇰

An intelligent web platform for scanning **Sri Lankan National Identity Cards (NIC)** and **Driving Licences** (both **New Smart NICs** and **Old Laminated NICs — Front & Backside**) and extracting structured text data ready for **one-click copy & paste into Excel or Google Sheets**.

---

## ✨ Key Features

- **Supports All Sri Lankan ID Card Views:**
  1. **New Smart NIC — Front Side:** Extracts **12-Digit NIC No**, **Full Name (English)**, **Date of Birth (`YYYY-MM-DD`)**, and **Sex (`Male` / `Female`)**.
  2. **New Smart NIC — Backside:** Extracts **Residential Address (English & Sinhala `ලිපිනය`)**, **Date of Issue (`නිකුත් කළ දිනය`)**, **Place of Birth (`උපන් ස්ථානය`)**, and **Top-Right Card Serial Code**.
  3. **Old Laminated NIC — Front Side:** Extracts **9-Digit + V/X NIC No** and auto-derives **Date of Birth**, **Sex**, **Age**, and **12-Digit Smart NIC equivalent**.
  4. **Old Laminated NIC — Backside (`නම, ස්ත්‍රී / පුරුෂ, උපත, පදිංචිය`):**
     - **Name (`නම`):** Both Sinhala/Tamil script and English transliteration.
     - **Sex (`ස්ත්‍රී / පුරුෂ`):** Automatically detects which gender box is crossed out / struck through.
     - **Date of Birth (`උපත`) & Birth Place (`දීය`)**.
     - **Residential Address (`පදිංචිය`):** Both Sinhala/Tamil script and English address.
     - **Card Serial Number & Left-Margin Vertical NIC Number**.
- **OCR Confusion-Aware Sri Lankan Name Segmenter & Spell-Corrector:**
  - Automatically restores spaces in concatenated OCR words (e.g., `DAYANANDAPATHIRANAGE KAMALPERERA` &rarr; `DAYANANDA PATHIRANAGE KAMAL PERERA`) and resolves visual OCR character confusions on Sri Lankan names (e.g., `ASHOK RUMARAN ANITHA` &rarr; `ASHOK KUMARAN ANITHA`).
- **Dual Extraction Engine:**
  - **Built-in Local ONNX OCR (`RapidOCR`) + Sri Lankan NIC Mathematical Decoder:** Works 100% offline out-of-the-box with zero API key required.
  - **Optional Gemini 3.8 Flash Vision AI:** Paste a `GEMINI_API_KEY` in the header or `.env` for enhanced multimodal Sinhala/Tamil handwriting recognition.
- **One-Click Copy & Paste to Excel / Google Sheets:**
  - Copy individual fields, copy a **Tab-Separated (`\t`) Spreadsheet Row**, copy all scanned rows at once, or download a UTF-8 `.csv` file.

---

## 📂 Project Structure

```text
id_card_data_scanner/
├── app/
│   ├── __init__.py
│   ├── extractor_service.py       # Orchestrates Local OCR & Gemini 3.8 Flash extraction
│   ├── image_service.py           # EXIF orientation, rotation, resize & blur detection
│   ├── local_ocr_service.py       # RapidOCR ONNX engine with CTC word-gap detection
│   ├── models.py                  # Pydantic schemas for Front & Backside extraction
│   ├── name_segmenter.py          # Sri Lankan Name Lexicon & OCR confusion spell-corrector
│   ├── nic_validator.py           # Mathematical decoder for 9-digit (V/X) & 12-digit NICs
│   ├── old_nic_back_service.py    # Old NIC Backside (නම, ස්ත්‍රී/පුරුෂ, උපත, පදිංචිය) parser
│   ├── sample_cards.py            # Built-in sample card generator for instant testing
│   └── smart_nic_back_service.py  # New Smart NIC Backside (Address, Issue Date, Birth Place) parser
├── static/
│   ├── app.js                     # Frontend logic, auto-scan & TSV spreadsheet clipboard export
│   └── styles.css                 # Responsive UI styling
├── templates/
│   └── index.html                 # Main web application UI
├── .env.example                   # Optional Gemini API key configuration template
├── main.py                        # FastAPI application entry point
└── requirements.txt               # Python dependencies
```

---

## 🚀 Getting Started

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Start the server:**
   ```powershell
   uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

4. **Open in browser:**
   Navigate to **[http://127.0.0.1:8000](http://127.0.0.1:8000)**.
