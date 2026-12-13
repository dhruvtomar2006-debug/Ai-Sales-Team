"""Company onboarding & Company Brain endpoints."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.control.company_brain import ingest_knowledge_document, retrieve_company_knowledge
from app.control.monitoring import write_audit_log
from app.core.dependencies import (
    AuthContext,
    get_auth_context,
    get_tenant_db,
    require_manager_or_owner,
    require_operator,
)
from app.models import CompanyProfile, KnowledgeDocument
from app.schemas.auth import CompanyProfileUpsert
from app.schemas.control import KnowledgeSearchRequest

router = APIRouter(tags=["company_brain"])


@router.get("/onboarding/company")
def get_company_profile(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Fetch tenant company profile and onboarding completion status."""
    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == ctx.tenant_id).first()
    if profile is None:
        return {"onboarded": False, "profile": None}
    return {
        "onboarded": True,
        "profile": {
            "id": profile.id,
            "company_name": profile.company_name,
            "website": profile.website,
            "industry": profile.industry,
            "description": profile.description,
            "products_services": profile.products_services,
            "pricing_notes": profile.pricing_notes,
            "ideal_customer_summary": profile.ideal_customer_summary,
            "value_propositions": profile.value_propositions,
            "differentiators": profile.differentiators,
            "approved_offers": profile.approved_offers,
            "prohibited_claims": profile.prohibited_claims,
            "brand_voice": profile.brand_voice,
            "supported_languages": profile.supported_languages,
            "meeting_preferences": profile.meeting_preferences,
        },
    }


@router.put("/onboarding/company")
def upsert_company_profile(
    payload: CompanyProfileUpsert,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Create or update tenant Company Profile."""
    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == ctx.tenant_id).first()
    data = payload.model_dump()
    if profile is None:
        profile = CompanyProfile(tenant_id=ctx.tenant_id, **data)
        db.add(profile)
    else:
        for k, v in data.items():
            setattr(profile, k, v)
    db.commit()
    db.refresh(profile)
    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "company_profile_updated",
        "company_profile",
        profile.id,
        {"company_name": profile.company_name},
    )
    return {"onboarded": True, "id": profile.id, "company_name": profile.company_name}


@router.get("/company-brain/documents")
def list_knowledge_documents(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """List tenant-isolated Company Brain documents."""
    docs = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.tenant_id == ctx.tenant_id)
        .order_by(KnowledgeDocument.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "file_name": d.file_name,
                "file_type": d.file_type,
                "source_reference": d.source_reference,
                "chunk_count": d.chunk_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ]
    }


@router.post("/company-brain/documents", status_code=201)
async def upload_knowledge_document(
    title: str = Form(...),
    category: str = Form("general"),
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Upload and index a TXT, PDF, or DOCX file into the tenant Company Brain."""
    raw = await file.read()
    try:
        doc = ingest_knowledge_document(
            db=db,
            tenant_id=ctx.tenant_id,
            title=title,
            category=category,
            file_name=file.filename or "upload.txt",
            raw_bytes=raw,
            uploaded_by_user_id=ctx.user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "id": doc.id,
        "title": doc.title,
        "category": doc.category,
        "file_type": doc.file_type,
        "chunk_count": doc.chunk_count,
        "source_reference": doc.source_reference,
    }


@router.post("/company-brain/search")
def search_company_brain(
    payload: KnowledgeSearchRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Retrieve cited Company Brain chunks for the active tenant only."""
    hits = retrieve_company_knowledge(db, ctx.tenant_id, payload.query, limit=payload.limit)
    return {"query": payload.query, "results": hits}
