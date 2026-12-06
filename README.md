# OCR-to-JSON Document Validator Service

FastAPI microservice that transforms raw OCR output (e.g., Mistral OCR or Azure Content Understanding) into strict, schema-validated JSON and enforces deterministic business rules for Mexican billing/operational documents (RFC format, `subtotal + IVA == total`, ISO date, and duplicate folio detection in SQLite).

> **Portfolio note:** Inspired by document-processing pipelines I built in production (sanitized and rewritten from scratch with synthetic invoice examples—zero proprietary code or data).

---

## Pipeline

```text
Raw OCR Text ──► POST /extract-and-validate ──► Dynamic Extractor (LLM JSON mode or deterministic fallback)
                                                               │
                                                               ▼
                                          Business Validator (RFC, IVA 16%, Total, Duplicate Folio)
                                                               │
                                                               ▼
                                      SQLite Audit Log (valid vs. needs_review) ──► GET /validations/anomalies
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Health and DB check |
| `POST` | `/extract-and-validate` | Extract structured JSON and validate business rules (`201`) |
| `GET` | `/validations` | Recent validation log (all statuses) |
| `GET` | `/validations/anomalies` | Queue of documents flagged `needs_review` for human-in-the-loop |

## Quickstart

```bash
# Local
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8002

# Docker
docker compose up --build

# Tests
pytest -v
```
