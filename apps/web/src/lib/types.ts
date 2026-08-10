// API types mirroring the FastAPI schemas.

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface UserOut {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_email_verified: boolean;
  avatar_url: string | null;
  created_at: string;
}

export interface OrganizationOut {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  currency: string;
  logo_url: string | null;
}

export interface MembershipWithOrg {
  id: string;
  organization_id: string;
  role: string;
  title: string | null;
  client_id: string | null;
  organization: OrganizationOut;
  permissions: string[];
}

export interface MeResponse {
  user: UserOut;
  memberships: MembershipWithOrg[];
}

export interface LeadScore {
  id: string;
  probability: number;
  score: number;
  risk: string;
  explanation: {
    summary?: string;
    top_positive_factors?: string[];
    top_negative_factors?: string[];
    feature_contributions?: { feature: string; contribution: number }[];
  };
  created_at: string;
}

export interface Lead {
  id: string;
  name: string;
  company: string | null;
  email: string | null;
  phone: string | null;
  source: string | null;
  budget: number | null;
  company_size: number | null;
  industry: string | null;
  requirements: string | null;
  priority: string;
  urgency: string;
  status: string;
  assigned_to_id: string | null;
  expected_close_date: string | null;
  last_activity_at: string | null;
  created_at: string;
  updated_at: string;
  latest_score: LeadScore | null;
}

