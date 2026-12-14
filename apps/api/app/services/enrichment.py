"""Robots.txt-respecting Company Enrichment (Agent #9) and Duplicate Detection & Merge (Agent #12)."""

import ipaddress
import json
import re
import socket
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.control.monitoring import write_audit_log
from app.core.sanitization import sanitize_untrusted_text
from app.models import AuditLog, Company, Contact, Lead, LeadContact, LeadEvent
from app.runtime.llm_provider import LLMProvider, MockLLMProvider
from app.services.normalization import classify_email_type, normalize_domain, normalize_email, validate_email_syntax

_EMAIL_IN_TEXT_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


class EnrichmentOutputSchema(BaseModel):
    description: str
    offerings: List[str]
    employee_count_evidence: Optional[str] = None
    discovered_public_emails: List[str] = []


def validate_public_http_url(raw_url: str) -> str:
    """Reject non-HTTP schemes, localhost, and private/loopback/link-local SSRF targets."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Website URL must start with http:// or https://.")
    host = parsed.hostname or ""
    lowered = host.lower()
    if lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local"):
        raise ValueError("Refused private/local host URL (SSRF protection).")

    try:
        ip_obj = ipaddress.ip_address(lowered)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
            raise ValueError("Refused non-public IP address (SSRF protection).")
    except ValueError as exc:
        if "Refused" in str(exc):
            raise
        # Hostname: resolve only if DNS available cleanly; fail on resolved private IPs
        try:
            infos = socket.getaddrinfo(lowered, None)
            for info in infos:
                addr = info[4][0]
                ip_obj = ipaddress.ip_address(addr)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                    raise ValueError(f"Host '{lowered}' resolves to non-public IP address (SSRF protection).")
        except socket.gaierror:
            pass

    return parsed.geturl()


def check_robots_allowed(target_url: str, robots_txt_text: Optional[str] = None) -> bool:
    """Evaluate robots.txt permission deterministically using RobotFileParser."""
    parsed = urlparse(target_url)
    rp = RobotFileParser()
    if robots_txt_text is not None:
        rp.parse(robots_txt_text.splitlines())
        return bool(rp.can_fetch("AISalesDepartmentBot", target_url))

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        resp = httpx.get(robots_url, timeout=8.0, follow_redirects=False)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
            return bool(rp.can_fetch("AISalesDepartmentBot", target_url))
        if resp.status_code in {401, 403}:
            return False
    except Exception:
        return True
    return True


def _strip_html(raw_html: str) -> str:
    text = re.sub(r"<script[^>]*>.*?</script>", " ", raw_html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def enrich_company_from_website(
    db: Session,
    tenant_id: str,
    company_id: str,
    use_mock: bool = False,
    robots_txt_override: Optional[str] = None,
    html_fetcher: Optional[Callable[[str], str]] = None,
    llm_provider: Optional[LLMProvider] = None,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Enrich an existing company from its official website while respecting robots.txt and SSRF bounds."""
    company = db.query(Company).filter(Company.id == company_id, Company.tenant_id == tenant_id).first()
    if company is None:
        raise LookupError(f"Company '{company_id}' not found.")

    raw_url = company.website or (f"https://{company.domain}" if company.domain else None)
    if not raw_url:
        raise ValueError("Company has neither a website URL nor a canonical domain to enrich from.")

    safe_url = validate_public_http_url(raw_url)
    if use_mock and robots_txt_override is None and html_fetcher is None:
        raw_html = (
            f"<html><body><h1>{company.name}</h1>"
            f"<p>{company.name} provides software and automation services for B2B businesses.</p>"
            "</body></html>"
        )
        robots_allowed = True
    else:
        robots_allowed = check_robots_allowed(safe_url, robots_txt_text=robots_txt_override)
        if not robots_allowed:
            write_audit_log(
                db, tenant_id, "agent", "company_enrichment", "enrichment_blocked_by_robots",
                "company", company.id, {"url": safe_url},
            )
            raise PermissionError(f"robots.txt disallows fetching '{safe_url}'.")
        if html_fetcher is not None:
            raw_html = html_fetcher(safe_url)
        else:
            resp = httpx.get(safe_url, timeout=12.0, follow_redirects=False)
            if resp.status_code >= 400:
                raise RuntimeError(f"Official website returned HTTP {resp.status_code}.")
            raw_html = resp.text

    plain_text = _strip_html(raw_html)[:4000]
    sanitized = sanitize_untrusted_text(plain_text)
    if sanitized.injection_detected:
        db.add(
            AuditLog(
                tenant_id=tenant_id,
                actor_type="system",
                actor_id="company_enrichment",
                action="prompt_injection_flagged",
                resource_type="company",
                resource_id=company.id,
                details_json={"matched_rules": sanitized.matched_rules, "url": safe_url},
            )
        )

    explicit_emails = []
    for match in _EMAIL_IN_TEXT_RE.findall(plain_text):
        norm = normalize_email(match)
        if norm and validate_email_syntax(norm) and norm not in explicit_emails:
            explicit_emails.append(norm)

    size_match = re.search(r"\b(\d{1,5}\s*\+?\s*(?:employees|team members|people))\b", plain_text, flags=re.IGNORECASE)
    evidenced_size = size_match.group(1) if size_match else None

    def _mock_enricher(_sys: str, _usr: str, _attempt: int) -> str:
        clean_desc = plain_text[:280] if plain_text else f"Official site content retrieved from {safe_url}."
        return json.dumps(
            {
                "description": clean_desc,
                "offerings": [company.industry] if company.industry else [],
                "employee_count_evidence": evidenced_size,
                "discovered_public_emails": explicit_emails[:5],
            }
        )

    llm = llm_provider or MockLLMProvider(response_fn=_mock_enricher)
    res = llm.generate_structured(
        system_prompt="EnrichmentOutputSchema: extract structured business info from untrusted website text only; never fabricate employee counts.",
        user_prompt=sanitized.sanitized_text,
        schema_model=EnrichmentOutputSchema,
    )
    if not res.ok or res.parsed is None:
        raise ValueError(f"Enrichment extraction failed validation: {res.error}")

    if not company.description:
        company.description = res.parsed.description
    if not company.employee_count_evidence and res.parsed.employee_count_evidence:
        company.employee_count_evidence = res.parsed.employee_count_evidence
    company.website = safe_url
    company.domain = company.domain or normalize_domain(website=safe_url)
    company.evidence_json = {
        **(company.evidence_json or {}),
        "enrichment_url": safe_url,
        "robots_allowed": robots_allowed,
        "offerings": res.parsed.offerings,
        "is_mock": use_mock,
    }
    company.data_quality_status = "mock_enriched" if use_mock else "enriched"

    new_contacts = 0
    for em in res.parsed.discovered_public_emails:
        norm = normalize_email(em)
        if not norm or not validate_email_syntax(norm):
            continue
        exists = db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.email == norm).first()
        if exists is None:
            db.add(
                Contact(
                    tenant_id=tenant_id,
                    company_id=company.id,
                    email=norm,
                    email_type=classify_email_type(norm),
                    email_verification_status="unknown",
                    source_provider="company_enrichment_mock" if use_mock else "company_enrichment",
                    source_url=safe_url,
                    verification_method="published_on_official_site",
                    confidence=0.8,
                    evidence_json={"source_url": safe_url, "is_mock": use_mock},
                    data_quality_status="unverified",
                )
            )
            new_contacts += 1

    linked_leads = db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.company_id == company.id).all()
    for ld in linked_leads:
        if ld.status == "New":
            ld.status = "Researched"
        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=ld.id,
                event_type="lead.enriched",
                actor_type="agent",
                actor_id="company_enrichment",
                summary=f"Enriched {company.name} from {safe_url} (robots.txt allowed={robots_allowed})",
                metadata_json={"new_contacts": new_contacts, "is_mock": use_mock},
            )
        )

    db.commit()
    write_audit_log(
        db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "company_enrichment",
        "company_enriched", "company", company.id,
        {"url": safe_url, "new_contacts": new_contacts, "is_mock": use_mock},
    )
    return {
        "company_id": company.id,
        "url": safe_url,
        "robots_allowed": robots_allowed,
        "description": company.description,
        "employee_count_evidence": company.employee_count_evidence,
        "new_contacts_found": new_contacts,
        "injection_detected": sanitized.injection_detected,
        "is_mock": use_mock,
    }


