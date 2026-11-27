"""Ekstraksi fitur satu foto dan aturan keputusan (per jenis foto)."""
import re
import time
import cv2
import numpy as np
from .preprocessing import preprocess
from .checks import blur_score, blur_score_tenengrad, tilt_angle, find_circles, pick_coin, pick_coin_by_mask, coin_appearance_ok, sharpness_reblur
from .hand import mediapipe_landmarks
from .nails import detect_nails

TIPS = (4, 8, 12, 16, 20)
PHOTO_TYPES = ("thumb", "four_fingers")


def photo_type_from_name(name: str):
    """Foto tim: nomor ganjil = jempol, genap = empat jari (FOTO_001 = jempol, FOTO_002 = empat jari)."""
    m = re.search(r"FOTO_(\d+)", name)
    return None if not m else ("thumb" if int(m.group(1)) % 2 else "four_fingers")


def extract_features(bgr_in: np.ndarray) -> dict:
    t0 = time.time()
    bgr, gray = preprocess(bgr_in)
    f = {"work_h": int(gray.shape[0]), "work_w": int(gray.shape[1])}
    f["blur"] = blur_score(gray)
    f["tenengrad"] = blur_score_tenengrad(gray)
    f["lapvar_global"] = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    f["sharp_axis"] = sharpness_reblur(gray)
    f["tilt"], f["tilt_strength"] = tilt_angle(gray)
    circles = find_circles(gray)
    pts = mediapipe_landmarks(bgr)
    tips = pts[list(TIPS)] if pts is not None else None
    nd = detect_nails(bgr, gray, circles)
    coin = coin_appearance_ok(bgr, gray, pick_coin_by_mask(gray, circles, nd["mask"], tips))   # utama: lingkaran yang tidak menimpa kuku
    if coin is None or coin[3] < 0.45:
        alt = pick_coin(bgr, gray, circles, tips)                       # cadangan: dikenali dari relief dan warna koin
        if alt is not None and (coin is None or alt[3] > coin[3]):
            coin = alt
            nd = detect_nails(bgr, gray, circles, coin)
    f["n_nails"], f["n_all"], f["n_cut"], f["n_complete"] = nd["n_nails"], nd["n_all"], nd["n_cut"], nd["n_complete"]
    f["nail_conf"] = float(np.mean([x["conf"] for x in nd["nails"]])) if nd["nails"] else 0.0
    f["sharp_nail"] = -1.0
    if nd["n_nails"]:
        roi = cv2.dilate(nd["mask"], np.ones((15, 15), np.uint8))
        x, y, w, h = cv2.boundingRect(roi)
        if w >= 24 and h >= 24:
            f["sharp_nail"] = sharpness_reblur(gray[y:y + h, x:x + w])
    f["mp_found"] = pts is not None
    f["coin_found"] = coin is not None
    f["coin_support"] = coin[3] if coin else 0.0
    f["coin_cx"], f["coin_cy"], f["coin_r"] = (coin[0], coin[1], coin[2]) if coin else (-1.0, -1.0, -1.0)
    f["time_s"] = time.time() - t0
    return f


DEFAULT_T = dict(blur=0.35, blur_key="sharp_axis", sharp_nail=0.30, tilt=15.0, tilt_min_strength=0.10, coin=0.45)

MESSAGES = {
    "BLURRY": ("Foto buram.", "Tahan HP dengan stabil dan pastikan fokus sebelum memotret."),
    "TILTED": ("Foto miring.", "Posisikan HP sejajar dengan meja dan ambil foto dari atas."),
    "NO_REFERENCE": ("Koin patokan tidak terlihat di dalam foto.", "Letakkan koin utuh di samping tangan dan pastikan seluruh koin terlihat."),
    "NOT_A_HAND": ("Foto bukan foto tangan atau kuku tidak terdeteksi.", "Foto harus memperlihatkan tangan dengan jari dan kuku yang jelas, bukan benda lain."),
    "NAILS_NOT_VISIBLE": ("Kuku tidak terlihat.", "Hadapkan kuku ke kamera sehingga seluruh kuku terlihat jelas."),
    "NAIL_CUT_OFF": ("Jari atau kuku terpotong tepi foto.", "Mundurkan kamera agar seluruh jari dan kuku terlihat utuh di dalam foto."),
    "THUMB_NOT_VISIBLE": ("Jempol atau kuku jempol tidak terlihat jelas.", "Perlihatkan jempol dengan kukunya menghadap kamera."),
    "THUMB_TOO_MANY": ("Foto jempol memperlihatkan lebih dari satu jari.", "Untuk foto jempol, perlihatkan hanya jempol; gunakan jenis foto empat jari untuk keempat jari."),
    "FOUR_FINGERS_INCOMPLETE": ("Keempat jari atau kukunya tidak terlihat lengkap.", "Perlihatkan keempat jari dengan seluruh kuku terlihat jelas dan tidak terpotong."),
}


def decide(f: dict, T: dict = DEFAULT_T, photo_type=None):
    """Daftar kode alasan penolakan (kosong = lulus). Semua pemeriksaan tangan/kuku butuh bukti positif."""
    r = []
    sharp_nail_bad = f["n_nails"] > 0 and 0 <= f["sharp_nail"] < T.get("sharp_nail", 0.0)
    if f[T.get("blur_key", "blur")] < T["blur"] or sharp_nail_bad:
        r.append("BLURRY")
    if abs(f["tilt"]) > T["tilt"] and f["tilt_strength"] >= T["tilt_min_strength"]:
        r.append("TILTED")
    if (not f["coin_found"]) or f["coin_support"] < T["coin"]:
        r.append("NO_REFERENCE")
    n = f["n_nails"]
    if n == 0:
        r.append("NAILS_NOT_VISIBLE" if f["mp_found"] else "NOT_A_HAND")
    elif f["n_cut"] > 0:
        r.append("NAIL_CUT_OFF")
    else:
        t = photo_type or ("thumb" if n == 1 else "four_fingers")
        if t == "thumb":
            if n >= 3:
                r.append("THUMB_TOO_MANY")
            elif n != 1:
                r.append("THUMB_NOT_VISIBLE")
        elif n < 4:
            r.append("FOUR_FINGERS_INCOMPLETE")
    return r
