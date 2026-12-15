CREATE INDEX IF NOT EXISTS idx_claims_employee_date_category
    ON claims (employee_id, expense_date, category);

CREATE INDEX IF NOT EXISTS idx_status_latest
    ON claim_status_events (claim_id, effective_at DESC, event_id DESC);

CREATE INDEX IF NOT EXISTS idx_approvals_scope
    ON trusted_approvals (employee_id, trip_id, approval_type, approved_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_claim_created
    ON audit_records (claim_id, created_at DESC);


