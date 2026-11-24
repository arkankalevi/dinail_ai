"""Detektor kuku: segmentasi U-Net (ONNX) dijalankan lewat OpenCV DNN, lalu dihitung kuku utuh/terpotong."""
import os
import cv2
import numpy as np

S = 256
MODEL_PATH = os.getenv("NAIL_MODEL", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "nail_unet.onnx"))
_net = None


def _get_net():
    global _net
    if _net is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(f"Model kuku tidak ditemukan: {MODEL_PATH}")
        _net = cv2.dnn.readNetFromONNX(MODEL_PATH)
    return _net


def _letterbox(img, size=S):
    h, w = img.shape[:2]
    s = size / max(h, w)
    nh, nw = max(1, int(round(h * s))), max(1, int(round(w * s)))
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    canvas = np.full((size, size, 3), 114, np.uint8)
    canvas[:nh, :nw] = r
    return canvas, nh, nw


def nail_probability(bgr: np.ndarray, tta: bool = True) -> np.ndarray:
    """Peta peluang kuku (float32, ukuran sama dengan bgr)."""
    H, W = bgr.shape[:2]
    canvas, nh, nw = _letterbox(bgr)
    net = _get_net()
    variants = [(lambda a: a, lambda a: a)]
    if tta:
        variants += [(lambda a: a[:, ::-1], lambda a: a[:, ::-1]), (lambda a: a[::-1], lambda a: a[::-1]),
                     (lambda a: a[::-1, ::-1], lambda a: a[::-1, ::-1])]
    acc = np.zeros((S, S), np.float32)
    for fwd, inv in variants:
        inp = np.ascontiguousarray(fwd(canvas))
        net.setInput(cv2.dnn.blobFromImage(inp, 1 / 255.0, (S, S), swapRB=True))
        out = net.forward()[0, 0]
        acc += inv(1.0 / (1.0 + np.exp(-out))).astype(np.float32)
    prob = acc / len(variants)
    prob = prob[:nh, :nw]
    return cv2.resize(prob, (W, H), interpolation=cv2.INTER_LINEAR)


def detect_nails(bgr: np.ndarray, gray=None, prob_thr: float = 0.7, min_area_frac: float = 0.0006, max_area_frac: float = 0.03,
                 size_lo: float = 0.5, size_hi: float = 3.0, border_frac: float = 0.012, tta: bool = True) -> dict:
    """Jumlah kuku, jumlah yang terpotong tepi foto, dan mask gabungan.
    Penyaringan: ukuran masuk akal, bukan bagian koin (lingkaran besar yang menutupi komponen),
    dan ukuran mirip antar kuku dalam satu foto."""
    from .checks import find_circles
    H, W = bgr.shape[:2]
    if gray is None:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    prob = nail_probability(bgr, tta)
    m = (prob >= prob_thr).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m)
    circles = [c for c in find_circles(gray) if c[3] >= 0.5]
    margin = max(2, int(border_frac * max(H, W)))
    cand = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if a < min_area_frac * H * W or a > max_area_frac * H * W:
            continue
        req = float(np.sqrt(a / np.pi)); cx, cy = cent[i]
        if any(r > 1.25 * req and np.hypot(cx - ccx, cy - ccy) < 0.6 * r for ccx, ccy, r, _ in circles):
            continue                       # komponen itu adalah koin
        cut = x <= margin or y <= margin or x + w >= W - margin or y + h >= H - margin
        cand.append(dict(idx=i, bbox=(int(x), int(y), int(w), int(h)), area=int(a), center=(float(cx), float(cy)), cut=bool(cut),
                         conf=float(prob[lab == i].mean())))
    if len(cand) >= 2:
        med = float(np.median([c["area"] for c in cand]))
        cand = [c for c in cand if size_lo * med <= c["area"] <= size_hi * med]
    mask = np.zeros((H, W), np.uint8)
    for c in cand:
        mask[lab == c.pop("idx")] = 255
    return dict(n_nails=len(cand), n_cut=sum(c["cut"] for c in cand), n_complete=sum(not c["cut"] for c in cand),
                nails=cand, mask=mask, prob=prob, max_prob=float(prob.max()))
