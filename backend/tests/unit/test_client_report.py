import json
from http.client import HTTPResponse, HTTPSConnection
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.report import service
from app.config.base import Settings
from app.main import app


def _lead(
    name: str,
    phone: str,
    email: str,
    amount: int = 1,
    *,
    updated: str = "2026-01-01T08:00:00Z",
    status: str = "active",
) -> dict[str, object]:
    return dict(
        name=name, phone=phone, email=email, amount=amount, updated_at=updated, status=status
    )


def _client(name: str, phones: list[str], emails: list[str], balance: int) -> dict[str, object]:
    return dict(
        full_name=name,
        contacts={"phones": phones, "emails": emails},
        balance=balance,
        changed="2026-01-01T12:00:00+03:00",
    )


def _page(number: int, total_pages: int, *items: dict[str, object]) -> bytes:
    return json.dumps(dict(page=number, total_pages=total_pages, items=items)).encode()


@pytest.fixture
def configured_report(monkeypatch: pytest.MonkeyPatch, synthetic_settings: Settings) -> str:
    token = "synthetic-token"
    settings = synthetic_settings.model_copy(update={"ooobs_api_token": SecretStr(token)})
    monkeypatch.setattr("app.main.load_settings", lambda: settings)
    return token


def _upstream(
    monkeypatch: pytest.MonkeyPatch, token: str, pages: dict[str, bytes | int]
) -> list[str]:
    requests: list[str] = []

    def connect(host: str, *, timeout: int) -> HTTPSConnection:
        assert host == "test.ooobs.ru"
        assert timeout > 0
        connection = create_autospec(HTTPSConnection, instance=True, spec_set=True)

        def request(method: str, url: str, *, headers: dict[str, str]) -> None:
            assert method == "GET"
            assert headers == {"X-Auth-Token": token}
            requests.append(url)
            payload = pages[url]
            response = create_autospec(HTTPResponse, instance=True)
            response.status = payload if isinstance(payload, int) else 200
            response.read.return_value = b"" if isinstance(payload, int) else payload
            response.__enter__.return_value = response
            connection.getresponse.return_value = response

        connection.request.side_effect = request
        return connection

    monkeypatch.setattr(service, "HTTPSConnection", connect)
    return requests


def test_report_merges_pages_transitively_without_shared_contacts(
    monkeypatch: pytest.MonkeyPatch, configured_report: str
) -> None:
    requests = _upstream(
        monkeypatch,
        configured_report,
        {
            "/api/v3/crm?page=1": _page(
                1,
                2,
                _lead("Earlier", "8 (999) 000-00-01", " Alice@EXAMPLE.ORG ", 110),
                _lead("Alias", "9990000002", "alice@example.org", 20),
                _lead("U", "+74950000000", "u@example.org", 200),
                _lead("Invalid", "call 9990000001", "bad-address", 1000),
            ),
            "/api/v3/crm?page=2": _page(
                2,
                2,
                _lead("Newest", "+79990000003", "", 30, updated="2026-01-01T10:00:00Z"),
                _lead("V", "+74950000000", "v@example.org", 201),
                _lead("X", "+79990000004", "info@example.org", 200),
                _lead("Y", "+79990000005", " INFO@example.org ", 100),
                _lead("Y alias", "89990000005", "", 99),
                _lead("Spam", "+79990000001", "u@example.org", 1000, status="spam"),
            ),
            "/api/v3/erp?page=1": _page(
                1,
                2,
                _client("ERP alias", ["+79990000002", "+79990000003"], ["alice@example.org"], 40),
            ),
            "/api/v3/erp?page=2": _page(
                2,
                2,
                _client("W", ["+74950000000", "+74950000000"], ["info@example.org"], 200),
            ),
        },
    )

    with TestClient(app) as client:
        response = client.get("/")
        repeated = client.get("/")

    assert response.status_code == repeated.status_code == 200
    assert response.json() == repeated.json()
    assert (
        requests
        == ["/api/v3/crm?page=1", "/api/v3/crm?page=2", "/api/v3/erp?page=1", "/api/v3/erp?page=2"]
        * 2
    )
    report = response.json()
    assert report == {
        "clients": [
            {
                "name": "Newest",
                "phones": ["+79990000001", "+79990000002", "+79990000003"],
                "emails": ["alice@example.org"],
                "amount": 200,
                "sources": ["crm", "erp"],
            },
            {
                "name": "U",
                "phones": [],
                "emails": ["u@example.org"],
                "amount": 200,
                "sources": ["crm"],
            },
            {
                "name": "V",
                "phones": [],
                "emails": ["v@example.org"],
                "amount": 201,
                "sources": ["crm"],
            },
            {
                "name": "X",
                "phones": ["+79990000004"],
                "emails": [],
                "amount": 200,
                "sources": ["crm"],
            },
            {"name": "W", "phones": [], "emails": [], "amount": 200, "sources": ["erp"]},
        ],
        "stats": {
            "crm_fetched": 10,
            "erp_fetched": 2,
            "records_dropped": 2,
            "duplicates_merged": 4,
            "unique_clients": 5,
        },
    }


@pytest.mark.parametrize("second_page", [503, b"not JSON", _page(1, 2), _page(2, 3)])
def test_report_does_not_return_partial_results(
    monkeypatch: pytest.MonkeyPatch, configured_report: str, second_page: int | bytes
) -> None:
    requests = _upstream(
        monkeypatch,
        configured_report,
        {"/api/v3/crm?page=1": _page(1, 2), "/api/v3/crm?page=2": second_page},
    )

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 502
    assert response.json() == {"detail": "Could not fetch the client sources"}
    assert requests == ["/api/v3/crm?page=1", "/api/v3/crm?page=2"]


def test_report_requires_upstream_token(
    monkeypatch: pytest.MonkeyPatch, synthetic_settings: Settings
) -> None:
    settings = synthetic_settings.model_copy(update={"ooobs_api_token": None})
    monkeypatch.setattr("app.main.load_settings", lambda: settings)
    requests = _upstream(monkeypatch, "unused", {})

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 503
    assert response.json() == {"detail": "Client report is not configured"}
    assert requests == []
