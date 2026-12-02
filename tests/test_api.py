import glob
import cv2, numpy as np
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
GOOD_FOUR = "data/raw/FOTO_012.jpg"    # foto empat jari yang lulus
GOOD_THUMB = "data/raw/FOTO_011.jpg"   # foto jempol yang lulus
TOP = {"ok", "quality", "coin", "scale_px_per_mm", "nail", "warnings", "elapsed_ms"}


def enc(img, ext=".jpg"):
    ok, buf = cv2.imencode(ext, img)
    return buf.tobytes()


def post(data, ctype="image/jpeg", name="x.jpg", **form):
    return client.post("/v1/analyze", files={"image": (name, data, ctype)}, data=form)


def analyze(path_or_img, ptype=None, **form):
    img = cv2.imread(path_or_img) if isinstance(path_or_img, str) else path_or_img
    if ptype:
        form["photo_type"] = ptype
    return post(enc(img), **form).json()


def codes(j):
    return j["quality"]["codes"]


def _object_photo():
    rng = np.random.default_rng(7)
    img = np.full((900, 1200, 3), (70, 110, 150), np.uint8) + rng.integers(0, 25, (900, 1200, 3), dtype=np.uint8)
    cv2.rectangle(img, (200, 250), (700, 650), (90, 90, 95), -1)
    cv2.ellipse(img, (600, 700), (180, 60), 20, 0, 360, (45, 60, 85), -1)
    return img


def test_health():
    assert client.get("/health").json()["status"] == "ok"


# ---------- validasi input (tanpa foto tim)
def test_missing_image_is_422():
    assert client.post("/v1/analyze", data={"coin": "100"}).status_code == 422


@pytest.mark.parametrize("bad", [{"coin": "5000"}, {"coin": "abc"}, {"nail_width_px": "-3"}, {"coin_diameter_px": "0"}, {"photo_type": "kaki"}])
def test_bad_form_values_are_422(bad):
    r = post(enc(_object_photo()), **bad)
    assert r.status_code == 422 and "detail" in r.json()


def test_corrupt_empty_and_wrong_type_are_422():
    assert post(b"bukan gambar").status_code == 422
    assert post(b"").status_code == 422
    assert post(b"%PDF-1.4", ctype="application/pdf", name="a.pdf").status_code == 422


def test_too_large_is_413(monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "MAX_UPLOAD_BYTES", 1000)
    assert post(enc(_object_photo())).status_code == 413


def test_object_photo_is_rejected_as_not_a_hand():
    for t in ("thumb", "four_fingers"):
        j = analyze(_object_photo(), t)
        assert j["ok"] is True and j["quality"]["pass"] is False
        assert codes(j) == ["NOT_A_HAND"] and j["quality"]["checks"]["hand"]["pass"] is False   # kategori tangan tidak boleh lulus
        assert j["quality"]["checks"]["nails"].get("skipped") is True
        assert all(isinstance(x, str) and x for x in j["quality"]["reasons"])


def test_blurry_photo_stops_and_asks_reupload():
    img = cv2.GaussianBlur(_object_photo(), (0, 0), 6)
    j = analyze(img, "four_fingers")
    assert j["quality"]["pass"] is False and codes(j) == ["BLURRY"]
    ch = j["quality"]["checks"]
    assert ch["blur"]["pass"] is False and all(ch[k].get("skipped") is True for k in ("tilt", "coin", "hand", "nails"))   # tidak dilanjutkan
    msg = j["quality"]["reasons"][0].lower()
    assert "upload foto ulang" in msg and "miring" in msg and "koin" in msg and "kuku" in msg
    assert any("tidak dilanjutkan" in w for w in j["warnings"])


def test_manual_coin_diameter_and_scale():
    j = analyze(_object_photo(), "thumb", coin="100", coin_diameter_px="230", nail_width_px="46")
    assert j["coin"]["source"] == "manual" and j["coin"]["diameter_px"] == 230.0 and j["coin"]["diameter_mm"] == 23.0
    assert j["scale_px_per_mm"] == pytest.approx(10.0, abs=0.001)
    assert j["nail"]["width_px"] == 46.0 and j["nail"]["width_mm"] == pytest.approx(4.6, abs=0.01)
    assert j["nail"]["suggestion"]["size"] is None
    assert "NO_REFERENCE" not in codes(j)        # jalur admin: koin tidak dipersyaratkan terdeteksi otomatis