export interface LeadActivity {
  id: string;
  kind: string;
  content: string | null;
  actor_id: string | null;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface ClientContact {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  title: string | null;
  is_primary: boolean;
}

export interface Client {
  id: string;
  name: string;
  company: string | null;
  email: string | null;
  phone: string | null;
  website: string | null;
  industry: string | null;
  address: string | null;
  status: string;
  created_at: string;
  contacts: ClientContact[];
}

export interface ClientHealth {
  status: "healthy" | "at_risk" | "critical";
  factors: string[];
  metrics: Record<string, number>;
}

export interface ClientNote {
  id: string;
  content: string;
  author_id: string | null;
  created_at: string;
}

export interface Project {
  id: string;
  client_id: string | null;
  name: string;
  description: string | null;
  status: string;
  budget: number | null;
  start_date: string | null;
  due_date: string | null;
  health: string | null;
  health_details: { factors?: string[]; metrics?: Record<string, unknown> };
  created_at: string;
  updated_at: string;
  members: { id: string; user_id: string; role: string }[];
  task_counts: Record<string, number> | null;
}

export interface Task {
  id: string;
  project_id: string | null;
  title: string;
  description: string | null;
  status: string;
  priority: string;
  assignee_id: string | null;
  due_date: string | null;
  completed_at: string | null;
  is_blocked: boolean;
  blocked_reason: string | null;
  created_by_ai: boolean;
  created_at: string;
  updated_at: string;
}

export interface TaskComment {
  id: string;
  author_id: string | null;
  content: string;
  created_at: string;
}

export interface InvoiceItem {
  id: string;
  position: number;
  description: string;
  quantity: number;
  unit_price: number;
  amount: number;
}

export interface Payment {
  id: string;
  amount: number;
  method: string | null;
  reference: string | null;
  paid_at: string;
}

export interface Invoice {
  id: string;
  client_id: string | null;
  project_id: string | null;
  number: string;
  status: string;
  currency: string;
  issue_date: string | null;
  due_date: string | null;
  paid_at: string | null;
  notes: string | null;
  subtotal: number;
  tax_rate: number;
  total: number;
  amount_paid: number;
  created_at: string;
  items: InvoiceItem[];
  payments: Payment[];
}

export interface Document {
  id: string;
  client_id: string | null;
  project_id: string | null;
  uploaded_by_id: string | null;
  title: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
  error: string | null;
  is_client_visible: boolean;
  chunk_count: number;
  processed_at: string | null;
  created_at: string;
}

export interface Citation {
  document_id: string;
  document_title: string;
  chunk_id: string;
  chunk_index: number;
  snippet: string;
  similarity: number;
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  content: string;
  tool_calls: { tool: string; arguments: Record<string, unknown>; ok: boolean }[];
  citations: Citation[];
  pending_action_ids: string[];
}

export interface Conversation {
  id: string;
  title: string;
  kind: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  role: string;
  content: string;
  meta: {
    tool_calls?: { tool: string; ok: boolean }[];
    pending_action_ids?: string[];
  };
  created_at: string;
}

export interface AIAction {
  id: string;
  action_type: string;
  title: string;
  description: string | null;
  payload: Record<string, unknown>;
  status: string;
  result: Record<string, unknown>;
  source: string;
  created_at: string;
  reviewed_at: string | null;
  executed_at: string | null;
}

export interface DashboardMetrics {
  total_revenue: number;
  revenue_this_month: number;
  revenue_last_month: number;
  revenue_change_pct: number | null;
  active_clients: number;
  active_projects: number;
  open_leads: number;
  lead_conversion_rate: number | null;
  outstanding_amount: number;
  overdue_invoices: number;
  overdue_tasks: number;
  project_health: Record<string, number>;
}

export interface FullAnalytics extends DashboardMetrics {
  average_deal_size: number | null;
  project_completion_rate: number | null;
  revenue_over_time: { month: string; revenue: number }[];
  leads_by_source: { source: string; count: number }[];
  lead_funnel: { status: string; count: number }[];
  project_status: { status: string; count: number }[];
  invoice_status: { status: string; count: number; amount: number }[];
  team_productivity: { name: string; tasks_touched: number; tasks_completed: number }[];
}

export interface Insight {
  headline: string;
  detail: string;
  severity: "positive" | "info" | "warning" | "critical";
  kind: string;
}

export interface InsightsResponse {
  signals: { kind: string; severity: string; fact: string; data: Record<string, unknown> }[];
  insights: Insight[] | null;
  narrated: boolean;
}

export interface AppNotification {
  id: string;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  read_at: string | null;
  created_at: string;
}

export interface AuditLog {
  id: string;
  actor_id: string | null;
  actor_label: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface AutomationRule {
  id: string;
  name: string;
  description: string | null;
  is_enabled: boolean;
  trigger: string;
  conditions: Record<string, unknown>;
  action: string;
  requires_approval: boolean;
  last_run_at: string | null;
  created_at: string;
}

export interface AutomationRun {
  id: string;
  rule_id: string;
  status: string;
  matched_count: number;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface SearchResult {
  type: string;
  id: string;
  title: string;
  subtitle: string | null;
  url: string;
}

export interface Member {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  title: string | null;
  client_id: string | null;
}

export interface Meeting {
  id: string;
  title: string;
  project_id: string | null;
  client_id: string | null;
  analysis: {
    summary?: string;
    decisions?: string[];
    risks?: string[];
    action_items?: unknown[];
  };
  analyzed_at: string | null;
  created_at: string;
}

export interface MeetingTask {
  id: string;
  title: string;
  description: string | null;
  owner_hint: string | null;
  due_date_hint: string | null;
  priority: string;
  status: string;
  created_task_id: string | null;
}

export interface EmailAnalysis {
  intent: string;
  urgency: string;
  sentiment: string;
  summary: string;
  suggested_subject: string;
  suggested_response: string;
  tone: string;
  next_action: string;
}

export interface AIUsageSummary {
  period: string;
  total_requests: number;
  total_input_tokens: number;
  total_output_tokens: number;
  estimated_cost_usd: number;
  by_feature: {
    feature: string;
    requests: number;
    input_tokens: number;
    output_tokens: number;
    cost_usd: number;
  }[];
}

export interface RAGResponse {
  answer: string;
  citations: Citation[];
  retrieved_chunks: number;
  grounded: boolean;
}

export interface MLModelInfo {
  active: boolean;
  scope?: string;
  version?: number;
  algorithm?: string;
  trained_at?: string;
  training_rows?: number;
  feature_names?: string[];
  metrics?: {
    chosen: Record<string, number>;
    baseline_logistic: Record<string, number>;
    xgboost: Record<string, number>;
    test_size: number;
    positive_rate: number;
  };
}
