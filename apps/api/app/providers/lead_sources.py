"""Apollo, Google Places, and Email Verification provider adapters with credit caps and mock modes."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Callable, Dict, List, Optional
import uuid

import httpx
from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance, record_usage
from app.control.monitoring import emit_outbox_event, write_audit_log
from app.core.security import decrypt_secret
from app.models import Company, Contact, Lead, LeadContact, LeadEvent, ProviderCredential, ProviderHealth
from app.services.normalization import classify_email_type, normalize_domain, normalize_email, normalize_phone, validate_email_syntax


@dataclass(frozen=True)
class DiscoveredCompanyRecord:
    company_name: str
    domain: Optional[str]
    website: Optional[str]
    industry: Optional[str]
    country: Optional[str]
    city: Optional[str]
    employee_count_evidence: Optional[str]
    description: Optional[str]
    contact_name: Optional[str]
    contact_title: Optional[str]
    contact_email: Optional[str]
    contact_phone: Optional[str]
    source_provider: str
    source_url: str
    is_mock: bool


def load_tenant_provider_config(
    db: Session,
    tenant_id: str,
    provider_key: str,
) -> tuple[bool, bool, Dict[str, Any]]:
    """Decrypt tenant-owned provider credential safely (never falls back to unpermitted keys)."""
    cred = (
        db.query(ProviderCredential)
        .filter(ProviderCredential.tenant_id == tenant_id, ProviderCredential.provider_key == provider_key)
        .first()
    )
    if cred is None or not cred.is_enabled:
        return False, False, {}
    raw_json = decrypt_secret(cred.encrypted_config) if cred.encrypted_config else "{}"
    try:
        cfg = json.loads(raw_json) if raw_json else {}
    except json.JSONDecodeError:
        cfg = {}
    return True, bool(cred.is_paid_tier), cfg if isinstance(cfg, dict) else {}


def _check_provider_credit_cap(
    db: Session,
    tenant_id: str,
    provider_key: str,
    requested_units: int,
    default_daily_cap: int = 50,
) -> tuple[bool, int, int]:
    from app.models import UsageMetering

    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = (
        db.query(UsageMetering)
        .filter(
            UsageMetering.tenant_id == tenant_id,
            UsageMetering.provider_key == provider_key,
            UsageMetering.created_at >= day_start,
        )
        .all()
    )
    used_today = sum(int(r.units) for r in rows)
    allowed = (used_today + requested_units) <= default_daily_cap
    return allowed, used_today, default_daily_cap


def _upsert_provider_health(db: Session, tenant_id: str, provider_key: str, status: str, detail: str) -> None:
    row = (
        db.query(ProviderHealth)
        .filter(ProviderHealth.tenant_id == tenant_id, ProviderHealth.provider_key == provider_key)
        .first()
    )
    now = datetime.now(timezone.utc)
    if row is None:
        db.add(
            ProviderHealth(
                tenant_id=tenant_id,
                provider_key=provider_key,
                status=status,
                last_checked_at=now,
                detail=detail,
            )
        )
    else:
        row.status = status
        row.last_checked_at = now
        row.detail = detail
    db.flush()


class ApolloLeadSourceAdapter:
    """Adapter for Apollo Research (Agent #8) supporting live HTTP (when configured) and honest mock mode."""

    provider_key = "apollo"

    def search(
        self,
        db: Session,
        tenant_id: str,
        query: str,
        country: Optional[str] = None,
        limit: int = 5,
        use_mock: bool = False,
        daily_credit_cap: int = 50,
        http_post_fn: Optional[Callable[..., Any]] = None,
    ) -> Dict[str, Any]:
        capped_limit = max(1, min(limit, 25))
        allowed, used, cap = _check_provider_credit_cap(db, tenant_id, self.provider_key, capped_limit, daily_credit_cap)
        if not allowed:
            _upsert_provider_health(db, tenant_id, self.provider_key, "rate-limited", f"Daily credit cap reached ({used}/{cap}).")
            raise PermissionError(f"Apollo daily credit cap reached ({used}/{cap}). Request denied.")

        if use_mock:
            records = [
                DiscoveredCompanyRecord(
                    company_name=f"[MOCK Apollo] {query.title()} Labs {idx}",
                    domain=f"mock-apollo-{idx}.example.com",
                    website=f"https://mock-apollo-{idx}.example.com",
                    industry=query.title(),
                    country=(country or "IN").upper(),
                    city="Bengaluru" if (country or "IN").upper() == "IN" else "Austin",
                    employee_count_evidence="25-50 employees (MOCK Apollo)",
                    description=f"[MOCK] Synthetic company matching '{query}' for Phase 3 testing.",
                    contact_name=f"Decision Maker {idx}",
                    contact_title="Founder",
                    contact_email=f"founder{idx}@mock-apollo-{idx}.example.com",
                    contact_phone=None,
                    source_provider="apollo_mock",
                    source_url=f"mock://apollo/search?q={query}#org-{idx}",
                    is_mock=True,
                )
                for idx in range(1, capped_limit + 1)
            ]
            _upsert_provider_health(db, tenant_id, self.provider_key, "mocked", "Running in explicit MOCK mode.")
            record_usage(db, tenant_id, self.provider_key, "mock_company_search", capped_limit, 0.0, agent_id="apollo_research", is_mock=True)
            return {"status": "mocked", "is_mock": True, "records": records, "credits_used": capped_limit}

        enabled, is_paid, cfg = load_tenant_provider_config(db, tenant_id, self.provider_key)
        api_key = str(cfg.get("api_key") or "").strip()
        if not enabled or not api_key:
            _upsert_provider_health(db, tenant_id, self.provider_key, "disconnected", "NEEDS-PROVIDER: Apollo API key missing.")
            raise PermissionError("NEEDS-PROVIDER: Apollo API key is not configured or enabled for this tenant.")

        est_cost = float(cfg.get("cost_per_credit_usd", 0.02)) * capped_limit if is_paid else 0.0
        budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=est_cost)
        if not budget.allowed:
            raise PermissionError(budget.reason)

        poster = http_post_fn or (
            lambda url, headers, payload: httpx.post(url, headers=headers, json=payload, timeout=15.0)
        )
        resp = poster(
            "https://api.apollo.io/api/v1/mixed_companies/search",
            {"X-Api-Key": api_key, "Content-Type": "application/json"},
            {
                "q_organization_keyword_tags": [query],
                "organization_locations": [country] if country else [],
                "page": 1,
                "per_page": capped_limit,
            },
        )
        if getattr(resp, "status_code", 500) == 429:
            _upsert_provider_health(db, tenant_id, self.provider_key, "rate-limited", "Apollo HTTP 429 rate limit.")
            raise RuntimeError("Apollo API returned 429 rate-limited.")
        if getattr(resp, "status_code", 500) >= 400:
            _upsert_provider_health(db, tenant_id, self.provider_key, "disconnected", f"Apollo HTTP {resp.status_code}")
            raise RuntimeError(f"Apollo API error ({resp.status_code}).")

        data = resp.json()
        orgs = data.get("organizations") or data.get("accounts") or []
        records: List[DiscoveredCompanyRecord] = []
        for org in orgs[:capped_limit]:
            dom = normalize_domain(raw_domain=org.get("primary_domain"), website=org.get("website_url"))
            records.append(
                DiscoveredCompanyRecord(
                    company_name=str(org.get("name") or dom or "Unknown Company").strip(),
                    domain=dom,
                    website=org.get("website_url"),
                    industry=org.get("industry"),
                    country=str(org.get("country") or country or "").upper()[:10] or None,
                    city=org.get("city"),
                    employee_count_evidence=(
                        f"{org.get('estimated_num_employees')} employees (Apollo)"
                        if org.get("estimated_num_employees")
                        else None
                    ),
                    description=org.get("short_description"),
                    contact_name=None,
                    contact_title=None,
                    contact_email=None,
                    contact_phone=normalize_phone(org.get("phone")),
                    source_provider="apollo",
                    source_url=str(org.get("linkedin_url") or org.get("website_url") or f"https://app.apollo.io/#/organizations/{org.get('id', '')}"),
                    is_mock=False,
                )
            )
        _upsert_provider_health(db, tenant_id, self.provider_key, "connected", f"Fetched {len(records)} real Apollo orgs.")
        record_usage(db, tenant_id, self.provider_key, "company_search", max(1, len(records)), est_cost, agent_id="apollo_research", is_mock=False)
        return {"status": "connected", "is_mock": False, "records": records, "credits_used": len(records)}


