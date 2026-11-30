"""FastAPI entry point for the Sri Lankan ID Card Front Data Scanner."""

from __future__ import annotations

import os
import time
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.extractor_service import scan_id_card_front
from app.image_service import ImageInputError, prepare_id_image
from app.models import FrontScanResponse, NICDecodeResult
from app.nic_validator import decode_sri_lankan_nic
from app.sample_cards import SAMPLE_CARDS, generate_sample_card_image

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = FastAPI(
    title="Sri Lanka ID Card Data Scanner",
    description="Upload Sri Lankan ID card front images to automatically extract Name, Date of Birth, Sex, and ID Card No for easy copy-paste into spreadsheets.",
    version="1.0.0",
)

STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR.mkdir(exist_ok=True)
TEMPLATES_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class NICDecodeRequest(BaseModel):
    nic_number: str


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, object]:
    """Return server readiness and whether a default Gemini API key is configured in .env."""
    has_env_key = bool(os.getenv("GEMINI_API_KEY", "").strip())
    return {
        "status": "ok",
        "has_env_api_key": has_env_key,
        "model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
    }


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> FileResponse:
    """Serve the main ID card scanner web application."""
    return FileResponse(TEMPLATES_DIR / "index.html")


@app.post("/api/scan-front", response_model=FrontScanResponse, tags=["scanner"])
async def scan_front_endpoint(
    image: UploadFile = File(..., description="Front image of the Sri Lankan ID card"),
    rotation: int = Form(default=0, description="Clockwise rotation in degrees (0, 90, 180, 270)"),
    api_key: str | None = Form(default=None, description="Optional Gemini API key override"),
    sample_id: str | None = Form(default=None, description="Optional built-in sample card identifier"),
) -> FrontScanResponse:
    """Automatically extract Name, Date of Birth, Sex, and ID Card No from an uploaded ID card image."""
    raw_bytes = await image.read()
    try:
        prepared = prepare_id_image(raw_bytes, rotation_degrees=rotation)
    except ImageInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    effective_key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()

    # If the user clicked one of the built-in sample cards and hasn't entered an API key yet,
    # still run Gemini if a key is available, or return the verified sample extraction so they can test immediately.
    if sample_id and sample_id in SAMPLE_CARDS and not effective_key:
        start_t = time.perf_counter()
        meta = SAMPLE_CARDS[sample_id]
        nic_decode = decode_sri_lankan_nic(meta["id_card_no"])
        return FrontScanResponse(
            success=True,
            document_type=meta["document_type"],
            card_side=meta.get("card_side", "Front"),
            name=meta["name"],
            name_native=meta["name_native"],
            date_of_birth=meta["date_of_birth"],
            sex=meta["sex"],
            sex_native=meta.get("sex_native", ""),
            id_card_no=meta["id_card_no"],
            address=meta.get("address", ""),
            address_native=meta.get("address_native", ""),
            birth_place=meta.get("birth_place", ""),
            date_of_issue=meta.get("date_of_issue", ""),
            occupation=meta.get("occupation", ""),
            nic_decode=nic_decode,
            confidence=0.99,
            extraction_source="sample_card_demo",
            warnings=[],
            processing_time_ms=max(1, int((time.perf_counter() - start_t) * 1000)),
        )

    return scan_id_card_front(
        image=prepared,
        api_key=effective_key,
        filename_hint=image.filename or "",
    )


@app.post("/api/decode-nic", response_model=NICDecodeResult, tags=["validator"])
async def decode_nic_endpoint(payload: NICDecodeRequest) -> NICDecodeResult:
    """Decode any Sri Lankan Old (9-digit + V/X) or New (12-digit) NIC into Date of Birth & Sex."""
    return decode_sri_lankan_nic(payload.nic_number)


@app.get("/api/sample-card/{sample_id}.jpg", tags=["samples"])
async def get_sample_card_image(sample_id: str) -> Response:
    """Return a synthetic sample Sri Lankan ID card image for one-click testing."""
    if sample_id not in SAMPLE_CARDS:
        raise HTTPException(status_code=404, detail="Unknown sample card ID")
    img_bytes = generate_sample_card_image(sample_id)
    return Response(content=img_bytes, media_type="image/jpeg")


if __name__ == "__main__":
    import uvicorn

    server_port = int(os.getenv("PORT", os.getenv("HTTP_PLATFORM_PORT", "8000")))
    server_host = os.getenv("HOST", "0.0.0.0")
    print(f"Starting server on {server_host}:{server_port}")
    uvicorn.run("main:app", host=server_host, port=server_port, reload=False)