def test_no_coin_type_means_no_scale():
    j = analyze(_object_photo(), "thumb", nail_width_px="50")
    assert j["scale_px_per_mm"] is None and j["nail"]["width_mm"] is None and j["coin"]["type"] is None
    assert any("Jenis koin belum dipilih" in w for w in j["warnings"])


def test_coin_alternatives():
    j = analyze(_object_photo(), "thumb", coin="200")
    assert {"type": "1000", "diameter_mm": 24.1, "note": None} in j["coin"]["alternatives"]
    j = analyze(_object_photo(), "thumb", coin="500")
    assert any(a.get("note") == "seri TE2016" and a["diameter_mm"] == 27.2 for a in j["coin"]["alternatives"])


def test_api_key(monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "API_KEY", "rahasia")
    assert client.get("/health").json()["auth_required"] is True
    assert post(enc(_object_photo())).status_code == 401
    r = client.post("/v1/analyze", files={"image": ("x.jpg", enc(_object_photo()), "image/jpeg")}, headers={"X-API-Key": "rahasia"})
    assert r.status_code == 200


# ---------- butuh foto tim di data/raw
@pytest.mark.needs_photos
def test_contract_shape_and_good_four_fingers_passes():
    j = analyze(GOOD_FOUR, "four_fingers", coin="500", nail_width_px="80")
    assert TOP <= set(j) and j["ok"] is True
    assert j["quality"]["pass"] is True and j["quality"]["reasons"] == []
    assert {"found", "center_px", "radius_px", "diameter_px", "score", "type", "diameter_mm", "alternatives"} <= set(j["coin"])
    assert j["coin"]["found"] is True and j["coin"]["type"] == "500" and j["coin"]["diameter_mm"] == 27.0
    assert {"width_px", "width_mm", "suggestion"} <= set(j["nail"]) and j["nail"]["suggestion"]["size"] is None
    # koordinat dalam piksel gambar ASLI
    h, w = cv2.imread(GOOD_FOUR).shape[:2]
    cx, cy = j["coin"]["center_px"]
    assert 0 <= cx <= w and 0 <= cy <= h
    assert j["scale_px_per_mm"] == pytest.approx(j["coin"]["diameter_px"] / 27.0, abs=0.01)
    assert j["nail"]["width_mm"] == pytest.approx(80 / j["scale_px_per_mm"], abs=0.01)


@pytest.mark.needs_photos
def test_good_thumb_passes():
    j = analyze(GOOD_THUMB, "thumb")
    assert j["quality"]["pass"] is True and j["quality"]["metrik"]["kuku_terdeteksi"] == 1


@pytest.mark.needs_photos
def test_all_checks_pass_for_sharp_straight_photo():
    j = analyze(GOOD_FOUR, "four_fingers")
    assert all(c["pass"] is True for c in j["quality"]["checks"].values())


@pytest.mark.needs_photos
def test_wrong_photo_type_is_rejected():
    j = analyze(GOOD_FOUR, "thumb")                                          # empat jari dikirim sebagai jempol
    assert j["quality"]["pass"] is False and "THUMB_TOO_MANY" in codes(j)
    assert j["quality"]["checks"]["nails"]["detected"] == 4 and "4 kuku" in j["quality"]["reasons"][0]   # tetap terdeteksi 4 kuku, bukan 1
    assert analyze(GOOD_THUMB, "four_fingers")["quality"]["pass"] is False  # jempol dikirim sebagai empat jari


@pytest.mark.needs_photos
def test_four_finger_photo_all_criteria_pass():
    j = analyze(GOOD_FOUR, "four_fingers")
    ch = j["quality"]["checks"]
    assert j["quality"]["pass"] is True
    assert all(ch[k]["pass"] is True for k in ("blur", "tilt", "coin", "hand", "nails")) and ch["nails"]["detected"] >= 4


