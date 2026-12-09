from __future__ import annotations

import pytest

from app import create_app, parse_debug_flag, parse_port


@pytest.fixture()
def client():
    app = create_app({"TESTING": True})
    with app.test_client() as test_client:
        yield test_client


def test_home_route_renders_welcome_page(client):
    response = client.get("/")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Welcome to the Library Management System" in html
    assert "Check System Health" in html


def test_health_route_returns_ok_json(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.is_json
    payload = response.get_json()
    assert payload["status"] == "ok"
    assert payload["service"] == "library-management-system"
    assert "timestamp" in payload


def test_not_found_returns_html_for_browser_clients(client):
    response = client.get(
        "/missing-page",
        headers={"Accept": "text/html"},
    )

    assert response.status_code == 404
    html = response.get_data(as_text=True)
    assert "Page Not Found" in html


def test_not_found_returns_json_when_requested(client):
    response = client.get(
        "/missing-page",
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 404
    assert response.is_json
    payload = response.get_json()
    assert payload["status_code"] == 404
    assert payload["error"] == "Page Not Found"


def test_method_not_allowed_returns_405(client):
    response = client.post("/health")

    assert response.status_code == 405
    assert response.is_json
    payload = response.get_json()
    assert payload["status_code"] == 405
    assert payload["error"] == "Method Not Allowed"


def test_unexpected_error_returns_safe_500_response():
    app = create_app({"TESTING": False, "PROPAGATE_EXCEPTIONS": False})

    @app.get("/boom")
    def trigger_boom():
        raise RuntimeError("sensitive internal detail")

    with app.test_client() as test_client:
        html_response = test_client.get("/boom", headers={"Accept": "text/html"})
        assert html_response.status_code == 500
        html = html_response.get_data(as_text=True)
        assert "Internal Server Error" in html
        assert "sensitive internal detail" not in html

        json_response = test_client.get("/boom", headers={"Accept": "application/json"})
        assert json_response.status_code == 500
        payload = json_response.get_json()
        assert payload["status_code"] == 500
        assert "sensitive internal detail" not in payload["message"]


def test_parse_port_validation():
    assert parse_port(None) == 5000
    assert parse_port("") == 5000
    assert parse_port("8080") == 8080

    with pytest.raises(ValueError):
        parse_port("abc")
    with pytest.raises(ValueError):
        parse_port("0")
    with pytest.raises(ValueError):
        parse_port("70000")


def test_parse_debug_flag():
    assert parse_debug_flag(None) is False
    assert parse_debug_flag("0") is False
    assert parse_debug_flag("false") is False
    assert parse_debug_flag("1") is True
    assert parse_debug_flag("true") is True


def test_health_route_returns_service_unavailable_when_database_fails(monkeypatch, tmp_path):
    from database.db import DatabaseError

    db_file = tmp_path / "health_failure.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    def unavailable_database():
        raise DatabaseError("private database connection detail")

    monkeypatch.setattr("app.check_db_connection", unavailable_database)

    with app.test_client() as test_client:
        response = test_client.get("/health")

    assert response.status_code == 503
    assert response.is_json
    payload = response.get_json()
    assert payload["status"] == "error"
    assert payload["database"] == "unavailable"
    assert payload["service"] == "library-management-system"
    assert "private database connection detail" not in response.get_data(as_text=True)
