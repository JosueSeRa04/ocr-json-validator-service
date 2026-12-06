import json
import os
import re
from typing import Any

import httpx

FIELD_PATTERNS: dict[str, re.Pattern[str]] = {
    "folio": re.compile(r"(?:folio|factura|invoice)\s*[:#]\s*([A-Z0-9\-]+)", re.IGNORECASE),
    "rfc_emisor": re.compile(r"(?:rfc(?:\s+emisor)?)\s*[:#]\s*([A-Z&Ñ]{3,4}\d{6}[A-Z0-9]{3})", re.IGNORECASE),
    "issue_date": re.compile(r"(?:fecha|date)\s*[:#]\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE),
    "subtotal": re.compile(r"subtotal\s*[:$]?\s*\$?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "iva": re.compile(r"(?:iva|tax)\s*(?:16%)?\s*[:$]?\s*\$?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "total": re.compile(r"(?<!sub)total\s*[:$]?\s*\$?\s*([\d,]+\.?\d*)", re.IGNORECASE),
    "currency": re.compile(r"(?:moneda|currency)\s*[:#]\s*(MXN|USD)", re.IGNORECASE),
}


def _parse_amount(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        return round(float(raw.replace(",", "")), 2)
    except ValueError:
        return None


def extract_deterministic(ocr_text: str) -> dict[str, Any]:
    """Dynamic parser over raw OCR text (no hardcoded document values)."""
    extracted: dict[str, Any] = {}
    for key, pattern in FIELD_PATTERNS.items():
        match = pattern.search(ocr_text)
        extracted[key] = match.group(1).strip() if match else None

    if extracted["rfc_emisor"]:
        extracted["rfc_emisor"] = extracted["rfc_emisor"].upper()
    if extracted["folio"]:
        extracted["folio"] = extracted["folio"].upper()
    extracted["currency"] = (extracted["currency"] or "MXN").upper()
    extracted["subtotal"] = _parse_amount(extracted["subtotal"])
    extracted["iva"] = _parse_amount(extracted["iva"])
    extracted["total"] = _parse_amount(extracted["total"])
    return extracted


async def extract_with_llm_or_fallback(ocr_text: str) -> tuple[dict[str, Any], str]:
    """Use OpenAI/Anthropic structured JSON extraction if configured; otherwise deterministic parser."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return extract_deterministic(ocr_text), "deterministic_parser"

    schema_prompt = (
        "Extract ONLY fields present in the OCR text into a strict JSON object with keys: "
        "folio, rfc_emisor, issue_date (YYYY-MM-DD), subtotal (number), iva (number), "
        "total (number), currency (MXN or USD). Use null for missing fields. Never invent values."
    )
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": schema_prompt},
                        {"role": "user", "content": ocr_text},
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content), "openai_json_extractor"
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError):
        return extract_deterministic(ocr_text), "fallback_after_llm_error"