@pytest.mark.needs_photos
def test_photo_type_inferred_when_missing():
    j = analyze(GOOD_FOUR)
    assert j["quality"]["pass"] is True and j["photo_type"] == "four_fingers"
    assert any("photo_type tidak dikirim" in w for w in j["warnings"])


@pytest.mark.needs_photos
def test_png_and_webp_accepted():
    img = cv2.imread(GOOD_FOUR)
    assert post(enc(img, ".png"), ctype="image/png", name="a.png", photo_type="four_fingers").status_code == 200
    assert post(enc(img, ".webp"), ctype="image/webp", name="a.webp", photo_type="four_fingers").status_code == 200


@pytest.mark.needs_photos
@pytest.mark.parametrize("sigma", [2.5])
def test_blurry_rejected_with_reason(sigma):
    j = analyze(cv2.GaussianBlur(cv2.imread(GOOD_FOUR), (0, 0), sigma), "four_fingers")
    assert j["quality"]["pass"] is False and "BLURRY" in codes(j) and j["quality"]["checks"]["blur"]["pass"] is False
    assert any("buram" in r.lower() for r in j["quality"]["reasons"])


@pytest.mark.needs_photos
def test_motion_blur_rejected():
    k = np.zeros((15, 15), np.float32); k[7, :] = 1 / 15
    assert "BLURRY" in codes(analyze(cv2.filter2D(cv2.imread(GOOD_FOUR), -1, k), "four_fingers"))


@pytest.mark.needs_photos
@pytest.mark.parametrize("angle", [30, 45])
def test_tilted_rejected(angle):
    img = cv2.imread(GOOD_FOUR); h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    j = analyze(cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT), "four_fingers")
    assert j["quality"]["pass"] is False and "TILTED" in codes(j)


@pytest.mark.needs_photos
def test_missing_coin_rejected():
    from src.preprocessing import preprocess
    from src.checks import find_reference_coin
    from src.synth import remove_coin
    bgr, gray = preprocess(cv2.imread(GOOD_FOUR))
    j = analyze(remove_coin(bgr, find_reference_coin(gray)), "four_fingers")
    assert j["quality"]["pass"] is False and "NO_REFERENCE" in codes(j) and j["coin"]["found"] is False
    assert j["quality"]["checks"]["coin"]["pass"] is False


@pytest.mark.needs_photos
def test_cut_off_nail_rejected():
    from src.nails import detect_nails
    from src.preprocessing import preprocess
    bgr, gray = preprocess(cv2.imread(GOOD_FOUR))
    ty = int(min(n["center"][1] for n in detect_nails(bgr, gray)["nails"]))
    j = analyze(bgr[ty:], "four_fingers")
    assert j["quality"]["pass"] is False and set(codes(j)) & {"NAIL_CUT_OFF", "FOUR_FINGERS_INCOMPLETE", "NAILS_NOT_VISIBLE"}


@pytest.mark.needs_photos
def test_missing_nail_rejected_for_four_fingers():
    from src.nails import detect_nails
    from src.preprocessing import preprocess
    bgr, gray = preprocess(cv2.imread(GOOD_FOUR))
    x, y, w, h = detect_nails(bgr, gray)["nails"][0]["bbox"]
    m = np.zeros(bgr.shape[:2], np.uint8); cv2.rectangle(m, (x - 10, y - 10), (x + w + 10, y + h + 10), 255, -1)
    j = analyze(cv2.inpaint(bgr, m, 9, cv2.INPAINT_TELEA), "four_fingers")
    assert j["quality"]["pass"] is False and "FOUR_FINGERS_INCOMPLETE" in codes(j)


@pytest.mark.needs_photos
def test_latency_under_10s():
    import time
    for p in sorted(glob.glob("data/raw/*.jpg"))[:8]:
        t = time.time()
        post(open(p, "rb").read(), photo_type="four_fingers")
        assert time.time() - t < 10
