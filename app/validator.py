from datetime import date
import re
from typing import Any

from app import db

MX_RFC_REGEX = re.compile(r"^[A-Z&Ñ]{3,4}\d{6}[A-Z0-9]{3}$")


def validate_invoice_payload(
    extracted: dict[str, Any],
    check_duplicate: bool = True,
    db_path: str = db.DEFAULT_DB_PATH,
) -> tuple[str, list[str]]:
    """Run deterministic Mexican billing/document business rules over extracted JSON."""
    errors: list[str] = []

    folio = extracted.get("folio")
    if not folio:
        errors.append("missing_required_field: folio")
    elif check_duplicate and db.folio_exists(folio, db_path=db_path):
        errors.append(f"duplicate_folio: {folio}")

    rfc = extracted.get("rfc_emisor")
    if not rfc:
        errors.append("missing_required_field: rfc_emisor")
    elif not MX_RFC_REGEX.match(str(rfc)):
        errors.append(f"invalid_mexican_rfc_format: {rfc}")

    issue_date = extracted.get("issue_date")
    if not issue_date:
        errors.append("missing_required_field: issue_date")
    else:
        try:
            date.fromisoformat(str(issue_date))
        except ValueError:
            errors.append(f"invalid_iso_date: {issue_date}")

    subtotal = extracted.get("subtotal")
    iva = extracted.get("iva")
    total = extracted.get("total")
    if subtotal is None or iva is None or total is None:
        errors.append("missing_financial_amounts: subtotal, iva, and total are required")
    else:
        expected_total = round(float(subtotal) + float(iva), 2)
        if abs(expected_total - float(total)) > 0.05:
            errors.append(
                f"total_mismatch: subtotal ({subtotal}) + iva ({iva}) = {expected_total}, got {total}"
            )
        expected_iva = round(float(subtotal) * 0.16, 2)
        if float(iva) > 0 and abs(expected_iva - float(iva)) > max(1.0, float(subtotal) * 0.01):
            errors.append(f"iva_rate_warning: expected ~16% ({expected_iva}), got {iva}")

    status = "valid" if not errors else "needs_review"
    return status, errors