class GooglePlacesLeadSourceAdapter:
    """Adapter for Google Maps / Places Research (Agent #7) with quota tracking and mock mode."""

    provider_key = "google_places"

    def search(
        self,
        db: Session,
        tenant_id: str,
        query: str,
        location: Optional[str] = None,
        limit: int = 5,
        use_mock: bool = False,
        daily_credit_cap: int = 50,
        http_post_fn: Optional[Callable[..., Any]] = None,
    ) -> Dict[str, Any]:
        capped_limit = max(1, min(limit, 20))
        allowed, used, cap = _check_provider_credit_cap(db, tenant_id, self.provider_key, capped_limit, daily_credit_cap)
        if not allowed:
            _upsert_provider_health(db, tenant_id, self.provider_key, "rate-limited", f"Daily quota cap reached ({used}/{cap}).")
            raise PermissionError(f"Google Places daily quota reached ({used}/{cap}). Request denied.")

        if use_mock:
            loc_label = location or "Bengaluru"
            records = [
                DiscoveredCompanyRecord(
                    company_name=f"[MOCK Places] {query.title()} Studio {idx}",
                    domain=f"mock-places-{idx}.example.com",
                    website=f"https://mock-places-{idx}.example.com",
                    industry=query.title(),
                    country="IN",
                    city=loc_label,
                    employee_count_evidence=None,
                    description=f"[MOCK] Local business in {loc_label} matching '{query}'.",
                    contact_name=None,
                    contact_title=None,
                    contact_email=f"hello@mock-places-{idx}.example.com",
                    contact_phone=f"+9198000000{idx:02d}",
                    source_provider="google_places_mock",
                    source_url=f"mock://google-places/search?q={query}&loc={loc_label}#place-{idx}",
                    is_mock=True,
                )
                for idx in range(1, capped_limit + 1)
            ]
            _upsert_provider_health(db, tenant_id, self.provider_key, "mocked", "Running in explicit MOCK mode.")
            record_usage(db, tenant_id, self.provider_key, "mock_places_search", capped_limit, 0.0, agent_id="google_maps_research", is_mock=True)
            return {"status": "mocked", "is_mock": True, "records": records, "credits_used": capped_limit}

        enabled, is_paid, cfg = load_tenant_provider_config(db, tenant_id, self.provider_key)
        api_key = str(cfg.get("api_key") or "").strip()
        if not enabled or not api_key:
            _upsert_provider_health(db, tenant_id, self.provider_key, "disconnected", "NEEDS-PROVIDER: Google Places API key missing.")
            raise PermissionError("NEEDS-PROVIDER: Google Places API key is not configured or enabled for this tenant.")

        est_cost = float(cfg.get("cost_per_call_usd", 0.032)) if is_paid else 0.0
        budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=est_cost)
        if not budget.allowed:
            raise PermissionError(budget.reason)

        poster = http_post_fn or (
            lambda url, headers, payload: httpx.post(url, headers=headers, json=payload, timeout=15.0)
        )
        text_query = f"{query} in {location}" if location else query
        resp = poster(
            "https://places.googleapis.com/v1/places:searchText",
            {
                "X-Goog-Api-Key": api_key,
                "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.websiteUri,places.nationalPhoneNumber,places.primaryTypeDisplayName",
                "Content-Type": "application/json",
            },
            {"textQuery": text_query, "maxResultCount": capped_limit},
        )
        if getattr(resp, "status_code", 500) == 429:
            _upsert_provider_health(db, tenant_id, self.provider_key, "rate-limited", "Google Places HTTP 429.")
            raise RuntimeError("Google Places API returned 429 rate-limited.")
        if getattr(resp, "status_code", 500) >= 400:
            _upsert_provider_health(db, tenant_id, self.provider_key, "disconnected", f"Places HTTP {resp.status_code}")
            raise RuntimeError(f"Google Places API error ({resp.status_code}).")

        places = resp.json().get("places") or []
        records: List[DiscoveredCompanyRecord] = []
        for pl in places[:capped_limit]:
            website = pl.get("websiteUri")
            dom = normalize_domain(website=website)
            disp = (pl.get("displayName") or {}).get("text") or dom or "Unknown Business"
            ptype = (pl.get("primaryTypeDisplayName") or {}).get("text")
            records.append(
                DiscoveredCompanyRecord(
                    company_name=str(disp).strip(),
                    domain=dom,
                    website=website,
                    industry=ptype or query,
                    country=None,
                    city=location,
                    employee_count_evidence=None,
                    description=pl.get("formattedAddress"),
                    contact_name=None,
                    contact_title=None,
                    contact_email=None,
                    contact_phone=normalize_phone(pl.get("nationalPhoneNumber")),
                    source_provider="google_places",
                    source_url=f"https://maps.google.com/?cid={pl.get('id', '')}",
                    is_mock=False,
                )
            )
        _upsert_provider_health(db, tenant_id, self.provider_key, "connected", f"Fetched {len(records)} Google Places records.")
        record_usage(db, tenant_id, self.provider_key, "places_search", max(1, len(records)), est_cost, agent_id="google_maps_research", is_mock=False)
        return {"status": "connected", "is_mock": False, "records": records, "credits_used": len(records)}


