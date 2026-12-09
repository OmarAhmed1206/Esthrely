export type RequestStatus =
  | "queued"
  | "running"
  | "awaiting_approval"
  | "approved"
  | "rejected"
  | "infeasible"
  | "completed"
  | "failed";

export type ApprovalStatus = "not_needed" | "pending" | "approved" | "rejected";

export type ConstraintType = "required" | "preferred";

export interface User {
  id: string;
  email: string;
  display_name: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export type PaymentMethod = "cash" | "credit_card";

export interface Profile {
  preferred_language: "en" | "ar" | "fr" | "de" | "ja";
  payment_method?: PaymentMethod;
  full_name?: string | null;
  phone_number?: string | null;
  address_line?: string | null;
  city?: string | null;
  governorate?: string | null;
  zip_code?: string | null;
  apartment_number?: string | null;
  door_number?: string | null;
  emergency_address?: string | null;
  address_pin?: string | null;
  has_address_pin?: boolean;
  delivery_notes?: string | null;
  auto_complete_on_approval?: boolean;
}

export interface BudgetInput {
  budget_type: "one_time";
  amount: string;
  currency: "EGP";
  period_start: null;
  period_end: null;
}

export interface Budget extends BudgetInput {
  spent_amount: string;
  remaining_amount: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ShoppingRequestAccepted {
  request_id: string;
  conversation_id: string;
  status: RequestStatus;
  events_url: string;
}

export interface ShoppingRequestListItem {
  request_id: string;
  conversation_id: string;
  message: string;
  status: RequestStatus;
  approval_status: ApprovalStatus;
  created_at: string;
}

export interface AppliedMemory {
  id: string;
  memory_key: string;
  label: string;
  constraint_type: ConstraintType;
}

export interface MemoryValue {
  value: string;
  system?: string;
}

export interface ActiveMemory {
  id: string;
  memory_key: string;
  category: string;
  value: MemoryValue;
  constraint_type: ConstraintType;
  label: string;
  source: string;
  consented_at: string;
  last_used_at: string | null;
}

export interface MemoryProposal {
  id: string;
  memory_key: string;
  category: string;
  value: MemoryValue;
  constraint_type: ConstraintType;
  evidence_text: string;
  reason: string;
  status: "pending" | "accepted" | "rejected";
}

export interface CandidateOffer {
  offer_id: string;
  product_id: string;
  product_name: string;
  brand: string;
  category: string;
  product_type: string;
  store_id: string;
  store_name: string;
  is_simulated: boolean;
  price: string;
  currency: "EGP";
  delivery_fee: string;
  total: string;
  stock_status: "in_stock" | "out_of_stock" | "unknown";
  variant: Record<string, string>;
  specifications?: Record<string, string>;
  product_url: string;
  search_query?: string | null;
  search_pass: 1 | 2;
  within_budget: boolean;
  relevance_score: number | null;
  relevance_reason: string | null;
}

export interface ReplanLogEntry {
  attempt: number;
  relaxed_preferences: string[];
  reason: string;
}

export interface Explanation {
  summary: string;
  selected_offer_reason: string;
  memory_used: string[];
  relaxed_preferences: string[];
  uncertainty: string | null;
}

export interface ShoppingResult {
  request_id: string;
  conversation_id: string;
  status: RequestStatus;
  approval_status: ApprovalStatus;
  created_at: string;
  ai_mode: "live" | "mock" | null;
  intent_summary: string | null;
  clarification_question: string | null;
  error_message: string | null;
  ui_actions?: Record<string, unknown> | null;
  applied_memories: AppliedMemory[];
  ignored_memories: AppliedMemory[];
  memory_proposals: MemoryProposal[];
  candidate_offers: CandidateOffer[];
  selected_offer: { offer_id: string } | null;
  selected_offers?: Array<{ offer_id: string }> | null;
  replan_log: ReplanLogEntry[];
  explanation: Explanation | null;
  item_subtotal: string | null;
  delivery_total: string | null;
  grand_total: string | null;
  budget_amount: string | null;
  budget_spent: string | null;
  budget_limit: string | null;
  budget_remaining_before_order: string | null;
  projected_remaining_after_order: string | null;
  shortfall: string | null;
  is_feasible: boolean;
  currency: "EGP" | null;
}

export interface ProgressEventMessage {
  request_id: string;
  sequence_no: number;
  node: string;
  status: "running" | "completed" | "replanning" | "failed";
  message: string;
  replan_attempt: number | null;
  created_at: string;
}

export interface ApproveResult {
  order_id: string;
  request_id: string;
  status: "simulated_placed";
  item_subtotal: string;
  delivery_total: string;
  total: string;
  currency: "EGP";
  budget_remaining: string;
}

export interface OrderItem {
  product_name: string;
  brand: string;
  store_name: string;
  variant: Record<string, string>;
  quantity: number;
  price: string;
  product_url?: string | null;
}

export interface Order {
  order_id: string;
  request_id: string;
  status: "simulated_placed";
  item_subtotal: string;
  delivery_total: string;
  total: string;
  currency: "EGP";
  created_at: string;
  items: OrderItem[];
}

export interface CartItem {
  id: string;
  request_id: string | null;
  order_id: string | null;
  store_name: string;
  product_name: string;
  brand: string;
  variant: Record<string, string>;
  product_url?: string | null;
  price: string;
  delivery_fee: string;
  currency: "EGP";
  quantity: number;
  created_at: string;
}

export interface CartStoreGroup {
  store_name: string;
  items: CartItem[];
  item_subtotal: string;
  delivery_total: string;
  store_total: string;
}

export interface Cart {
  groups: CartStoreGroup[];
  total_items: number;
  grand_total: string;
  currency: "EGP";
}

export interface CartCheckoutResult {
  checked_out_count: number;
  payment_method: PaymentMethod;
  grand_total: string;
  currency: "EGP";
  delivery_summary: string;
  groups: CartStoreGroup[];
}
