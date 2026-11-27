"""Layanan AI validasi foto ukuran kuku (FastAPI). Kontrak: POST /v1/analyze (Hima dan FS)."""
import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI, File, Form, Header, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from src.preprocessing import decode_image, InvalidImageError
from src.features import extract_features, decide, MESSAGES, PHOTO_TYPES
from app.schemas import API_VERSION, AnalyzeResponse

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "12")) * 1024 * 1024
API_KEY = os.getenv("API_KEY", "")  # kosong = tanpa autentikasi (pengembangan lokal)
ALLOWED_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
THRESHOLDS = json.loads((Path(__file__).parent / "thresholds.json").read_text())
STATIC_DIR = Path(__file__).parent / "static"

# diameter resmi koin (mm), Bank Indonesia; Rp500 TE2003 27,00 dan TE2016 27,20
COIN_MM = {"50": 20.0, "100": 23.0, "200": 25.0, "500": 27.0, "1000": 24.1}
PHOTO_TYPE_ALIASES = {"thumb": "thumb", "jempol": "thumb", "four_fingers": "four_fingers", "empat_jari": "four_fingers", "empat jari": "four_fingers"}

app = FastAPI(title="Dinail.co AI Service", version=API_VERSION)
_lock = threading.Lock()  # MediaPipe tidak thread-safe; proses satu foto per waktu


def _unprocessable(field: str, msg: str):
    return JSONResponse(status_code=422, content={"detail": [{"loc": ["body", field], "msg": msg, "type": "value_error"}]})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


@app.get("/health")
def health():
    return {"status": "ok", "api_version": API_VERSION, "auth_required": bool(API_KEY)}


def _coin_block(f, scale_x, coin_type, manual_diameter):
    found = bool(f["coin_found"]) and f["coin_support"] >= THRESHOLDS["coin"]
    block = dict(found=found, center_px=None, radius_px=None, diameter_px=None, score=None, type=coin_type, diameter_mm=None,
                 alternatives=[], source=None)
    if found:
        # koordinat dikembalikan ke piksel gambar ASLI (fitur dihitung pada gambar yang dikecilkan)
        block.update(center_px=[round(f["coin_cx"] * scale_x, 1), round(f["coin_cy"] * scale_x, 1)],
                     radius_px=round(f["coin_r"] * scale_x, 1), diameter_px=round(2 * f["coin_r"] * scale_x, 1),
                     score=round(float(f["coin_support"]), 3), source="auto")
    if manual_diameter:
        block.update(found=True, diameter_px=round(float(manual_diameter), 1), radius_px=round(float(manual_diameter) / 2, 1),
                     source="manual")
    if coin_type:
        d = COIN_MM[coin_type]
        block["diameter_mm"] = d
        alts = [{"type": t, "diameter_mm": v} for t, v in COIN_MM.items() if t != coin_type and abs(v - d) < 1.0]
        if coin_type == "500":
            alts.append({"type": "500", "diameter_mm": 27.2, "note": "seri TE2016"})
        block["alternatives"] = alts
    return block


