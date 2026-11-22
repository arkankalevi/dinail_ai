import glob, json
import pytest
from jsonschema import validate
from fastapi.testclient import TestClient
import app.main as m

client = TestClient(m.app)
RESP = json.load(open("docs/response.schema.json"))
ERR = json.load(open("docs/error.schema.json"))


def post(path, **kw):
    return client.post("/validate-photo", files={"file": ("x.jpg", open(path, "rb").read(), "image/jpeg")}, **kw)


@pytest.mark.needs_photos
def test_success_matches_schema():
    for p in sorted(glob.glob("data/raw/*.jpg"))[:4]:
        r = post(p)
        assert r.status_code == 200
        validate(r.json(), RESP)
        assert r.json()["api_version"] == "1.0"


def test_error_matches_schema():
    r = client.post("/validate-photo", files={"file": ("x.jpg", b"bukan gambar", "image/jpeg")})
    assert r.status_code == 400
    validate(r.json(), ERR)
    r = client.post("/validate-photo", files={"file": ("x.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 415
    validate(r.json(), ERR)


@pytest.mark.needs_photos
def test_api_key_enforced(monkeypatch):
    monkeypatch.setattr(m, "API_KEY", "rahasia")
    assert client.get("/health").json()["auth_required"] is True
    p = sorted(glob.glob("data/raw/*.jpg"))[0]
    r = post(p)
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"
    validate(r.json(), ERR)
    r = post(p, headers={"X-API-Key": "salah"})
    assert r.status_code == 401
    r = post(p, headers={"X-API-Key": "rahasia"})
    assert r.status_code == 200


def test_openapi_lists_endpoint():
    j = client.get("/openapi.json").json()
    assert "/validate-photo" in j["paths"] and "/health" in j["paths"]
