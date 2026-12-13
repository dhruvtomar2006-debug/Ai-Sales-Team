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