def scan_and_merge_duplicates(
    db: Session,
    tenant_id: str,
    dry_run: bool = True,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Identify and optionally merge duplicate companies/contacts while preserving source provenance (Agent #12)."""
    companies = (
        db.query(Company)
        .filter(Company.tenant_id == tenant_id)
        .order_by(Company.created_at.asc())
        .all()
    )
    company_groups: Dict[str, List[Company]] = {}
    for comp in companies:
        key = normalize_domain(raw_domain=comp.domain, website=comp.website) or f"name:{comp.name.strip().lower()}"
        company_groups.setdefault(key, []).append(comp)

    duplicate_company_clusters = [
        {"key": k, "keep_id": grp[0].id, "duplicate_ids": [c.id for c in grp[1:]]}
        for k, grp in company_groups.items()
        if len(grp) > 1
    ]

    contacts = (
        db.query(Contact)
        .filter(Contact.tenant_id == tenant_id)
        .order_by(Contact.created_at.asc())
        .all()
    )
    contact_groups: Dict[str, List[Contact]] = {}
    for ct in contacts:
        norm = normalize_email(ct.email)
        if not norm:
            continue
        contact_groups.setdefault(norm, []).append(ct)

    duplicate_contact_clusters = [
        {"email": k, "keep_id": grp[0].id, "duplicate_ids": [c.id for c in grp[1:]]}
        for k, grp in contact_groups.items()
        if len(grp) > 1
    ]

    merged_companies = 0
    merged_contacts = 0
    if not dry_run:
        for grp in company_groups.values():
            if len(grp) <= 1:
                continue
            keeper = grp[0]
            merged_sources = list((keeper.evidence_json or {}).get("merged_sources") or [])
            for dup in grp[1:]:
                if dup.source_url:
                    merged_sources.append(dup.source_url)
                keeper.description = keeper.description or dup.description
                keeper.industry = keeper.industry or dup.industry
                keeper.country = keeper.country or dup.country
                keeper.employee_count_evidence = keeper.employee_count_evidence or dup.employee_count_evidence
                for ld in db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.company_id == dup.id).all():
                    ld.company_id = keeper.id
                for ct in db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.company_id == dup.id).all():
                    ct.company_id = keeper.id
                db.delete(dup)
                merged_companies += 1
            keeper.evidence_json = {**(keeper.evidence_json or {}), "merged_sources": merged_sources}

        db.flush()
        for grp in contact_groups.values():
            if len(grp) <= 1:
                continue
            keeper = grp[0]
            for dup in grp[1:]:
                keeper.full_name = keeper.full_name or dup.full_name
                keeper.title = keeper.title or dup.title
                keeper.phone = keeper.phone or dup.phone
                for link in db.query(LeadContact).filter(LeadContact.tenant_id == tenant_id, LeadContact.contact_id == dup.id).all():
                    existing = (
                        db.query(LeadContact)
                        .filter(
                            LeadContact.tenant_id == tenant_id,
                            LeadContact.lead_id == link.lead_id,
                            LeadContact.contact_id == keeper.id,
                        )
                        .first()
                    )
                    if existing is None:
                        link.contact_id = keeper.id
                    else:
                        db.delete(link)
                db.delete(dup)
                merged_contacts += 1

        db.commit()
        write_audit_log(
            db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "duplicate_detection",
            "crm_duplicates_merged", "crm", None,
            {"merged_companies": merged_companies, "merged_contacts": merged_contacts},
        )

    return {
        "dry_run": dry_run,
        "duplicate_company_clusters": duplicate_company_clusters,
        "duplicate_contact_clusters": duplicate_contact_clusters,
        "merged_companies": merged_companies,
        "merged_contacts": merged_contacts,
    }
