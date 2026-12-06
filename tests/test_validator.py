from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "val_test.db"
    monkeypatch.setenv("VALIDATOR_DB_PATH", str(db_file))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    db.init_db(str(db_file))
    with TestClient(app) as c:
        yield c


VALID_OCR_SAMPLE = """
FACTURA ELECTRONICA
Folio: FAC-2026-0041
RFC Emisor: TEC190512AB3
Fecha: 2026-12-04
Moneda: MXN
Subtotal: $1,000.00
IVA 16%: $160.00
Total: $1,160.00
"""


def test_health(client: TestClient) -> None:
    assert client.get("/health").status_code == 200


def test_valid_invoice_passes_all_rules(client: TestClient) -> None:
    res = client.post("/extract-and-validate", json={"ocr_text": VALID_OCR_SAMPLE})
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "valid"
    assert body["errors"] == []
    assert body["extracted"]["folio"] == "FAC-2026-0041"
    assert body["extracted"]["rfc_emisor"] == "TEC190512AB3"
    assert body["extracted"]["total"] == 1160.0


def test_duplicate_folio_is_flagged(client: TestClient) -> None:
    r1 = client.post("/extract-and-validate", json={"ocr_text": VALID_OCR_SAMPLE})
    assert r1.json()["status"] == "valid"

    r2 = client.post("/extract-and-validate", json={"ocr_text": VALID_OCR_SAMPLE})
    assert r2.json()["status"] == "needs_review"
    assert any("duplicate_folio" in e for e in r2.json()["errors"])


def test_math_mismatch_and_bad_rfc_flagged_as_anomaly(client: TestClient) -> None:
    bad_ocr = """
    Folio: FAC-2026-0099
    RFC Emisor: INVALID123
    Fecha: 2026-12-04
    Subtotal: $500.00
    IVA: $80.00
    Total: $650.00
    """
    res = client.post("/extract-and-validate", json={"ocr_text": bad_ocr})
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "needs_review"
    assert any("total_mismatch" in e for e in body["errors"])
    assert any("rfc_emisor" in e or "invalid_mexican_rfc" in e for e in body["errors"])

    anomalies = client.get("/validations/anomalies").json()
    assert len(anomalies) == 1
    assert anomalies[0]["folio"] == "FAC-2026-0099"


def test_short_text_rejected_422(client: TestClient) -> None:
    res = client.post("/extract-and-validate", json={"ocr_text": "too short"})
    assert res.status_code == 422