@app.post("/v1/analyze", response_model=AnalyzeResponse, response_model_by_alias=True)
def analyze(image: UploadFile = File(...), coin: Optional[str] = Form(None), nail_width_px: Optional[float] = Form(None),
            coin_diameter_px: Optional[float] = Form(None), photo_type: Optional[str] = Form(None),
            x_api_key: Optional[str] = Header(None)):
    t0 = time.time()
    if API_KEY and x_api_key != API_KEY:
        return JSONResponse(status_code=401, content={"detail": "API key tidak valid atau tidak ada."})
    coin = (coin or "").strip() or None
    if coin is not None and coin not in COIN_MM:
        return _unprocessable("coin", "coin harus salah satu dari 50, 100, 200, 500, 1000.")
    for name, val in (("nail_width_px", nail_width_px), ("coin_diameter_px", coin_diameter_px)):
        if val is not None and not (val > 0):
            return _unprocessable(name, f"{name} harus lebih besar dari 0.")
    ptype = None
    if photo_type and photo_type.strip():
        ptype = PHOTO_TYPE_ALIASES.get(photo_type.strip().lower())
        if ptype is None:
            return _unprocessable("photo_type", "photo_type harus 'thumb' (jempol) atau 'four_fingers' (empat jari).")
    if image.content_type not in ALLOWED_TYPES:
        return _unprocessable("image", "Format gambar harus JPEG, PNG, atau WebP.")
    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return JSONResponse(status_code=413, content={"detail": f"Ukuran gambar melebihi {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."})
    if not data:
        return _unprocessable("image", "File gambar kosong.")
    try:
        img = decode_image(data)
    except InvalidImageError as e:
        return _unprocessable("image", str(e))
    try:
        with _lock:
            f = extract_features(img)
    except Exception:
        return JSONResponse(status_code=500, content={"detail": "Terjadi kesalahan saat memproses foto."})

    h0, w0 = img.shape[:2]
    scale_x = w0 / f["work_w"]                  # piksel gambar asli per piksel gambar kerja
    warnings = []
    codes = decide(f, THRESHOLDS, ptype)
    if coin_diameter_px:                         # jalur admin: diameter koin diukur manual, deteksi koin tidak dipersyaratkan
        codes = [c for c in codes if c != "NO_REFERENCE"]
        warnings.append("Diameter koin dimasukkan manual (jalur admin).")
    inferred = ptype or ("thumb" if f["n_nails"] == 1 else "four_fingers" if f["n_nails"] >= 4 else None)
    if ptype is None:
        warnings.append("photo_type tidak dikirim; jenis foto ditebak dari jumlah kuku yang terlihat.")

    coin_block = _coin_block(f, scale_x, coin, coin_diameter_px)
    diameter_px = coin_block["diameter_px"]
    scale = None
    if diameter_px and coin_block["diameter_mm"]:
        scale = round(diameter_px / coin_block["diameter_mm"], 3)
    if coin is None:
        warnings.append("Jenis koin belum dipilih; skala (px/mm) belum bisa dihitung.")
    elif coin_block["alternatives"]:
        warnings.append("Jenis koin ambigu (selisih diameter kurang dari 1 mm dengan jenis lain); hasil ukur harus dicek admin.")
    width_mm = None
    if nail_width_px:
        if scale:
            width_mm = round(nail_width_px / scale, 2)
        else:
            warnings.append("nail_width_px diterima tetapi skala belum tersedia, jadi lebar kuku (mm) belum dihitung.")
    warnings.append("Hasil ukur selalu perlu dicek admin.")

    sharp = round(float(f[THRESHOLDS["blur_key"]]), 3)
    nail_codes = {"NOT_A_HAND", "NAILS_NOT_VISIBLE", "NAIL_CUT_OFF", "THUMB_NOT_VISIBLE", "THUMB_TOO_MANY", "FOUR_FINGERS_INCOMPLETE"}
    quality = {
        "pass": not codes,
        "reasons": [f"{MESSAGES[c][0]} {MESSAGES[c][1]}" for c in codes],
        "codes": codes,
        "metrik": {"ketajaman": sharp, "kemiringan_derajat": round(float(f["tilt"]), 1), "kuku_terdeteksi": int(f["n_nails"]),
                   "kuku_terpotong": int(f["n_cut"]), "skor_koin": round(float(f["coin_support"]), 3), "jenis_foto": inferred},
        "checks": {
            "blur": {"pass": "BLURRY" not in codes, "score": sharp},
            "tilt": {"pass": "TILTED" not in codes, "angle_deg": round(float(f["tilt"]), 1)},
            "coin": {"pass": "NO_REFERENCE" not in codes},
            "hand": {"pass": f["n_nails"] > 0 or bool(f["mp_found"])},
            "nails": {"pass": not (nail_codes & set(codes)), "detected": int(f["n_nails"]), "cut": int(f["n_cut"])},
        },
    }
    return {"ok": True, "quality": quality, "coin": coin_block, "scale_px_per_mm": scale,
            "nail": {"width_px": nail_width_px, "width_mm": width_mm,
                     "suggestion": {"size": None, "note": "Tabel konversi pemilik belum diisi; tidak ditebak."}},
            "warnings": warnings, "elapsed_ms": int((time.time() - t0) * 1000), "api_version": API_VERSION, "photo_type": inferred}
