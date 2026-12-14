export type RbacRole = "owner" | "manager" | "human_sdr" | "viewer";

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
  tenant_id: string;
  tenant_name?: string | null;
  role: RbacRole;
  auth_provider?: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user_id: string;
  tenant_id: string;
  role: RbacRole;
  auth_provider?: string;
}

export interface OverviewResponse {
  company_onboarded: boolean;
  operating_mode: string;
  global_kill_switch: boolean;
  agents_registered: number;
  departments_count: number;
  counts: {
    campaigns: number;
    leads: number;
    companies: number;
    contacts: number;
    deals: number;
    meetings: number;
    calls: number;
    pending_approvals: number;
    tasks: number;
  };
}

export type AgentSpecStatus = "ACTIVE" | "MOCK-ONLY" | "NEEDS-PROVIDER" | "DISABLED-BY-POLICY";

export interface AgentSummary {
  agent_number: number;
  id: string;
  name: string;
  department: string;
  status: AgentSpecStatus;
  model: string;
  prompt_version: string;
  responsibilities: string[];
  allowed_tools: string[];
  trigger_events: string[];
  emitted_events: string[];
  dependencies: string[];
  required_integrations: string[];
  permission_requirements: string[];
  approval_requirements: string[];
  implementation_status: string;
  test_status: string;
  provider_status: string;
}

export interface DepartmentSummary {
  id: string;
  name: string;
  manager_id: string;
  expected_agent_count: number;
  registered_count: number;
  objective: string;
  manager: {
    id: string;
    name: string;
    role: string;
    counted_in_50: boolean;
    manages_agents: number[];
  } | null;
  status_breakdown: Record<AgentSpecStatus, number>;
  agents: Array<{
    agent_number: number;
    id: string;
    name: string;
    status: AgentSpecStatus;
    prompt_version: string;
    implementation_status: string;
    test_status: string;
    provider_status: string;
  }>;
}

export interface ApprovalItem {
  id: string;
  action_type: string;
  resource_type: string;
  resource_id: string;
  summary: string;
  status: string;
  requested_by_agent: string | null;
  created_at: string;
}

