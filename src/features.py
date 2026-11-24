"""Ekstraksi fitur mentah satu foto dan aturan keputusan."""
import time
import cv2
import numpy as np
from .preprocessing import preprocess
from .checks import blur_score, blur_score_tenengrad, tilt_angle, find_reference_coin, sharpness_reblur
from .hand import mediapipe_landmarks
from .nails import detect_nails

TIPS = (4, 8, 12, 16, 20)
ALLOWED_NAIL_COUNTS = (1, 4, 5)   # 1 = jempol, 4 = empat jari, 5 = semua jari


def extract_features(bgr_in: np.ndarray) -> dict:
    t0 = time.time()
    bgr, gray = preprocess(bgr_in)
    f = {}
    f["blur"] = blur_score(gray)
    f["tenengrad"] = blur_score_tenengrad(gray)
    f["lapvar_global"] = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    f["sharp_axis"] = sharpness_reblur(gray)
    f["tilt"], f["tilt_strength"] = tilt_angle(gray)
    # kuku (U-Net) dan tangan (MediaPipe Hands)
    nd = detect_nails(bgr, gray)
    f["n_nails"], f["n_cut"], f["n_complete"] = nd["n_nails"], nd["n_cut"], nd["n_complete"]
    f["nail_conf"] = float(np.mean([x["conf"] for x in nd["nails"]])) if nd["nails"] else 0.0
    f["nail_area_frac"] = float((nd["mask"] > 0).mean())
    # ketajaman khusus di area kuku (tepi kuku harus tajam)
    f["sharp_nail"] = -1.0
    if nd["n_nails"]:
        roi = cv2.dilate(nd["mask"], np.ones((15, 15), np.uint8))
        x, y, w, h = cv2.boundingRect(roi)
        if w >= 24 and h >= 24:
            f["sharp_nail"] = sharpness_reblur(gray[y:y + h, x:x + w])
    pts = mediapipe_landmarks(bgr)
    f["mp_found"] = pts is not None
    # koin patokan (pengecekan sederhana); lingkaran di atas kuku diabaikan
    coin = find_reference_coin(gray, pts[list(TIPS)] if pts is not None else None, exclude_mask=nd["mask"])
    f["coin_found"] = coin is not None
    f["coin_support"] = coin[1] if coin else 0.0
    f["time_s"] = time.time() - t0
    return f


DEFAULT_T = dict(blur=0.45, blur_key="sharp_axis", sharp_nail=0.0, tilt=11.0, tilt_min_strength=0.10, coin=0.4,
                 allowed_counts=list(ALLOWED_NAIL_COUNTS))


def decide(f: dict, T: dict = DEFAULT_T):
    """Daftar kode alasan penolakan (kosong = layak). Semua pemeriksaan tangan/kuku butuh bukti positif."""
    r = []
    sharp_nail_bad = f["n_nails"] > 0 and 0 <= f["sharp_nail"] < T.get("sharp_nail", 0.0)
    if f[T.get("blur_key", "blur")] < T["blur"] or sharp_nail_bad:
        r.append("BLURRY")
    if abs(f["tilt"]) > T["tilt"] and f["tilt_strength"] >= T["tilt_min_strength"]:
        r.append("TILTED")
    if (not f["coin_found"]) or f["coin_support"] < T["coin"]:
        r.append("NO_REFERENCE")
    if f["n_nails"] == 0:
        r.append("NAILS_NOT_VISIBLE" if f["mp_found"] else "NOT_A_HAND")
    elif f["n_cut"] > 0:
        r.append("NAIL_CUT_OFF")
    elif f["n_complete"] not in T.get("allowed_counts", ALLOWED_NAIL_COUNTS):
        r.append("NAILS_INCOMPLETE")
    return r
