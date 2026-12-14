"""Complete Phase 1 relational schema covering all 38 core entities."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false as sa_false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TenantScopedMixin, TimestampMixin, new_uuid, utc_now


# 1. tenants
class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


# 2. users
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    auth_user_id: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


# 3. tenant_memberships
class TenantMembership(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "tenant_memberships"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_membership_tenant_user"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(50), default="owner", nullable=False)


# 4. tenant_settings
class TenantSetting(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "tenant_settings"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_tenant_settings_tenant"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    operating_mode: Mapped[str] = mapped_column(
        String(50), default="draft_and_approve", nullable=False
    )
    global_kill_switch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    daily_budget_usd: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    default_country: Mapped[str] = mapped_column(String(10), default="IN", nullable=False)
    default_timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    compliance_rules: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    pipeline_stages: Mapped[List[str]] = mapped_column(
        JSON,
        default=lambda: [
            "New",
            "Researched",
            "Qualified",
            "Contacted",
            "Replied",
            "Interested",
            "Meeting Booked",
            "Proposal Sent",
            "Negotiation",
            "Won",
            "Lost",
        ],
        nullable=False,
    )


# 5. company_profiles
class CompanyProfile(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "company_profiles"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_company_profile_tenant"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    website: Mapped[Optional[str]] = mapped_column(String(500))
    industry: Mapped[Optional[str]] = mapped_column(String(150))
    description: Mapped[Optional[str]] = mapped_column(Text)
    products_services: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    pricing_notes: Mapped[Optional[str]] = mapped_column(Text)
    ideal_customer_summary: Mapped[Optional[str]] = mapped_column(Text)
    value_propositions: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    differentiators: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    approved_offers: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    prohibited_claims: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    brand_voice: Mapped[Optional[str]] = mapped_column(Text)
    supported_languages: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["English"], nullable=False
    )
    meeting_preferences: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 6. knowledge_documents
class KnowledgeDocument(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="general", nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uploaded_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL")
    )


# 7. knowledge_chunks
class KnowledgeChunk(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_knowledge_chunks_doc", "tenant_id", "document_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 8. campaigns
class Campaign(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    instruction_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False, index=True)
    operating_mode: Mapped[str] = mapped_column(String(50), default="draft_and_approve", nullable=False)
    target_lead_count: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    budget_limit_usd: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    channels: Mapped[List[str]] = mapped_column(JSON, default=lambda: ["email"], nullable=False)
    plan_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL")
    )


# 9. campaign_targets
class CampaignTarget(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "campaign_targets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    industry: Mapped[Optional[str]] = mapped_column(String(150))
    company_type: Mapped[Optional[str]] = mapped_column(String(150))
    geography: Mapped[Optional[str]] = mapped_column(String(150))
    company_size: Mapped[Optional[str]] = mapped_column(String(100))
    decision_maker_titles: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    qualification_criteria: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 10. agent_definitions (global + tenant overrides tracked via registry & DB sync)
class AgentDefinitionRecord(Base, TimestampMixin):
    __tablename__ = "agent_definitions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    agent_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    responsibilities: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    input_schema: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_schema: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    allowed_tools: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    trigger_events: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    emitted_events: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    dependencies: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    required_integrations: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    permission_requirements: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    approval_requirements: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    execution_limits: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    model: Mapped[str] = mapped_column(String(80), default="gemini-2.0-flash", nullable=False)
    rate_limit: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="ACTIVE", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(40), default="v1.0.0", nullable=False)
    usage_counters: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    implementation_status: Mapped[str] = mapped_column(String(40), nullable=False)
    test_status: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_status: Mapped[str] = mapped_column(String(40), nullable=False)


# 11. agent_runs
class AgentRun(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("agent_definitions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campaign_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(40), default="queued", nullable=False, index=True)
    trigger_event: Mapped[Optional[str]] = mapped_column(String(120))
    correlation_id: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    prompt_version: Mapped[Optional[str]] = mapped_column(String(40))
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tool_calls_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    input_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# 12. agent_tasks
class AgentTask(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "agent_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_run_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="SET NULL"), index=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("agent_definitions.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_agent_task_idemp"),)


# 14. companies (defined before leads/contacts FK references)
class Company(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "companies"
    __table_args__ = (
        Index(
            "uq_companies_tenant_domain_not_null",
            "tenant_id",
            "domain",
            unique=True,
            postgresql_where=text("domain IS NOT NULL"),
            sqlite_where=text("domain IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    website: Mapped[Optional[str]] = mapped_column(String(500))
    industry: Mapped[Optional[str]] = mapped_column(String(150))
    country: Mapped[Optional[str]] = mapped_column(String(80))
    city: Mapped[Optional[str]] = mapped_column(String(120))
    employee_count_evidence: Mapped[Optional[str]] = mapped_column(String(120))
    description: Mapped[Optional[str]] = mapped_column(Text)
    source_provider: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    discovery_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    verification_method: Mapped[Optional[str]] = mapped_column(String(100))
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    data_quality_status: Mapped[str] = mapped_column(String(40), default="unverified", nullable=False)


# 15. contacts
class Contact(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "contacts"
    __table_args__ = (
        Index(
            "uq_contacts_tenant_email_not_null",
            "tenant_id",
            "email",
            unique=True,
            postgresql_where=text("email IS NOT NULL"),
            sqlite_where=text("email IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    company_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    full_name: Mapped[Optional[str]] = mapped_column(String(200))
    title: Mapped[Optional[str]] = mapped_column(String(150))
    email: Mapped[Optional[str]] = mapped_column(String(320), index=True)
    email_type: Mapped[Optional[str]] = mapped_column(String(30))  # individual | general | unknown
    email_verification_status: Mapped[str] = mapped_column(
        String(30), default="unknown", nullable=False
    )
    phone: Mapped[Optional[str]] = mapped_column(String(50), index=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(String(500))
    source_provider: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    discovery_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    verification_method: Mapped[Optional[str]] = mapped_column(String(100))
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    data_quality_status: Mapped[str] = mapped_column(String(40), default="unverified", nullable=False)


# 13. leads
class Lead(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "leads"
    __table_args__ = (
        Index(
            "uq_leads_tenant_import_key_not_null",
            "tenant_id",
            "import_idempotency_key",
            unique=True,
            postgresql_where=text("import_idempotency_key IS NOT NULL"),
            sqlite_where=text("import_idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    campaign_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), index=True
    )
    company_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(40), default="New", nullable=False, index=True)
    qualification_score: Mapped[Optional[float]] = mapped_column(Float)
    score_breakdown: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source_provider: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    discovery_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    verification_method: Mapped[Optional[str]] = mapped_column(String(100))
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    data_quality_status: Mapped[str] = mapped_column(String(40), default="unverified", nullable=False)
    import_idempotency_key: Mapped[Optional[str]] = mapped_column(String(180))
    contact_lock_owner: Mapped[Optional[str]] = mapped_column(String(80))
    contact_locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# 16. lead_contacts
class LeadContact(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "lead_contacts"
    __table_args__ = (UniqueConstraint("tenant_id", "lead_id", "contact_id", name="uq_lead_contact"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    contact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# 17. lead_events
class LeadEvent(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "lead_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(40), nullable=False)  # agent | user | system | provider
    actor_id: Mapped[Optional[str]] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 18. conversation_threads
class ConversationThread(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "conversation_threads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    contact_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    stage: Mapped[str] = mapped_column(String(50), default="open", nullable=False)
    last_classification: Mapped[Optional[str]] = mapped_column(String(50))
    assigned_to_human: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# 19. email_sequences
class EmailSequence(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "email_sequences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    steps_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# 20. email_messages
class EmailMessage(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "email_messages"
    __table_args__ = (
        Index(
            "uq_email_messages_tenant_idemp_not_null",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
            sqlite_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    thread_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("conversation_threads.id", ondelete="SET NULL"), index=True
    )
    campaign_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), index=True
    )
    contact_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # outbound | inbound
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False, index=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false(), nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(180))
    draft_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    approved_draft_version: Mapped[Optional[int]] = mapped_column(Integer)
    content_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    reply_classification: Mapped[Optional[str]] = mapped_column(String(50))
    provider_name: Mapped[Optional[str]] = mapped_column(String(80))
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(200), index=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# 21. calls
class CallRecord(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    contact_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # outbound | inbound
    status: Mapped[str] = mapped_column(String(40), default="planned", nullable=False)
    provider_name: Mapped[Optional[str]] = mapped_column(String(80))
    provider_call_sid: Mapped[Optional[str]] = mapped_column(String(200), index=True)
    recording_consent_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    transcript_status: Mapped[str] = mapped_column(String(40), default="unavailable", nullable=False)
    transcript_text: Mapped[Optional[str]] = mapped_column(Text)
    language_detected: Mapped[Optional[str]] = mapped_column(String(40))
    analysis_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 22. messages (WhatsApp / SMS)
class ChannelMessage(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    thread_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("conversation_threads.id", ondelete="SET NULL"), index=True
    )
    contact_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    channel: Mapped[str] = mapped_column(String(30), nullable=False)  # whatsapp | sms
    direction: Mapped[str] = mapped_column(String(20), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    template_name: Mapped[Optional[str]] = mapped_column(String(150))
    status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False)
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(200))


# 23. meetings
class Meeting(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "meetings"
    __table_args__ = (
        Index(
            "uq_meetings_tenant_slot_active",
            "tenant_id",
            "calendar_slot_key",
            unique=True,
            postgresql_where=text("calendar_slot_key IS NOT NULL AND status <> 'cancelled'"),
            sqlite_where=text("calendar_slot_key IS NOT NULL AND status <> 'cancelled'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    contact_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="pending_confirmation", nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false(), nullable=False)
    calendar_slot_key: Mapped[Optional[str]] = mapped_column(String(120))
    provider_name: Mapped[Optional[str]] = mapped_column(String(80))
    provider_event_id: Mapped[Optional[str]] = mapped_column(String(200))
    notes: Mapped[Optional[str]] = mapped_column(Text)


# 24. deals
class Deal(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "deals"
    __table_args__ = (
        Index(
            "uq_deals_tenant_idemp_not_null",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
            sqlite_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    company_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    stage: Mapped[str] = mapped_column(String(60), default="New", nullable=False, index=True)
    value_usd: Mapped[Optional[float]] = mapped_column(Float)
    expected_close_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[Optional[str]] = mapped_column(String(20))  # won | lost | open
    outcome_reason: Mapped[Optional[str]] = mapped_column(Text)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false(), nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(180))


# 25. tasks
class SalesTask(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lead_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    assignee_type: Mapped[str] = mapped_column(String(20), default="agent", nullable=False)
    assignee_id: Mapped[Optional[str]] = mapped_column(String(80))
    priority: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# 26. suppression_list
class SuppressionEntry(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "suppression_list"
    __table_args__ = (UniqueConstraint("tenant_id", "channel", "identifier", name="uq_suppression"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)  # email | whatsapp | sms | voice | all
    identifier: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(120), nullable=False)


# 27. channel_consents
class ChannelConsent(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "channel_consents"
    __table_args__ = (UniqueConstraint("tenant_id", "contact_id", "channel", name="uq_channel_consent"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="unknown", nullable=False)  # opted_in|opted_out|unknown
    country_code: Mapped[Optional[str]] = mapped_column(String(10))
    lawful_basis: Mapped[Optional[str]] = mapped_column(String(80))
    source: Mapped[Optional[str]] = mapped_column(String(200))


# 28. consent_log
class ConsentLog(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "consent_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(30))
    new_status: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[Optional[str]] = mapped_column(String(80))


# 29. approval_requests
class ApprovalRequest(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(80), nullable=False)
    requested_by_agent: Mapped[Optional[str]] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    decision_note: Mapped[Optional[str]] = mapped_column(Text)
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# 30. provider_credentials
class ProviderCredential(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "provider_credentials"
    __table_args__ = (UniqueConstraint("tenant_id", "provider_key", name="uq_provider_cred"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    encrypted_config: Mapped[str] = mapped_column(Text, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_paid_tier: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# 31. provider_health
class ProviderHealth(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "provider_health"
    __table_args__ = (UniqueConstraint("tenant_id", "provider_key", name="uq_provider_health"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="unconfigured", nullable=False)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    detail: Mapped[Optional[str]] = mapped_column(Text)


# 32. scheduled_actions
class ScheduledAction(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "scheduled_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="scheduled", nullable=False, index=True)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 33. webhook_events
class WebhookEvent(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "webhook_events"
    __table_args__ = (UniqueConstraint("tenant_id", "provider_key", "external_event_id", name="uq_webhook_idemp"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(80), nullable=False)
    external_event_id: Mapped[str] = mapped_column(String(200), nullable=False)
    signature_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# 34. outbox_events
class OutboxEvent(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "outbox_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)


# 35. daily_usage
class DailyUsage(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "daily_usage"
    __table_args__ = (UniqueConstraint("tenant_id", "usage_date", "provider_key", name="uq_daily_usage"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    usage_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)
    provider_key: Mapped[str] = mapped_column(String(80), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


# 36. usage_metering
class UsageMetering(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "usage_metering"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    agent_id: Mapped[Optional[str]] = mapped_column(String(80))
    operation: Mapped[str] = mapped_column(String(100), nullable=False)
    units: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_measured: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


# 37. sales_reports
class SalesReport(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "sales_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_period: Mapped[str] = mapped_column(String(30), nullable=False)  # daily | weekly | monthly
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    mock_metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    estimated_metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    unavailable_metrics: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)


# 38. audit_logs
class AuditLog(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_type: Mapped[str] = mapped_column(String(40), nullable=False)  # user | agent | system
    actor_id: Mapped[Optional[str]] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(80))
    details_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 39. cost_ledger
class CostLedger(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "cost_ledger"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    model: Mapped[Optional[str]] = mapped_column(String(80))
    agent_id: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    agent_run_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="SET NULL"), index=True
    )
    operation: Mapped[str] = mapped_column(String(100), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    units: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_measured: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(80), index=True)


# 40. prompt_versions
class PromptVersion(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "prompt_versions"
    __table_args__ = (UniqueConstraint("tenant_id", "agent_id", "version", name="uq_prompt_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("agent_definitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    file_path: Mapped[str] = mapped_column(String(300), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)


# 41. eval_runs
class EvalRun(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    dataset_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    agent_id: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    prompt_version: Mapped[Optional[str]] = mapped_column(String(40))
    total_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, default=0.9, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    details_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


# 42. kill_switches
class KillSwitch(Base, TimestampMixin, TenantScopedMixin):
    __tablename__ = "kill_switches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    scope_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # global|tenant|channel|campaign
    scope_id: Mapped[Optional[str]] = mapped_column(String(120), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    activated_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL")
    )
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
