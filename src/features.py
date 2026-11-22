"""Ekstraksi fitur mentah satu foto (dipisah dari keputusan agar threshold mudah dikalibrasi)."""
import time
import cv2
import numpy as np
from .preprocessing import preprocess
from .checks import blur_score, blur_score_tenengrad, tilt_angle, find_reference_coin, sharpness_reblur
from .hand import mediapipe_landmarks
from .hand_grabcut import hand_mask

TIPS = (4, 8, 12, 16, 20)
MARGIN = 0.02


def _border_fracs(m):
    h, w = m.shape
    b = m > 0
    return dict(top=b[0, :].mean(), bottom=b[h - 1, :].mean(), left=b[:, 0].mean(), right=b[:, w - 1].mean())


def extract_features(bgr_in: np.ndarray) -> dict:
    t0 = time.time()
    bgr, gray = preprocess(bgr_in)
    h, w = gray.shape
    f = {}
    f["blur"] = blur_score(gray)
    f["tenengrad"] = blur_score_tenengrad(gray)
    f["lapvar_global"] = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    f["sharp_axis"] = sharpness_reblur(gray)
    f["tilt"], f["tilt_strength"] = tilt_angle(gray)
    # landmark MediaPipe
    pts = mediapipe_landmarks(bgr)
    tips = pts[list(TIPS)] if pts is not None else None
    coin = find_reference_coin(gray, tips)
    f["coin_found"] = coin is not None
    f["coin_support"] = coin[1] if coin else 0.0
    f["mp_found"] = pts is not None
    f["mp_cut"] = False
    if pts is not None:
        mx, my = MARGIN * w, MARGIN * h
        for i in TIPS:
            x, y = pts[i]
            if x < mx or y < my or x > w - mx or y > h - my:
                f["mp_cut"] = True
    # segmentasi tangan (GrabCut berbasis warna meja di sekitar koin)
    f["mask_eval"] = coin is not None
    f["mask_area"] = 0.0
    f["mask_plausible"] = False
    f["mask_cut"] = False
    for k in ("top", "bottom", "left", "right"):
        f["fr_" + k] = 0.0
    if coin is not None:
        m = hand_mask(bgr, coin)
        if m is not None:
            area = float((m > 0).mean())
            fr = _border_fracs(m)
            f["mask_area"] = area
            touching = sum(v > 0 for v in fr.values())
            f["mask_plausible"] = 0.02 <= area <= 0.55 and touching >= 1
            for k, v in fr.items():
                f["fr_" + k] = float(v)
    f["time_s"] = time.time() - t0
    return f


DEFAULT_T = dict(blur=100.0, tilt=12.0, tilt_min_strength=0.10, coin=0.40, cut_frac=0.03, hand_area=0.02)

OPP = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def mask_cut_opposite(f, thr):
    """Tangan masuk dari satu tepi (tepi dengan sentuhan terbesar); ujung jari ada di tepi seberangnya.
    Jika mask menyentuh tepi seberang itu, ujung jari terpotong."""
    fr = {k: f["fr_" + k] for k in OPP}
    entry = max(fr, key=fr.get)
    return fr[OPP[entry]] > thr


def decide(f: dict, T: dict = DEFAULT_T):
    """Kembalikan daftar kode alasan (kosong = layak).
    Semua pemeriksaan tangan/kuku harus punya BUKTI POSITIF untuk lulus:
    - tangan: landmark MediaPipe, atau mask tangan yang masuk akal (butuh koin)
    - kuku/jari utuh: hanya terverifikasi bila landmark MediaPipe ditemukan dan kelima ujung jari ada di dalam frame
    """
    r = []
    if f[T.get("blur_key", "blur")] < T["blur"]:
        r.append("BLURRY")
    if abs(f["tilt"]) > T["tilt"] and f["tilt_strength"] >= T["tilt_min_strength"]:
        r.append("TILTED")
    if (not f["coin_found"]) or f["coin_support"] < T["coin"]:
        r.append("NO_REFERENCE")
    hand_ok = bool(f["mp_found"]) or (bool(f["mask_plausible"]) and f["mask_area"] >= T["hand_area"])
    if not hand_ok:
        r.append("NOT_A_HAND")
    elif f["mp_found"] and f["mp_cut"]:
        r.append("NAIL_CUT_OFF")
    elif not f["mp_found"]:
        r.append("NAILS_UNVERIFIED")   # tangan ada, tetapi jari dan kuku belum bisa dipastikan utuh
    return r
