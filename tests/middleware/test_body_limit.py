import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.middleware.body_limit import MAX_BODY_SIZE, MAX_FORM_SIZE

FORM = {"content-type": "application/x-www-form-urlencoded"}


@pytest.fixture
def client():
    return TestClient(app, cookies={"csrf_token": "t"}, follow_redirects=False)


def test_large_form_is_rejected(client):
    response = client.post("/", content=b"a=" + b"A" * MAX_FORM_SIZE, headers=FORM)
    assert response.status_code == 413


def test_large_form_without_content_length_is_rejected(client):
    chunks = (b"A" * 1024 for _ in range(MAX_FORM_SIZE // 1024 + 1))
    response = client.post("/", content=chunks, headers=FORM)
    assert response.status_code == 413


def test_large_body_of_any_other_type_is_rejected(client):
    response = client.post("/logo/upload", content=b"A" * (MAX_BODY_SIZE + 1))
    assert response.status_code == 413


def test_small_form_reaches_the_csrf_check(client):
    response = client.post("/", content=b"_csrf_token=wrong", headers=FORM)
    assert response.status_code == 303


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_not_served(client, path):
    assert client.get(path).status_code == 404
