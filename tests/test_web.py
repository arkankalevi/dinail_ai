from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    html = r.text
    assert 'id="form"' in html and 'type="file"' in html
    assert "/validate-photo" in html


def test_index_has_no_external_resources():
    html = client.get("/").text
    assert "http://" not in html and "https://" not in html


def test_no_photo_type_selector():
    html = client.get("/").text
    assert "photo_type" not in html and "Jenis foto" not in html
