export type Role = "student" | "loan_manager" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  student_id?: string | null;
  manager_id?: string | null;
  can_record_decisions?: boolean;
}

export interface ExtractedField {
  id: string;
  field_name: string;
  value: string | null;
  normalized_value: string | null;
  confidence: number;
  source_page: number | null;
  status: "extracted" | "low_confidence" | "not_found" | "confirmed" | "corrected";
  evidence: string | null;
  original_value: string | null;
  updated_at: string;
}

export interface DocVersion {
  id: string;
  version_no: number;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  page_count: number;
  uploaded_at: string;
  processing_status: string;
  processing_error: string | null;
  processed_at: string | null;
  ocr_engine: string | null;
  ocr_confidence: number | null;
  replacement_reason: string | null;
  classification: { doc_type: string; confidence: number; scores: Record<string, number>; evidence: string[]; confident: boolean } | null;
  file_metadata: Record<string, unknown>;
  extracted_fields?: ExtractedField[];
  ocr_pages?: { page: number; text: string; confidence: number; method: string; word_count: number }[] | null;
}

export interface AppDocument {
  id: string;
  application_id: string;
  declared_type: string;
  detected_type: string | null;
  classification_confidence: number | null;
  verified_type: string | null;
  belongs_to: string;
  status: string;
  current_version_no: number;
  effective_type: string;
  declared_type_label: string;
  effective_type_label: string;
  type_mismatch: boolean;
  current_version: DocVersion | null;
  versions?: DocVersion[];
  created_at: string;
}

export interface AcademicRecord {
  id?: string;
  level: string;
  examination: string | null;
  institution: string | null;
  board_or_university: string | null;
  marks_obtained: number | null;
  max_marks: number | null;
  percentage: number | null;
  passing_year: number | null;
}

export interface CoApplicant {
  id?: string;
  full_name: string;
  relationship_to_student: string;
  date_of_birth: string | null;
  occupation_type: string | null;
  employer_name: string | null;
  annual_income: number | null;
  existing_monthly_emi: number | null;
  phone: string | null;
  email: string | null;
  pan_number: string | null;
}

export interface Financial {
  tuition_fee: number | null;
  living_expenses: number | null;
  other_expenses: number | null;
  total_course_cost: number | null;
  own_contribution: number | null;
  scholarship_amount: number | null;
  family_annual_income: number | null;
  existing_liabilities: number | null;
  existing_monthly_emi: number | null;
  collateral_offered: boolean;
  collateral_type: string | null;
  collateral_value: number | null;
  credit_check_consent: boolean;
  credit_score: number | null;
}

export interface Application {
  id: string;
  reference_no: string;
  status: string;
  qc_status: string;
  current_step: number;
  requested_amount: number | null;
  tenure_months: number | null;
  loan_purpose: string | null;
  loan_product_id: string | null;
  applicant_name: string | null;
  applicant_dob: string | null;
  applicant_gender: string | null;
  applicant_phone: string | null;
  applicant_address: string | null;
  applicant_city: string | null;
  applicant_state: string | null;
  applicant_postal_code: string | null;
  applicant_pan: string | null;
  applicant_aadhaar_last4: string | null;
  applicant_passport: string | null;
  institution_id: string | null;
  course_id: string | null;
  institution_name: string | null;
  university_name: string | null;
  course_name: string | null;
  course_level: string | null;
  course_duration_months: number | null;
  course_start_date: string | null;
  study_country: string | null;
  admission_status: string | null;
  submitted_at: string | null;
  submission_count: number;
  created_at: string;
  updated_at: string;
  academic_records: AcademicRecord[];
  co_applicants: CoApplicant[];
  financial: Financial | null;
  documents: AppDocument[];
  loan_product: { id: string; code: string; name: string; interest_rate: number; max_tenure_months: number; min_amount: number; max_amount: number } | null;
  student: { id: string; email: string; full_name: string };
  assigned_manager: { id: string; name: string; user_id: string } | null;
  current_qc_report_id: string | null;
}

