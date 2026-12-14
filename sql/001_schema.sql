CREATE TABLE IF NOT EXISTS employees (
    employee_id text PRIMARY KEY,
    employee_name text NOT NULL,
    grade text NOT NULL CHECK (grade IN ('G1','G2','G3')),
    base_city text NOT NULL,
    manager_id text NULL REFERENCES employees(employee_id) DEFERRABLE INITIALLY DEFERRED,
    CHECK (manager_id IS NULL OR manager_id <> employee_id)
);

CREATE TABLE IF NOT EXISTS trips (
    trip_id text PRIMARY KEY,
    employee_id text NOT NULL REFERENCES employees(employee_id),
    trip_kind text NOT NULL CHECK (trip_kind IN ('BUSINESS_TRIP','LOCAL')),
    origin text NOT NULL,
    destination text NOT NULL,
    travel_start date NOT NULL,
    travel_end date NOT NULL,
    business_purpose text NOT NULL,
    approval_status text NOT NULL CHECK (approval_status IN ('APPROVED','PENDING','DENIED')),
    approved_at timestamptz NULL,
    CHECK (travel_end >= travel_start),
    CHECK (approval_status <> 'APPROVED' OR approved_at IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS trip_participants (
    trip_id text NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
    employee_id text NOT NULL REFERENCES employees(employee_id),
    PRIMARY KEY (trip_id, employee_id)
);

CREATE TABLE IF NOT EXISTS vendors (
    vendor_id text PRIMARY KEY,
    vendor_name text NOT NULL,
    city text NOT NULL,
    category text NOT NULL CHECK (category IN ('FOOD','CAB','HOTEL','TRAIN')),
    test_gstin text NULL
);

CREATE TABLE IF NOT EXISTS claims (
    claim_id text PRIMARY KEY,
    employee_id text NOT NULL REFERENCES employees(employee_id),
    trip_id text NOT NULL REFERENCES trips(trip_id),
    vendor_id text NULL REFERENCES vendors(vendor_id),
    category text NOT NULL CHECK (category IN ('FOOD','CAB','HOTEL','TRAIN')),
    expense_date date NOT NULL,
    claimed_amount numeric(12,2) NOT NULL CHECK (claimed_amount > 0),
    submitted_at timestamptz NOT NULL,
    claim_form jsonb NOT NULL,
    policy_version text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (jsonb_typeof(claim_form) = 'object')
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_id text NOT NULL UNIQUE REFERENCES claims(claim_id) ON DELETE CASCADE,
    vendor_name text NULL,
    normalized_vendor text NOT NULL,
    invoice_number text NULL,
    normalized_invoice text NOT NULL,
    bill_date date NULL,
    amount numeric(12,2) NULL CHECK (amount IS NULL OR amount > 0),
    category text NULL CHECK (category IS NULL OR category IN ('FOOD','CAB','HOTEL','TRAIN')),
    gstin text NULL,
    document_sha256 char(64) NULL,
    raw_extraction jsonb NOT NULL,
    validated_extraction jsonb NOT NULL,
    CHECK (jsonb_typeof(raw_extraction) = 'object'),
    CHECK (jsonb_typeof(validated_extraction) = 'object')
);

CREATE TABLE IF NOT EXISTS claim_status_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_id text NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    status text NOT NULL CHECK (status IN ('SUBMITTED','PENDING','NEEDS_MORE_INFO','REJECTED','APPROVED','REIMBURSED')),
    effective_at timestamptz NOT NULL,
    amount numeric(12,2) NOT NULL CHECK (amount > 0),
    source text NOT NULL DEFAULT 'SYSTEM'
);

CREATE TABLE IF NOT EXISTS trusted_approvals (
    approval_id text PRIMARY KEY,
    approval_type text NOT NULL,
    trip_id text NOT NULL REFERENCES trips(trip_id),
    employee_id text NOT NULL REFERENCES employees(employee_id),
    approved_by text NULL REFERENCES employees(employee_id),
    status text NOT NULL CHECK (status IN ('APPROVED','PENDING','DENIED')),
    approved_at timestamptz NOT NULL,
    approved_limit numeric(12,2) NULL CHECK (approved_limit IS NULL OR approved_limit > 0)
);

-- Only APPROVED/REIMBURSED claims are inserted here. This separate registry
-- provides a global cross-employee uniqueness constraint without allowing a
-- rejected or needs-info attempt to permanently consume the invoice key.
CREATE TABLE IF NOT EXISTS accepted_bill_registry (
    canonical_key char(64) PRIMARY KEY,
    claim_id text NOT NULL UNIQUE REFERENCES claims(claim_id) ON DELETE RESTRICT,
    document_sha256 char(64) NULL,
    accepted_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_id text NOT NULL UNIQUE REFERENCES claims(claim_id) ON DELETE CASCADE,
    decision text NOT NULL CHECK (decision IN ('APPROVE','REJECT','NEEDS_MORE_INFO')),
    primary_rule_id text NOT NULL CHECK (primary_rule_id ~ '^R(0[0-9]|1[0-5])$'),
    reason text NOT NULL,
    policy_version text NOT NULL,
    rule_results jsonb NOT NULL,
    missing_evidence jsonb NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (jsonb_typeof(rule_results) = 'array'),
    CHECK (jsonb_typeof(missing_evidence) = 'array')
);

CREATE TABLE IF NOT EXISTS audit_records (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    claim_id text NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    event_type text NOT NULL,
    policy_version text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (jsonb_typeof(payload) = 'object')
);

CREATE TABLE IF NOT EXISTS request_idempotency (
    idempotency_key text PRIMARY KEY,
    request_sha256 char(64) NOT NULL,
    claim_id text NOT NULL UNIQUE REFERENCES claims(claim_id),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);