def verify_contact_email(
    db: Session,
    tenant_id: str,
    contact_id: str,
    use_mock: bool = True,
    http_get_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Verify a contact's email address (Agent #11) without ever treating syntax alone as live verification."""
    contact = (
        db.query(Contact).filter(Contact.id == contact_id, Contact.tenant_id == tenant_id).first()
    )
    if contact is None:
        raise LookupError(f"Contact '{contact_id}' not found.")

    norm = normalize_email(contact.email)
    if not norm:
        contact.email_verification_status = "unknown"
        contact.verification_method = None
        db.commit()
        return {"contact_id": contact.id, "email": None, "status": "unknown", "method": None, "is_mock": False}

    if not validate_email_syntax(norm):
        contact.email_verification_status = "invalid"
        contact.verification_method = "syntax_check"
        contact.last_verified_at = datetime.now(timezone.utc)
        db.commit()
        return {"contact_id": contact.id, "email": norm, "status": "invalid", "method": "syntax_check", "is_mock": False}

    if use_mock:
        local_part = norm.split("@", 1)[0]
        if "bounce" in local_part or "invalid" in local_part:
            status = "invalid"
        elif classify_email_type(norm) == "general":
            status = "risky"
        else:
            status = "mock_valid"
        contact.email_verification_status = status
        contact.verification_method = "mock_email_verifier"
        contact.last_verified_at = datetime.now(timezone.utc)
        contact.data_quality_status = "mock_verified" if status == "mock_valid" else status
        db.commit()
        record_usage(db, tenant_id, "email_verifier", "mock_verify", 1, 0.0, agent_id="email_verification", is_mock=True)
        return {"contact_id": contact.id, "email": norm, "status": status, "method": "mock_email_verifier", "is_mock": True}

    enabled, is_paid, cfg = load_tenant_provider_config(db, tenant_id, "email_verifier")
    api_key = str(cfg.get("api_key") or "").strip()
    verify_url = str(cfg.get("endpoint_url") or "https://api.hunter.io/v2/email-verifier").strip()
    if not enabled or not api_key:
        raise PermissionError("NEEDS-PROVIDER: Email verifier API key not configured; keeping status honest as unknown/unverified.")

    est_cost = float(cfg.get("cost_per_check_usd", 0.005)) if is_paid else 0.0
    budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=est_cost)
    if not budget.allowed:
        raise PermissionError(budget.reason)

    getter = http_get_fn or (lambda url, params: httpx.get(url, params=params, timeout=15.0))
    resp = getter(verify_url, {"email": norm, "api_key": api_key})
    if getattr(resp, "status_code", 500) >= 400:
        raise RuntimeError(f"Email verifier API error ({resp.status_code}).")
    payload = resp.json()
    raw_status = str(((payload.get("data") or {}).get("status")) or payload.get("status") or "unknown").lower()
    mapped = raw_status if raw_status in {"valid", "invalid", "risky"} else "unknown"
    contact.email_verification_status = mapped
    contact.verification_method = "email_verifier_api"
    contact.last_verified_at = datetime.now(timezone.utc)
    contact.data_quality_status = "verified" if mapped == "valid" else mapped
    db.commit()
    record_usage(db, tenant_id, "email_verifier", "live_verify", 1, est_cost, agent_id="email_verification", is_mock=False)
    return {"contact_id": contact.id, "email": norm, "status": mapped, "method": "email_verifier_api", "is_mock": False}


