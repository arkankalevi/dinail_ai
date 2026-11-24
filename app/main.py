"""Layanan AI validasi foto ukuran kuku (FastAPI)."""
import json
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from src.preprocessing import decode_image, InvalidImageError
from src.features import extract_features, decide
from app.schemas import API_VERSION, ErrorResponse, ValidatePhotoResponse

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
API_KEY = os.getenv("API_KEY", "")  # kosong = tanpa autentikasi (pengembangan lokal)
ALLOWED_TYPES = {"image/jpeg", "image/jpg", "image/png"}
THRESHOLDS = json.loads((Path(__file__).parent / "thresholds.json").read_text())

REASON_TEXT = {
    "BLURRY": ("Foto buram.", "Tahan HP dengan stabil dan pastikan fokus sebelum memotret."),
    "TILTED": ("Foto miring.", "Posisikan HP sejajar dengan meja dan ambil foto dari atas."),
    "NO_REFERENCE": ("Koin patokan tidak terdeteksi.", "Letakkan koin utuh di samping tangan dan pastikan seluruh koin terlihat."),
    "NAIL_CUT_OFF": ("Kuku terpotong tepi foto.", "Mundurkan kamera agar seluruh jari dan kuku terlihat utuh di dalam foto."),
    "NOT_A_HAND": ("Tangan dan kuku tidak terdeteksi.", "Foto harus memperlihatkan tangan dengan jari dan kuku yang jelas, bukan benda lain."),
    "NAILS_NOT_VISIBLE": ("Kuku tidak terlihat.", "Hadapkan kuku ke kamera sehingga seluruh kuku terlihat jelas."),
    "NAILS_INCOMPLETE": ("Kuku kurang lengkap.", "Perlihatkan 1 kuku (jempol) atau 4 kuku (empat jari) secara utuh dan jelas."),
}

app = FastAPI(title="Dinail.co AI Service", version="0.1.0")
_lock = threading.Lock()  # MediaPipe tidak thread-safe; proses satu foto per waktu


def _error(status: int, code: str, message: str):
    return JSONResponse(status_code=status, content={"api_version": API_VERSION, "status": "error", "code": code, "message": message})


STATIC_DIR = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


@app.get("/health")
def health():
    return {"status": "ok", "api_version": API_VERSION, "config": THRESHOLDS.get("config"), "auth_required": bool(API_KEY)}


ERROR_RESPONSES = {code: {"model": ErrorResponse} for code in (400, 401, 413, 415, 500)}


@app.post("/validate-photo", response_model=ValidatePhotoResponse, responses=ERROR_RESPONSES)
def validate_photo(file: UploadFile = File(...), coin_type: str = Form(None),
                   x_api_key: str = Header(None)):
    t0 = time.time()
    if API_KEY and x_api_key != API_KEY:
        return _error(401, "UNAUTHORIZED", "API key tidak valid atau tidak ada.")
    if file.content_type not in ALLOWED_TYPES:
        return _error(415, "UNSUPPORTED_TYPE", "Format file harus JPG atau PNG.")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return _error(413, "FILE_TOO_LARGE", f"Ukuran file melebihi {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not data:
        return _error(400, "INVALID_FILE", "File kosong.")
    try:
        img = decode_image(data)
    except InvalidImageError as e:
        return _error(400, "INVALID_FILE", str(e))
    try:
        with _lock:
            f = extract_features(img)
        codes = decide(f, THRESHOLDS)
    except Exception:
        return _error(500, "INTERNAL_ERROR", "Terjadi kesalahan saat memproses foto.")

    reasons = [{"code": c, "message": REASON_TEXT[c][0]} for c in codes]
    suggestions = [REASON_TEXT[c][1] for c in codes]
    return {
        "api_version": API_VERSION,
        "status": "ok",
        "is_eligible": len(codes) == 0,
        "rejection_reasons": reasons,
        "suggestions": suggestions,
        "checks": {
            "blur": {"passed": "BLURRY" not in codes, "score": round(float(f[THRESHOLDS["blur_key"]]), 3)},
            "tilt": {"passed": "TILTED" not in codes, "angle_deg": round(float(f["tilt"]), 1)},
            "hand_detected": {"passed": bool(f["n_nails"] > 0 or f["mp_found"])},
            "nail_complete": {"passed": not ({"NOT_A_HAND", "NAILS_NOT_VISIBLE", "NAIL_CUT_OFF", "NAILS_INCOMPLETE"} & set(codes)),
                              "detected": int(f["n_nails"]), "complete": int(f["n_complete"])},
            "reference_coin_present": {"passed": "NO_REFERENCE" not in codes},
        },
        # slot ukur: diisi modul ukur (bagian lain tim); sementara null dan selalu cek admin
        "measurement": {"nail_width_mm": None, "suggested_size": None, "needs_admin_check": True},
        "processing_time_ms": int((time.time() - t0) * 1000),
    }
