"""Strict CSV lead importer with formula-injection protection, normalization, and idempotent dedup."""

import csv
from dataclasses import dataclass
import hashlib
import io
import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.control.monitoring import emit_outbox_event, write_audit_log
from app.models import Company, Contact, Lead, LeadContact, LeadEvent
from app.services.normalization import (
    classify_email_type,
    normalize_domain,
    normalize_email,
    normalize_phone,
    validate_email_syntax,
)

MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CSV_ROWS = 500
MAX_CELL_LENGTH = 2000

_FORMULA_PREFIXES = ("=", "@", "\t", "\r")
_SIGNED_PHONE_RE = re.compile(r"^\+[0-9\-\s()]{7,20}$")


class CSVValidationError(ValueError):
    """Raised when uploaded CSV violates size, encoding, structural, email, or formula safety checks."""


@dataclass(frozen=True)
class CSVImportSummary:
    file_name: str
    total_rows: int
    created_leads: int
    deduplicated_rows: int
    lead_ids: List[str]


def _check_cell_safety(column: str, value: str, row_num: int) -> str:
    if len(value) > MAX_CELL_LENGTH:
        raise CSVValidationError(f"Row {row_num}, column '{column}' exceeds max length ({MAX_CELL_LENGTH}).")
    if "\x00" in value:
        raise CSVValidationError(f"Row {row_num}, column '{column}' contains invalid NUL bytes.")
    stripped = value.lstrip()
    if not stripped:
        return ""
    first = stripped[0]
    if first in _FORMULA_PREFIXES:
        raise CSVValidationError(
            f"Row {row_num}, column '{column}' starts with dangerous spreadsheet formula prefix '{first}'."
        )
    if first == "-":
        raise CSVValidationError(
            f"Row {row_num}, column '{column}' starts with dangerous spreadsheet formula prefix '-'."
        )
    if first == "+":
        if column == "phone" and _SIGNED_PHONE_RE.match(stripped):
            return stripped
        raise CSVValidationError(
            f"Row {row_num}, column '{column}' starts with dangerous spreadsheet formula prefix '+'."
        )
    return value.strip()


def parse_and_validate_lead_csv(
    raw_bytes: bytes,
    max_bytes: int = MAX_CSV_BYTES,
    max_rows: int = MAX_CSV_ROWS,
) -> List[Dict[str, Optional[str]]]:
    """Validate CSV bytes strictly and return normalized rows without fabricating missing data."""
    if not raw_bytes:
        raise CSVValidationError("CSV upload is empty.")
    if len(raw_bytes) > max_bytes:
        raise CSVValidationError(f"CSV file exceeds maximum allowed size ({max_bytes} bytes).")
    if b"\x00" in raw_bytes:
        raise CSVValidationError("CSV file contains binary NUL bytes.")

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVValidationError("CSV file must be valid UTF-8 text.") from exc

    stream = io.StringIO(decoded)
    try:
        reader = csv.reader(stream)
        header_raw = next(reader, None)
    except csv.Error as exc:
        raise CSVValidationError(f"Malformed CSV header: {exc}") from exc

    if not header_raw:
        raise CSVValidationError("CSV header row is missing.")

    headers = [h.strip().lower() for h in header_raw]
    if any(not h for h in headers) or len(set(headers)) != len(headers):
        raise CSVValidationError("CSV headers must be non-empty and unique.")
    if "company_name" not in headers:
        raise CSVValidationError("CSV must contain required 'company_name' column.")

    parsed_rows: List[Dict[str, Optional[str]]] = []
    try:
        for row_idx, raw_row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in raw_row):
                continue
            if len(parsed_rows) >= max_rows:
                raise CSVValidationError(f"CSV exceeds maximum allowed row count ({max_rows}).")
            if len(raw_row) != len(headers):
                raise CSVValidationError(
                    f"Malformed CSV at row {row_idx}: expected {len(headers)} columns, found {len(raw_row)}."
                )

            row_map: Dict[str, Optional[str]] = {}
            for col_name, cell_val in zip(headers, raw_row):
                cleaned = _check_cell_safety(col_name, cell_val, row_idx)
                row_map[col_name] = cleaned if cleaned else None

            if not row_map.get("company_name"):
                raise CSVValidationError(f"Row {row_idx} is missing required 'company_name' value.")

            norm_email = normalize_email(row_map.get("email"))
            if norm_email is not None and not validate_email_syntax(norm_email):
                raise CSVValidationError(f"Row {row_idx} contains invalid email address.")

            raw_website = row_map.get("website")
            raw_domain = row_map.get("domain")
            norm_domain = normalize_domain(raw_domain=raw_domain, website=raw_website)
            if (raw_domain or raw_website) and norm_domain is None:
                raise CSVValidationError(f"Row {row_idx} contains invalid domain or website URL.")

            parsed_rows.append(
                {
                    "row_number": str(row_idx),
                    "company_name": row_map["company_name"],
                    "domain": norm_domain,
                    "website": raw_website,
                    "industry": row_map.get("industry"),
                    "country": row_map.get("country").upper() if row_map.get("country") else None,
                    "city": row_map.get("city"),
                    "employee_count_evidence": row_map.get("employee_count_evidence"),
                    "description": row_map.get("description"),
                    "full_name": row_map.get("full_name") or row_map.get("contact_name"),
                    "title": row_map.get("title"),
                    "email": norm_email,
                    "phone": normalize_phone(row_map.get("phone")),
                }
            )
    except csv.Error as exc:
        raise CSVValidationError(f"Malformed CSV row: {exc}") from exc

    if not parsed_rows:
        raise CSVValidationError("CSV contains no lead rows.")
    return parsed_rows


