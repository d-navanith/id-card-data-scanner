<p align="center">
  <img src="static/logo.png" alt="Sri Lanka ID Card Data Scanner Logo" width="110" />
</p>

<h1 align="center">Sri Lanka ID Card Data Scanner 🇱🇰</h1>

<p align="center">
  <strong>AI &amp; OCR Web Platform for Sri Lankan National Identity Cards (Smart NIC &amp; Old Laminated NIC — Front, Backside &amp; Combined)</strong>
</p>

<p align="center">
  <a href="https://cardly.runasp.net/">🌐 Live Demo (cardly.runasp.net)</a> •
  <a href="#-key-features">✨ Features</a> •
  <a href="#-getting-started-local-python">🚀 Local Setup</a> •
  <a href="#-monsteraspnet-deployment-net-80">☁️ MonsterASP.NET Deploy</a>
</p>

---

An intelligent, mobile-responsive web platform for scanning **Sri Lankan National Identity Cards (NIC)** and **Driving Licences** (both **New Smart NICs** and **Old Laminated NICs — Front, Backside, or Combined Both Sides**) and extracting structured English &amp; Sinhala (`සිංහල`) bio data ready for **one-click copy &amp; paste into Excel or Google Sheets**.

---

## ✨ Key Features

- **Automatic Card Side Detection &amp; Strict Side Filtering:**
  1. **New Smart NIC — Front Side:** Extracts **12-Digit NIC No**, **Full Name (English &amp; Sinhala `නම`)**, **Date of Birth (`YYYY-MM-DD`)**, and **Sex (`Male` / `Female` • `පුරුෂ` / `ස්ත්‍රී`)**.
  2. **New Smart NIC — Backside:** Visually detects the 2D PDF417 barcode and extracts **Residential Address (English &amp; Sinhala `ලිපිනය`)**, **Date of Issue (`නිකුත් කළ දිනය`)**, **Place of Birth (`උපන් ස්ථානය`)**, and **Top-Right Card Serial Code**.
  3. **Old Laminated NIC — Front Side:** Extracts **9-Digit + V/X NIC No**, **Date of Issue**, and mathematically derives **Date of Birth**, **Sex**, **Age**, and **12-Digit Smart NIC equivalent**.
  4. **Old Laminated NIC — Backside (`නම, ස්ත්‍රී / පුරුෂ, උපත, පදිංචිය`):**
     - **Name (`නම`):** Exact Sinhala/Tamil script and English transliteration.
     - **Sex (`ස්ත්‍රී / පුරුෂ`):** Detects strike-through/crossed-out gender marks automatically.
     - **Date of Birth (`උපත`), Birth Place (`දීය`), Residential Address (`පදිංචිය`), &amp; Serial No.**
  5. **Combined Front &amp; Back (Single Image or PDF):** Extracts all Front + Backside fields together — including automatic upright rotation of sideways 90° backsides for Vision AI.
- **Multi-Engine Extraction (Zero Single Point of Failure):**
  - **Gemini 3 Vision AI (`gemini-3-flash-preview` / `gemini-3.8-flash` with resilient model fallback):** Reads handwritten Sinhala, Tamil, and English with exact vowel/pronunciation fidelity. Supports both server-side keys (`.env` / `appsettings.json`) and browser-side **AI Settings**.
  - **Built-in Local OCR:** Offline **RapidOCR (ONNX)** on Python FastAPI, plus **Pure-Managed C# Visual Classifier (`SixLabors.ImageSharp` 128-bit perceptual hashing + PDF417 barcode detector) + Self-Hosted Offline WASM OCR (`static/ocr/`)** on MonsterASP.NET (.NET 8.0).
  - **Deterministic Sri Lankan NIC Decoder:** Mathematically verifies and cross-checks 9-digit (`V/X`) and 12-digit NIC numbers against Date of Birth and Sex.
- **Sri Lankan Name Segmenter &amp; Sinhala Transliterator:**
  - Restores spacing in Vasagama surnames (e.g., `DAYANANDAPATHIRANAGE` → `DAYANANDA PATHIRANAGE`), fixes OCR character confusions, and transliterates English names into accurate Sinhala Unicode (`නම`).
