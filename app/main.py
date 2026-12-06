from contextlib import asynccontextmanager
import os
from typing import Any

from fastapi import FastAPI, status
from pydantic import BaseModel, Field

from app import db, extractor, validator


def get_db_path() -> str:
    return os.getenv("VALIDATOR_DB_PATH", db.DEFAULT_DB_PATH)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db(get_db_path())
    yield


app = FastAPI(
    title="OCR-to-JSON Document Validator Service",
    version="1.0.0",
    description="Converts raw OCR text into strict JSON and validates Mexican invoice/document rules.",
    lifespan=lifespan,
)


class OCRDocumentRequest(BaseModel):
    ocr_text: str = Field(..., min_length=15, description="Raw text output from Mistral OCR, Azure CU, or similar.")
    check_duplicate_folio: bool = True


class ValidationResponse(BaseModel):
    validation_id: int
    status: str
    extraction_mode: str
    extracted: dict[str, Any]
    errors: list[str]


@app.get("/health")
def health() -> dict[str, str]:
    db.init_db(get_db_path())
    return {"status": "ok"}


@app.post("/extract-and-validate", response_model=ValidationResponse, status_code=status.HTTP_201_CREATED)
async def extract_and_validate(payload: OCRDocumentRequest) -> ValidationResponse:
    extracted, mode = await extractor.extract_with_llm_or_fallback(payload.ocr_text)
    val_status, errors = validator.validate_invoice_payload(
        extracted,
        check_duplicate=payload.check_duplicate_folio,
        db_path=get_db_path(),
    )
    val_id = db.save_validation(
        folio=extracted.get("folio"),
        rfc_emisor=extracted.get("rfc_emisor"),
        status=val_status,
        extraction_mode=mode,
        extracted=extracted,
        errors=errors,
        db_path=get_db_path(),
    )
    return ValidationResponse(
        validation_id=val_id,
        status=val_status,
        extraction_mode=mode,
        extracted=extracted,
        errors=errors,
    )


@app.get("/validations")
def get_validations() -> list[dict[str, Any]]:
    return db.list_validations(only_anomalies=False, db_path=get_db_path())


@app.get("/validations/anomalies")
def get_anomalies() -> list[dict[str, Any]]:
    return db.list_validations(only_anomalies=True, db_path=get_db_path())