export interface KillSwitchItem {
  id: string;
  scope_type: "global" | "tenant" | "channel" | "campaign";
  scope_id: string | null;
  is_active: boolean;
  reason: string;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_type: string;
  actor_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ProviderItem {
  provider_key: string;
  category: string;
  display_name: string;
  status: string;
  free_tier_available: boolean;
  is_paid_tier: boolean;
  tenant_configured?: boolean;
  is_enabled?: boolean;
}

export interface CampaignItem {
  id: string;
  name: string;
  status: string;
  operating_mode: string;
  target_lead_count: number;
  budget_limit_usd: number;
  channels: string[];
  created_at: string;
}

export interface LeadItem {
  id: string;
  campaign_id: string | null;
  company_id: string | null;
  status: string;
  qualification_score: number | null;
  score_breakdown: {
    total_score?: number;
    min_score?: number;
    qualified?: boolean;
    unknown_fields?: string[];
    components?: Record<string, { score: number; max?: number; evidence?: string[] }>;
  } | null;
  source_provider: string;
  source_url: string | null;
  data_quality_status: string;
}

export interface CompanyItem {
  id: string;
  name: string;
  domain: string | null;
  industry: string | null;
  country: string | null;
  source_provider: string;
  data_quality_status: string;
}

export interface ContactItem {
  id: string;
  full_name: string | null;
  title: string | null;
  email: string | null;
  email_verification_status: string;
  source_provider: string;
}

export interface CsvImportResult {
  file_name: string;
  total_rows: number;
  created_leads: number;
  deduplicated_rows: number;
  lead_ids: string[];
  is_mock: boolean;
}

export interface LeadQualifyResult {
  lead_id: string;
  score: number;
  qualified: boolean;
  status: string;
  breakdown: NonNullable<LeadItem["score_breakdown"]>;
}

export interface EmailSummaryItem {
  id: string;
  lead_id: string | null;
  thread_id: string | null;
  subject: string;
  status: string;
  direction: string;
  is_mock: boolean;
  draft_version: number;
  approved_draft_version: number | null;
  reply_classification: string | null;
}

export interface EmailDetail extends EmailSummaryItem {
  campaign_id: string | null;
  contact_id: string | null;
  body_text: string;
  content_sha256: string | null;
  provider_name: string | null;
  provider_message_id: string | null;
  sent_at: string | null;
  created_at: string;
}

export interface DraftGenerateResult {
  email_id: string;
  thread_id: string;
  approval_request_id: string;
  draft_version: number;
  content_sha256: string;
  brain_citations: string[];
  brain_gaps: string[];
  is_mock: boolean;
}

export interface DraftEditResult {
  email_id: string;
  draft_version: number;
  approved_draft_version: number | null;
  content_sha256: string;
  fresh_approval_id: string;
  status: string;
  is_mock: boolean;
}

export interface MockSendResult {
  idempotent_replay: boolean;
  email_id: string;
  status: string;
  provider_message_id: string;
  is_mock: boolean;
}

export interface InboxThreadItem {
  id: string;
  channel: string;
  stage: string;
  last_classification: string | null;
  assigned_to_human: boolean;
}

export interface SimulateReplyResult {
  inbound_email_id: string;
  thread_id: string;
  category: string;
  confidence: number;
  injection_detected: boolean;
  suppressed_added: boolean;
  cancelled_pending: number;
  is_mock: boolean;
}

export interface SuppressionItem {
  id: string;
  channel: string;
  identifier: string;
  reason: string;
}

export interface MeetingItem {
  id: string;
  lead_id: string | null;
  title: string;
  status: string;
  is_mock: boolean;
  scheduled_start: string;
  scheduled_end?: string;
}

export interface MockBookMeetingResult {
  meeting_id: string;
  deal_id: string;
  status: string;
  provider_event_id: string;
  calendar_slot_key: string;
  is_mock: boolean;
}

export interface DealItem {
  id: string;
  lead_id: string | null;
  title: string;
  stage: string;
  value_usd: number | null;
  outcome: string;
  is_mock: boolean;
}

export interface SalesReportItem {
  id: string;
  report_period: string;
  period_start?: string;
  period_end?: string;
  actual_metrics: Record<string, number | string | null>;
  mock_metrics?: Record<string, number | string | null>;
  estimated_metrics: Record<string, number | string | null>;
  unavailable_metrics: string[];
  created_at?: string;
}

export interface LeadTimelineResponse {
  lead: {
    id: string;
    campaign_id: string | null;
    status: string;
    qualification_score: number | null;
    score_breakdown: LeadItem["score_breakdown"];
    source_provider: string;
    source_url: string | null;
    data_quality_status: string;
    contact_lock_owner: string | null;
    created_at: string;
  };
  company: {
    id: string;
    name: string;
    domain: string | null;
    industry: string | null;
    country: string | null;
    data_quality_status: string;
  } | null;
  contacts: Array<{
    id: string;
    full_name: string | null;
    title: string | null;
    email: string | null;
    email_type: string | null;
    email_verification_status: string;
    phone: string | null;
  }>;
  threads: InboxThreadItem[];
  emails: Array<{
    id: string;
    direction: string;
    subject: string;
    status: string;
    draft_version: number;
    approved_draft_version: number | null;
    reply_classification: string | null;
    is_mock: boolean;
  }>;
  approvals: Array<{
    id: string;
    resource_id: string;
    status: string;
    summary: string;
  }>;
  meetings: MeetingItem[];
  deals: Array<{
    id: string;
    title: string;
    stage: string;
    outcome: string;
    is_mock: boolean;
  }>;
  timeline: Array<{
    kind: string;
    id: string;
    summary?: string;
    title?: string;
    subject?: string;
    status?: string;
    stage?: string;
    event_type?: string;
    is_mock: boolean;
    timestamp: string;
    metadata?: Record<string, unknown>;
  }>;
}

export interface EvalRunItem {
  id: string;
  dataset_name: string;
  agent_id: string | null;
  prompt_version: string | null;
  total_cases: number;
  passed_cases: number;
  score: number;
  threshold: number;
  passed: boolean;
  details: Record<string, unknown>;
  created_at?: string;
}

export interface PlannerQueueResponse {
  department_workload: Record<string, { pending: number; completed: number; cancelled: number }>;
  tasks: Array<{
    id: string;
    campaign_id: string | null;
    agent_id: string;
    department: string;
    priority: number;
    status: string;
    created_at: string;
  }>;
  scheduled_actions: Array<{
    id: string;
    action_type: string;
    run_at: string;
    status: string;
    payload: Record<string, unknown>;
  }>;
}
