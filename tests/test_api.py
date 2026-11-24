import glob, io, time
import cv2, numpy as np
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
RAW = sorted(glob.glob("data/raw/*.jpg"))
KEYS = {"api_version", "status", "is_eligible", "rejection_reasons", "suggestions", "checks", "measurement", "processing_time_ms"}
GOOD = "data/raw/FOTO_012.jpg"      # foto empat jari yang lolos (4 kuku utuh)
GOOD_THUMB = "data/raw/FOTO_011.jpg"  # foto jempol yang lolos (1 kuku utuh)


def post(data, name="x.jpg", ctype="image/jpeg", **form):
    return client.post("/validate-photo", files={"file": (name, data, ctype)}, data=form)


def enc(img, ext=".jpg"):
    ok, buf = cv2.imencode(ext, img)
    return buf.tobytes()


def codes(j):
    return [x["code"] for x in j["rejection_reasons"]]


def _object_photo():
    """Foto benda (bukan tangan): latar kayu sintetis + benda netral (koin, kotak, kayu)."""
    rng = np.random.default_rng(7)
    img = np.full((900, 1200, 3), (70, 110, 150), np.uint8) + rng.integers(0, 25, (900, 1200, 3), dtype=np.uint8)
    cv2.rectangle(img, (200, 250), (700, 650), (90, 90, 95), -1)
    cv2.ellipse(img, (600, 700), (180, 60), 20, 0, 360, (45, 60, 85), -1)
    return enc(img)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


# ---------- tanpa foto: tidak butuh data/raw
def test_object_photo_rejected_not_a_hand():
    j = post(_object_photo()).json()
    assert j["is_eligible"] is False
    assert "NOT_A_HAND" in codes(j)
    assert j["checks"]["hand_detected"]["passed"] is False
    assert j["checks"]["nail_complete"] == {"passed": False, "detected": 0, "complete": 0}


def test_no_review_state_in_response():
    j = post(_object_photo()).json()
    assert "review_required" not in j and "NAILS_UNVERIFIED" not in codes(j)


def test_corrupt_file():
    r = post(b"ini bukan gambar", "rusak.jpg")
    assert r.status_code == 400 and r.json()["code"] == "INVALID_FILE"


def test_empty_file():
    assert post(b"", "kosong.jpg").status_code == 400


def test_wrong_type():
    r = post(b"%PDF-1.4", "a.pdf", "application/pdf")
    assert r.status_code == 415 and r.json()["code"] == "UNSUPPORTED_TYPE"


def test_too_large(monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "MAX_UPLOAD_BYTES", 1000)
    r = post(_object_photo())
    assert r.status_code == 413 and r.json()["code"] == "FILE_TOO_LARGE"


def test_photo_type_param_removed():
    props = client.get("/openapi.json").json()["components"]["schemas"]["Body_validate_photo_validate_photo_post"]["properties"]
    assert "photo_type" not in props


# ---------- butuh foto tim di data/raw
@pytest.mark.needs_photos
def test_good_photo_is_eligible_with_complete_nails():
    j = post(open(GOOD, "rb").read()).json()
    assert KEYS <= set(j)
    assert j["is_eligible"] is True and j["rejection_reasons"] == []
    assert j["checks"]["nail_complete"] == {"passed": True, "detected": 4, "complete": 4}
    assert j["measurement"] == {"nail_width_mm": None, "suggested_size": None, "needs_admin_check": True}


@pytest.mark.needs_photos
def test_thumb_photo_one_nail_is_eligible():
    j = post(open(GOOD_THUMB, "rb").read()).json()
    assert j["is_eligible"] is True and j["checks"]["nail_complete"]["detected"] == 1


@pytest.mark.needs_photos
def test_png_accepted():
    r = post(enc(cv2.imread(GOOD), ".png"), "a.png", "image/png")
    assert r.status_code == 200


@pytest.mark.needs_photos
@pytest.mark.parametrize("sigma", [1.5, 2.5])
def test_blurred_photo_rejected(sigma):
    j = post(enc(cv2.GaussianBlur(cv2.imread(GOOD), (0, 0), sigma))).json()
    assert j["is_eligible"] is False and "BLURRY" in codes(j)
    assert j["checks"]["blur"]["passed"] is False and j["suggestions"]


@pytest.mark.needs_photos
def test_motion_blur_rejected():
    k = np.zeros((15, 15), np.float32); k[7, :] = 1 / 15
    j = post(enc(cv2.filter2D(cv2.imread(GOOD), -1, k))).json()
    assert j["is_eligible"] is False and "BLURRY" in codes(j)


@pytest.mark.needs_photos
def test_cut_off_fingertips_rejected():
    from src.nails import detect_nails
    from src.preprocessing import preprocess
    bgr, _ = preprocess(cv2.imread(GOOD))
    r = detect_nails(bgr)
    ycut = int(min(n["center"][1] for n in r["nails"]))      # tepat di tengah kuku teratas
    j = post(enc(bgr[ycut:])).json()
    assert j["is_eligible"] is False
    assert set(codes(j)) & {"NAIL_CUT_OFF", "NAILS_INCOMPLETE", "NAILS_NOT_VISIBLE", "NOT_A_HAND"}


@pytest.mark.needs_photos
def test_missing_nail_rejected_as_incomplete():
    # empat jari, tetapi satu kuku disamarkan -> kuku kurang lengkap
    from src.nails import detect_nails
    from src.preprocessing import preprocess
    bgr, gray = preprocess(cv2.imread(GOOD))
    r = detect_nails(bgr, gray)
    x, y, w, h = r["nails"][0]["bbox"]
    m = np.zeros(bgr.shape[:2], np.uint8); cv2.rectangle(m, (x - 10, y - 10), (x + w + 10, y + h + 10), 255, -1)
    j = post(enc(cv2.inpaint(bgr, m, 9, cv2.INPAINT_TELEA))).json()
    assert j["is_eligible"] is False and "NAILS_INCOMPLETE" in codes(j)
    assert j["checks"]["nail_complete"]["detected"] == 3


@pytest.mark.needs_photos
def test_ten_sequential_requests_under_10s():
    times = []
    for p in RAW[:10]:
        t = time.time()
        r = post(open(p, "rb").read())
        times.append(time.time() - t)
        assert r.status_code == 200
    print("latensi (s):", [round(x, 2) for x in times])
    assert max(times) <= 10.0
