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


@pytest.mark.needs_photos
def test_bad_photo_type():
    r = post(open("data/raw/FOTO_006.jpg", "rb").read(), photo_type="kaki")
    assert r.status_code == 400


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