export interface ApplicationSummary {
  id: string;
  reference_no: string;
  status: string;
  qc_status: string;
  applicant_name: string | null;
  institution_name: string | null;
  course_name: string | null;
  requested_amount: number | null;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
  current_step: number;
  assigned_manager: { id: string; name: string } | null;
  document_count: number;
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ValidationResult {
  id: string;
  category: string;
  code: string;
  title: string;
  status: "pass" | "fail" | "warn" | "unresolved";
  severity: "info" | "low" | "medium" | "high" | "critical";
  field_name: string | null;
  value_a: string | null;
  source_a: string | null;
  value_b: string | null;
  source_b: string | null;
  document_ids: string[];
  explanation: string | null;
  suggested_action: string | null;
  similarity: number | null;
  requires_manual_review: boolean;
  resolution: "confirmed" | "overridden" | null;
  resolution_reason: string | null;
  resolved_by?: string | null;
  resolved_at: string | null;
}

export interface RiskFlag {
  id: string;
  document_id: string | null;
  flag_type: string;
  severity: string;
  description: string;
  evidence: Record<string, unknown>;
  status: "open" | "dismissed" | "confirmed";
  review_reason: string | null;
  reviewed_by?: string | null;
  reviewed_at: string | null;
}

export interface ChecklistItem {
  code: string;
  name: string;
  level: string;
  applies: boolean;
  accepted_types: string[];
  satisfied: boolean | null;
  document_ids: string[];
  issues: string[];
}

export interface QCReport {
  id: string;
  application_id: string;
  run_number: number;
  status: "PROCESSING" | "PASS" | "REVIEW" | "INCOMPLETE" | "PENDING";
  is_current: boolean;
  pipeline_complete: boolean;
  stage_status: Record<string, string>;
  summary: {
    documents_received?: { document_id: string; label: string; type: string; declared_type: string; classification_confidence: number; confidence: number; processing_ok: boolean }[];
    documents_missing?: string[];
    checklist?: ChecklistItem[];
    counts?: Record<string, number>;
    disclaimer?: string;
  };
  overall_confidence: number | null;
  status_reasons: string[];
  trigger_reason: string | null;
  queued_at: string;
  started_at: string | null;
  completed_at: string | null;
  error: string | null;
  resolved_at: string | null;
  resolved_by: string | null;
  resolution_note: string | null;
  results: ValidationResult[];
  risk_flags: RiskFlag[];
  processing_seconds: number | null;
}

export interface RuleResult {
  rule_id: string;
  code: string;
  name: string;
  category: string;
  severity: string;
  metric: string;
  operator: string;
  expected: unknown;
  outcome: "passed" | "failed" | "unresolved" | "not_applicable";
  actual: unknown;
  source: string | null;
  explanation: string;
  description: string | null;
}

export interface Eligibility {
  id: string;
  outcome: "MEETS_CRITERIA" | "DOES_NOT_MEET" | "UNRESOLVED";
  rule_results: RuleResult[];
  metrics: Record<string, { value: unknown; source: string; label: string; unit: string }>;
  passed_count: number;
  failed_count: number;
  unresolved_count: number;
  recommended_amount: number | null;
  notes: string | null;
  created_at: string;
  run_by: string;
  disclaimer: string;
}

export interface Notification {
  id: string;
  title: string;
  message: string;
  category: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface LoanProduct {
  id: string;
  code: string;
  name: string;
  description: string | null;
  min_amount: number;
  max_amount: number;
  interest_rate: number;
  max_tenure_months: number;
  moratorium_months: number;
  collateral_threshold: number | null;
  study_location: string;
  is_active?: boolean;
}

export interface Institution {
  id: string;
  name: string;
  university: string | null;
  city: string | null;
  country: string;
  category: string;
  is_recognized: boolean;
  courses: { id: string; name: string; level: string; duration_months: number }[];
}

export interface ManagerRow {
  id: string; employee_code: string; branch: string | null; max_active_assignments: number; can_record_decisions: boolean; is_available: boolean;
  user_id: string; full_name: string; email: string; is_active: boolean; active_assignments: number;
}

export interface LoanProductAdmin {
  id: string; code: string; name: string; description: string | null; min_amount: number; max_amount: number; interest_rate: number;
  max_tenure_months: number; moratorium_months: number; collateral_threshold: number | null; study_location: "domestic" | "abroad" | "any";
  is_active: boolean; created_at: string; updated_at: string;
}

export interface Payout {
  id: string;
  tranche_no: number;
  amount: number;
  payee: string;
  scheduled_date: string;
  status: "scheduled" | "released" | "cancelled";
  reference: string | null;
  paid_on: string | null;
  cancel_reason: string | null;
}

export interface Decision {
  id: string;
  decision: "SANCTIONED" | "REJECTED";
  sanctioned_amount: number | null;
  interest_rate: number | null;
  tenure_months: number | null;
  conditions: string | null;
  reason: string;
  decided_by: string;
  created_at: string;
  disbursements?: Payout[];
}

export interface Installment {
  number: number;
  due_date: string;
  payment: number;
  principal: number;
  interest: number;
  balance: number;
}

export interface RepaymentPlan {
  principal: number;
  interest_rate: number;
  tenure_months: number;
  monthly_payment: number;
  total_interest: number;
  total_payment: number;
  first_payment_date: string;
  last_payment_date: string;
  grace_months: number;
  starts_after_course: boolean;
  installments: Installment[];
}
