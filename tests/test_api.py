import glob, io, time
import cv2, numpy as np
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
RAW = sorted(glob.glob("data/raw/*.jpg"))
KEYS = {"status", "is_eligible", "rejection_reasons", "suggestions", "checks", "measurement", "processing_time_ms"}


def post(data, name="x.jpg", ctype="image/jpeg", **form):
    return client.post("/validate-photo", files={"file": (name, data, ctype)}, data=form)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


@pytest.mark.needs_photos
def test_valid_photo_schema():
    r = post(open("data/raw/FOTO_006.jpg", "rb").read())
    assert r.status_code == 200
    j = r.json()
    assert KEYS <= set(j)
    assert j["measurement"] == {"nail_width_mm": None, "suggested_size": None, "needs_admin_check": True}
    assert isinstance(j["is_eligible"], bool)


@pytest.mark.needs_photos
def test_png_accepted():
    img = cv2.imread("data/raw/FOTO_006.jpg")
    ok, buf = cv2.imencode(".png", img)
    r = post(buf.tobytes(), "a.png", "image/png")
    assert r.status_code == 200


@pytest.mark.needs_photos
def test_blurred_photo_rejected_with_reason():
    img = cv2.GaussianBlur(cv2.imread("data/raw/FOTO_006.jpg"), (0, 0), 8)
    ok, buf = cv2.imencode(".jpg", img)
    j = post(buf.tobytes()).json()
    assert j["is_eligible"] is False
    assert "BLURRY" in [x["code"] for x in j["rejection_reasons"]]
    assert j["suggestions"]


def test_corrupt_file():
    r = post(b"ini bukan gambar", "rusak.jpg")
    assert r.status_code == 400 and r.json()["code"] == "INVALID_FILE"


def test_empty_file():
    r = post(b"", "kosong.jpg")
    assert r.status_code == 400


def test_wrong_type():
    r = post(b"%PDF-1.4", "a.pdf", "application/pdf")
    assert r.status_code == 415 and r.json()["code"] == "UNSUPPORTED_TYPE"


@pytest.mark.needs_photos
def test_too_large(monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "MAX_UPLOAD_BYTES", 1000)
    r = post(open("data/raw/FOTO_006.jpg", "rb").read())
    assert r.status_code == 413 and r.json()["code"] == "FILE_TOO_LARGE"


def _object_photo():
    """Foto benda (bukan tangan): latar kayu sintetis + beberapa bentuk geometris."""
    rng = np.random.default_rng(7)
    img = np.full((900, 1200, 3), (60, 110, 160), np.uint8) + rng.integers(0, 25, (900, 1200, 3), dtype=np.uint8)
    cv2.rectangle(img, (200, 250), (700, 650), (30, 30, 200), -1)
    cv2.circle(img, (900, 400), 110, (210, 210, 210), -1)
    cv2.ellipse(img, (600, 700), (180, 60), 20, 0, 360, (20, 160, 20), -1)
    ok, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


def test_object_photo_not_accepted_as_hand():
    j = post(_object_photo()).json()
    assert j["is_eligible"] is False and j["review_required"] is False
    assert "NOT_A_HAND" in [x["code"] for x in j["rejection_reasons"]]
    assert j["checks"]["hand_detected"]["passed"] is False
    assert j["checks"]["nail_complete"] == {"passed": False, "verified": False}


@pytest.mark.needs_photos
def test_mild_blur_rejected():
    img = cv2.GaussianBlur(cv2.imread("data/raw/FOTO_006.jpg"), (0, 0), 2.5)
    ok, buf = cv2.imencode(".jpg", img)
    j = post(buf.tobytes()).json()
    assert j["is_eligible"] is False and "BLURRY" in [x["code"] for x in j["rejection_reasons"]]
    assert j["checks"]["blur"]["passed"] is False


@pytest.mark.needs_photos
def test_verified_hand_is_eligible():
    j = post(open("data/raw/FOTO_006.jpg", "rb").read()).json()
    assert j["is_eligible"] is True and j["review_required"] is False
    assert j["checks"]["nail_complete"] == {"passed": True, "verified": True}


@pytest.mark.needs_photos
def test_unverifiable_hand_goes_to_manual_review():
    # tangan terlihat, tetapi landmark MediaPipe tidak ditemukan -> tidak boleh lolos otomatis
    j = post(open("data/raw/FOTO_003.jpg", "rb").read()).json()
    assert j["is_eligible"] is False and j["review_required"] is True
    assert [x["code"] for x in j["rejection_reasons"]] == ["NAILS_UNVERIFIED"]
    assert j["checks"]["nail_complete"]["verified"] is False


def test_photo_type_param_removed():
    j = client.get("/openapi.json").json()
    props = j["components"]["schemas"]["Body_validate_photo_validate_photo_post"]["properties"]
    assert "photo_type" not in props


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