def discover_and_store_leads(
    db: Session,
    tenant_id: str,
    provider: str,
    query: str,
    location: Optional[str] = None,
    limit: int = 5,
    use_mock: bool = True,
    campaign_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    daily_credit_cap: int = 50,
    http_post_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Run Apollo or Google Places discovery under credit caps and store deduplicated CRM records."""
    if provider == "apollo":
        adapter_res = ApolloLeadSourceAdapter().search(
            db, tenant_id, query=query, country=location, limit=limit, use_mock=use_mock,
            daily_credit_cap=daily_credit_cap, http_post_fn=http_post_fn,
        )
    elif provider == "google_places":
        adapter_res = GooglePlacesLeadSourceAdapter().search(
            db, tenant_id, query=query, location=location, limit=limit, use_mock=use_mock,
            daily_credit_cap=daily_credit_cap, http_post_fn=http_post_fn,
        )
    else:
        raise ValueError("Unsupported discovery provider. Expected 'apollo' or 'google_places'.")

    records: List[DiscoveredCompanyRecord] = adapter_res["records"]
    created_leads: List[str] = []
    dedup_count = 0

    for rec in records:
        norm_domain = normalize_domain(raw_domain=rec.domain, website=rec.website)
        norm_email = normalize_email(rec.contact_email)
        comp = None
        if norm_domain:
            comp = db.query(Company).filter(Company.tenant_id == tenant_id, Company.domain == norm_domain).first()
        if comp is None:
            for cand in db.query(Company).filter(Company.tenant_id == tenant_id).all():
                if cand.name.strip().lower() == rec.company_name.strip().lower():
                    comp = cand
                    break
        if comp is None:
            comp = Company(
                tenant_id=tenant_id,
                name=rec.company_name,
                domain=norm_domain,
                website=rec.website,
                industry=rec.industry,
                country=rec.country,
                city=rec.city,
                employee_count_evidence=rec.employee_count_evidence,
                description=rec.description,
                source_provider=rec.source_provider,
                source_url=rec.source_url,
                verification_method="provider_api" if not rec.is_mock else "mock_provider",
                confidence=0.8 if norm_domain else 0.5,
                evidence_json={"provider": provider, "is_mock": rec.is_mock, "source_url": rec.source_url},
                data_quality_status="mock_sourced" if rec.is_mock else ("verified" if norm_domain else "partial"),
            )
            db.add(comp)
            db.flush()

        contact = None
        if norm_email:
            contact = db.query(Contact).filter(Contact.tenant_id == tenant_id, Contact.email == norm_email).first()
        if contact is None and (rec.contact_name or norm_email or rec.contact_phone):
            contact = Contact(
                tenant_id=tenant_id,
                company_id=comp.id,
                full_name=rec.contact_name,
                title=rec.contact_title,
                email=norm_email,
                email_type=classify_email_type(norm_email),
                email_verification_status="unknown",
                phone=rec.contact_phone,
                source_provider=rec.source_provider,
                source_url=rec.source_url,
                confidence=0.75 if norm_email else 0.45,
                evidence_json={"provider": provider, "is_mock": rec.is_mock},
                data_quality_status="unverified",
            )
            db.add(contact)
            db.flush()

        key_src = f"{campaign_id or 'global'}|{norm_domain or rec.company_name.lower()}|{norm_email or 'no_email'}"
        imp_key = f"src:{hashlib.sha256(key_src.encode('utf-8')).hexdigest()[:40]}"
        lead = db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.import_idempotency_key == imp_key).first()
        if lead is not None:
            dedup_count += 1
            continue

        lead = Lead(
            tenant_id=tenant_id,
            campaign_id=campaign_id,
            company_id=comp.id,
            status="New",
            source_provider=rec.source_provider,
            source_url=rec.source_url,
            verification_method="provider_api" if not rec.is_mock else "mock_provider",
            confidence=0.75,
            evidence_json={"provider": provider, "is_mock": rec.is_mock},
            data_quality_status="mock_sourced" if rec.is_mock else "partial",
            import_idempotency_key=imp_key,
        )
        db.add(lead)
        db.flush()
        if contact is not None:
            db.add(LeadContact(tenant_id=tenant_id, lead_id=lead.id, contact_id=contact.id, is_primary=True))
        db.add(
            LeadEvent(
                tenant_id=tenant_id,
                lead_id=lead.id,
                event_type="lead.discovered",
                actor_type="agent",
                actor_id="apollo_research" if provider == "apollo" else "google_maps_research",
                summary=f"Discovered via {rec.source_provider}: {comp.name}",
                metadata_json={"source_url": rec.source_url, "is_mock": rec.is_mock},
            )
        )
        created_leads.append(lead.id)

    db.commit()
    if created_leads:
        emit_outbox_event(
            db, tenant_id, "company.discovered", "lead_batch", campaign_id or str(uuid.uuid4()),
            {"provider": provider, "created": len(created_leads), "is_mock": adapter_res["is_mock"]},
        )
        write_audit_log(
            db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or provider,
            "lead_discovery_executed", "lead_batch", campaign_id,
            {"provider": provider, "created_leads": len(created_leads), "deduplicated": dedup_count, "is_mock": adapter_res["is_mock"]},
        )

    return {
        "provider": provider,
        "status": adapter_res["status"],
        "is_mock": adapter_res["is_mock"],
        "credits_used": adapter_res["credits_used"],
        "created_leads": len(created_leads),
        "deduplicated_rows": dedup_count,
        "lead_ids": created_leads,
    }
