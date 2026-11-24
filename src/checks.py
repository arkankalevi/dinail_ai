"""Pemeriksaan kualitas foto berbasis OpenCV."""
import cv2
import numpy as np


def blur_score(gray: np.ndarray, cell: int = 48) -> float:
    """Ketajaman lokal: persentil ke-90 varians Laplacian per sel.
    Lebih tahan terhadap latar polos daripada varians Laplacian global."""
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    h, w = gray.shape
    vals = []
    for y in range(0, h - cell + 1, cell):
        for x in range(0, w - cell + 1, cell):
            vals.append(lap[y:y + cell, x:x + cell].var())
    return float(np.percentile(vals, 90)) if vals else 0.0


def blur_score_tenengrad(gray: np.ndarray) -> float:
    """Konfigurasi pembanding: Tenengrad (rata-rata kuadrat gradien Sobel)."""
    gx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
    g = gx ** 2 + gy ** 2
    return float(np.percentile(g, 95))


def _axis_sharp(g0, g1, axis, pct=97, minv=6.0):
    k = (1, 0) if axis == 0 else (0, 1)
    d0 = np.abs(cv2.Sobel(g0, cv2.CV_32F, k[0], k[1], ksize=3))
    d1 = np.abs(cv2.Sobel(g1, cv2.CV_32F, k[0], k[1], ksize=3))
    m = d0 >= max(float(np.percentile(d0, pct)), minv)
    if m.sum() < 200:
        return None
    return float(1.0 - d1[m].sum() / d0[m].sum())


def sharpness_reblur(gray: np.ndarray, sigma: float = 2.0) -> float:
    """Ketajaman tanpa-referensi: seberapa banyak tepi kuat 'hilang' bila gambar di-blur lagi.
    Foto tajam kehilangan banyak energi tepi (skor tinggi), foto buram hampir tidak berubah (skor rendah).
    Dihitung per sumbu (horizontal/vertikal) dan diambil yang terkecil agar blur gerak ikut terdeteksi."""
    g0 = gray.astype(np.float32)
    g1 = cv2.GaussianBlur(g0, (0, 0), sigma)
    v = [x for x in (_axis_sharp(g0, g1, 0), _axis_sharp(g0, g1, 1)) if x is not None]
    return min(v) if v else 0.0


def tilt_angle(gray: np.ndarray):
    """Sudut dominan struktur gambar terhadap sumbu horizontal/vertikal (derajat, -45..45).
    Orientasi gradien dilipat modulo 90 derajat (pakai 4*theta)."""
    g = cv2.GaussianBlur(gray, (5, 5), 0)
    gx = cv2.Sobel(g, cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_64F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    thr = np.percentile(mag, 85)
    m = mag > thr
    th = np.arctan2(gy[m], gx[m])
    wgt = mag[m]
    z = (wgt * np.exp(1j * 4 * th)).sum()
    strength = float(abs(z) / wgt.sum())
    ang = float(np.degrees(np.angle(z) / 4.0))
    return ang, strength


def find_reference_coin(gray: np.ndarray, exclude_pts=None, min_frac: float = 0.025, max_frac: float = 0.10, exclude_mask=None):
    """Pengecekan koin sederhana (khusus validasi 'tanpa patokan').
    Bukan pengukur skala; deteksi koin lengkap adalah modul terpisah."""
    h, w = gray.shape
    m = max(h, w)
    g = cv2.medianBlur(gray, 5)
    circles = cv2.HoughCircles(
        g, cv2.HOUGH_GRADIENT_ALT, dp=1.5, minDist=m / 10,
        param1=200, param2=0.8, minRadius=int(min_frac * m), maxRadius=int(max_frac * m))
    if circles is None:
        return None
    edges = cv2.Canny(g, 60, 150)
    best, best_s = None, 0.0
    for cx, cy, r in circles[0]:
        if exclude_mask is not None:
            # lingkaran yang sebagian besar menimpa kuku bukan koin
            disk = np.zeros_like(exclude_mask)
            cv2.circle(disk, (int(cx), int(cy)), max(int(r * 0.9), 1), 255, -1)
            if (exclude_mask[disk > 0] > 0).mean() > 0.2:
                continue
        if exclude_pts is not None and len(exclude_pts):
            # lingkaran tepat di ujung jari (kuku) bukan koin
            if np.min(np.hypot(exclude_pts[:, 0] - cx, exclude_pts[:, 1] - cy)) < 1.3 * r:
                continue
        n = 120
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        hit = 0
        for dr in (-2, -1, 0, 1, 2):
            xs = np.clip((cx + (r + dr) * np.cos(t)).astype(int), 0, w - 1)
            ys = np.clip((cy + (r + dr) * np.sin(t)).astype(int), 0, h - 1)
            hit = max(hit, 0)
        xs = np.clip((cx + r * np.cos(t)).astype(int), 0, w - 1)
        ys = np.clip((cy + r * np.sin(t)).astype(int), 0, h - 1)
        # dukungan tepi: ada piksel tepi dalam radius 3 px dari tiap titik keliling
        ed = cv2.dilate(edges, np.ones((5, 5), np.uint8))
        s = float((ed[ys, xs] > 0).mean())
        inside = cx - r >= 0 and cy - r >= 0 and cx + r <= w and cy + r <= h
        if s > best_s and inside:
            best, best_s = (float(cx), float(cy), float(r)), s
    return (best, best_s) if best else None


def find_circles(gray: np.ndarray, min_frac: float = 0.025, max_frac: float = 0.14):
    """Semua lingkaran kandidat (cx, cy, r, dukungan tepi), tanpa pemilihan koin."""
    h, w = gray.shape
    m = max(h, w)
    g = cv2.medianBlur(gray, 5)
    circles = cv2.HoughCircles(g, cv2.HOUGH_GRADIENT_ALT, dp=1.5, minDist=m / 10, param1=200, param2=0.8,
                               minRadius=int(min_frac * m), maxRadius=int(max_frac * m))
    if circles is None:
        return []
    ed = cv2.dilate(cv2.Canny(g, 60, 150), np.ones((5, 5), np.uint8))
    out = []
    t = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    for cx, cy, r in circles[0]:
        xs = np.clip((cx + r * np.cos(t)).astype(int), 0, w - 1)
        ys = np.clip((cy + r * np.sin(t)).astype(int), 0, h - 1)
        out.append((float(cx), float(cy), float(r), float((ed[ys, xs] > 0).mean())))
    return out