def mock_verify_email_status(email: Optional[str]) -> tuple[str, Optional[str]]:
    """Honest mock email verification (syntax alone never claims live mailbox confirmation)."""
    if not email:
        return "unknown", None
    norm = normalize_email(email)
    if not norm or not validate_email_syntax(norm):
        return "invalid", "syntax_check"
    local_part = norm.split("@", 1)[0]
    if "bounce" in local_part or "invalid" in local_part:
        return "invalid", "mock_email_verifier"
    if local_part.startswith(("info", "sales", "support", "contact")):
        return "risky", "mock_email_verifier"
    return "mock_valid", "mock_email_verifier"


def import_leads_from_csv(
    db: Session,
    tenant_id: str,
    file_name: str,
    raw_bytes: bytes,
    campaign_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    max_bytes: int = MAX_CSV_BYTES,
    max_rows: int = MAX_CSV_ROWS,
) -> CSVImportSummary:
    """Validate, normalize, deduplicate, and idempotently import real/synthetic CSV leads."""
    rows = parse_and_validate_lead_csv(raw_bytes, max_bytes=max_bytes, max_rows=max_rows)
    created_count = 0
    dedup_count = 0
    lead_ids: List[str] = []

    for row in rows:
        row_num = row["row_number"]
        norm_domain = row["domain"]
        norm_email = row["email"]
        comp_name_lower = str(row["company_name"]).strip().lower()

        # Find or create company using normalized domain first, then case-insensitive name match
        company = None
        if norm_domain:
            company = (
                db.query(Company)
                .filter(Company.tenant_id == tenant_id, Company.domain == norm_domain)
                .first()
            )
        if company is None:
            for candidate in db.query(Company).filter(Company.tenant_id == tenant_id).all():
                if candidate.name.strip().lower() == comp_name_lower:
                    company = candidate
                    break

        if company is None:
            company = Company(
                tenant_id=tenant_id,
                name=str(row["company_name"]),
                domain=norm_domain,
                website=row["website"],
                industry=row["industry"],
                country=row["country"],
                city=row["city"],
                employee_count_evidence=row["employee_count_evidence"],
                description=row["description"],
                source_provider="csv_import",
                source_url=f"csv://{file_name}#row-{row_num}",
                verification_method="csv_upload",
                confidence=0.8 if norm_domain else 0.5,
                evidence_json={"file_name": file_name, "row_number": row_num},
                data_quality_status="verified" if norm_domain else "partial",
            )
            db.add(company)
            db.flush()

        contact = None
        if norm_email:
            contact = (
                db.query(Contact)
                .filter(Contact.tenant_id == tenant_id, Contact.email == norm_email)
                .first()
            )
        elif row["full_name"] or row["phone"]:
            target_name = (str(row["full_name"]).strip().lower()) if row["full_name"] else None
            for cand in db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.company_id == company.id).all():
                if target_name and (cand.full_name or "").strip().lower() == target_name and cand.email is None:
                    contact = cand
                    break
                if row["phone"] and cand.phone == row["phone"]:
                    contact = cand
                    break
        if contact is None and (row["full_name"] or norm_email or row["phone"]):
            ver_status, ver_method = mock_verify_email_status(norm_email)
            contact = Contact(
                tenant_id=tenant_id,
                company_id=company.id,
                full_name=row["full_name"],
                title=row["title"],
                email=norm_email,
                email_type=classify_email_type(norm_email),
                email_verification_status=ver_status,
                phone=row["phone"],
                source_provider="csv_import",
                source_url=f"csv://{file_name}#row-{row_num}",
                verification_method=ver_method,
                confidence=0.85 if norm_email else 0.4,
                evidence_json={"file_name": file_name, "row_number": row_num},
                data_quality_status="mock_verified" if ver_status == "mock_valid" else "unverified",
            )
            db.add(contact)
            db.flush()

        canonical_key_src = f"{campaign_id or 'global'}|{norm_domain or comp_name_lower}|{norm_email or 'no_email'}"
        import_key = f"csv:{hashlib.sha256(canonical_key_src.encode('utf-8')).hexdigest()[:40]}"

        lead = (
            db.query(Lead)
            .filter(Lead.tenant_id == tenant_id, Lead.import_idempotency_key == import_key)
            .first()
        )
        if lead is not None:
            dedup_count += 1
            if lead.id not in lead_ids:
                lead_ids.append(lead.id)
            continue

        lead = Lead(
            tenant_id=tenant_id,
            campaign_id=campaign_id,
            company_id=company.id,
            status="New",
            source_provider="csv_import",
            source_url=f"csv://{file_name}#row-{row_num}",
            verification_method="csv_upload",
            confidence=0.8 if norm_email and norm_domain else 0.5,
            evidence_json={"file_name": file_name, "row_number": row_num},
            data_quality_status="complete" if (norm_domain and norm_email) else "partial",
            import_idempotency_key=import_key,
        )
        db.add(lead)
        db.flush()

        if contact is not None:
            existing_link = (
                db.query(LeadContact)
                .filter(
                    LeadContact.tenant_id == tenant_id,
                    LeadContact.lead_id == lead.id,
                    LeadContact.contact_id == contact.id,
                )
                .first()
            )
            if existing_link is None:
                db.add(
                    LeadContact(
                        tenant_id=tenant_id,
                        lead_id=lead.id,
                        contact_id=contact.id,
                        is_primary=True,
                    )
                )

        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=lead.id,
                event_type="lead.imported",
                actor_type="user" if actor_user_id else "agent",
                actor_id=actor_user_id or "lead_discovery",
                summary=f"Imported lead for '{company.name}' from {file_name} row {row_num}",
                metadata_json={"source_url": lead.source_url, "import_idempotency_key": import_key},
            )
        )
        created_count += 1
        if lead.id not in lead_ids:
            lead_ids.append(lead.id)

    db.commit()
    if created_count:
        emit_outbox_event(
            db,
            tenant_id,
            "company.discovered",
            "campaign",
            campaign_id or "csv_batch",
            {"created_leads": created_count, "deduplicated": dedup_count, "file_name": file_name},
        )
        write_audit_log(
            db,
            tenant_id,
            "user" if actor_user_id else "agent",
            actor_user_id or "lead_discovery",
            "csv_leads_imported",
            "lead_batch",
            campaign_id,
            {"created_leads": created_count, "deduplicated": dedup_count, "file_name": file_name},
        )

    return CSVImportSummary(
        file_name=file_name,
        total_rows=len(rows),
        created_leads=created_count,
        deduplicated_rows=dedup_count,
        lead_ids=lead_ids,
    )