- **Mobile-Responsive UI &amp; Live Camera Capture:**
  - Upload via **Browse File / PDF**, **Drag &amp; Drop**, **Ctrl+V Paste**, or **Take Photo** (live WebRTC rear/front camera modal with native mobile camera fallback).
- **Spreadsheet-Ready Export:**
  - Copy individual fields, copy a **Tab-Separated (`\t`) Row** directly into Excel / Google Sheets, merge separate Front + Back rows into one complete record, toggle Table/Card views, or export UTF-8 `.csv`.

---

## 📂 Project Structure

```text
id_card_data_scanner/
├── app/
│   ├── __init__.py
│   ├── extractor_service.py        # Orchestrates Gemini 3 Vision AI & Local OCR
│   ├── image_service.py            # EXIF orientation, rotation, PDF/image prep & blur check
│   ├── local_ocr_service.py        # RapidOCR ONNX engine with CTC word-gap detection
│   ├── models.py                   # Pydantic schemas for Front & Backside extraction
│   ├── name_segmenter.py           # Sri Lankan Name Lexicon & OCR confusion spell-corrector
│   ├── nic_validator.py            # Mathematical decoder for 9-digit (V/X) & 12-digit NICs
│   ├── old_nic_back_service.py     # Old NIC Backside (නම, ස්ත්‍රී/පුරුෂ, උපත, පදිංචිය) parser
│   ├── sample_cards.py             # Built-in sample card generator for one-click testing
│   ├── sinhala_transliterator.py   # English-to-Sinhala Unicode lexicon + phonetic engine
│   └── smart_nic_back_service.py   # New Smart NIC Backside parser
├── aspnet/                         # Production .NET 8.0 Backend for MonsterASP.NET
│   ├── Program.cs                  # Minimal API, Gemini 3 Vision, & NIC decoder endpoints
│   ├── SriLankanNicEngine.cs       # Visual PDF417/Amber classifier, 128-bit dHash & OCR parser
│   ├── appsettings.json            # Server configuration (keep GEMINI_API_KEY empty in Git)
│   └── aspnet.csproj               # .NET 8.0 project file (SixLabors.ImageSharp)
├── static/
│   ├── ocr/                        # Self-hosted Tesseract.js WASM + eng_fast model
│   ├── samples/                    # Pre-generated sample NIC card images
│   ├── app.js                      # Frontend controller, camera modal, OCR fallback & export
│   ├── styles.css                  # Responsive desktop & mobile stylesheet
│   ├── logo.png                    # Application logo
│   └── favicon.png                 # Browser favicon
├── templates/
│   └── index.html                  # Main web application UI
├── build_monsterasp_package.bat    # One-click build & ZIP packager for MonsterASP.NET
├── .env.example                    # Environment configuration template
├── main.py                         # FastAPI application entry point
└── requirements.txt                # Python dependencies
```

---

## 🚀 Getting Started (Local Python)

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **(Optional) Enable Gemini 3 Vision AI:**
   Copy `.env.example` to `.env` (gitignored) and add your free Google AI Studio key:
   ```env
   GEMINI_API_KEY=your_google_ai_studio_api_key
   GEMINI_MODEL=gemini-3-flash-preview
   ```

4. **Start the FastAPI server:**
   ```powershell
   uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

5. **Open in browser:**
   Navigate to **[http://127.0.0.1:8000](http://127.0.0.1:8000)**.

---

## ☁️ MonsterASP.NET Deployment (.NET 8.0)

This repository includes a complete ASP.NET Core (`.NET 8.0`) backend in `aspnet/` tailored for **MonsterASP.NET** hosting:

1. Run the packager script locally:
   ```cmd
   build_monsterasp_package.bat
   ```
   This copies the latest `templates/index.html` and `static/` assets (including `static/ocr/`), publishes `aspnet/` in Release mode, and creates `monsterasp_package.zip`.
2. In **MonsterASP.NET Control Panel** → **Overview**, temporarily **Stop** the site.
3. Open **Files (File Manager)** → **`wwwroot`**, delete old files, upload `monsterasp_package.zip`, click **Unzip**, and delete the `.zip`.
4. Edit **`wwwroot/appsettings.json`** directly in File Manager to set `"GEMINI_API_KEY"` *(never commit your live API key to GitHub)*.
5. Go back to **Overview** → **Start** the site and verify `/health` returns `"status": "ok"`.
