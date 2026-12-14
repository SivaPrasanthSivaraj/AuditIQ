SELECT
    COALESCE(SUM(c.claimed_amount), 0.00)::numeric(12,2) AS prior_total,
    COALESCE(array_agg(c.claim_id ORDER BY c.claim_id)
        FILTER (WHERE c.claim_id IS NOT NULL), ARRAY[]::text[]) AS evidence_claim_ids
FROM claims c
JOIN LATERAL (
    SELECT s.status
    FROM claim_status_events s
    WHERE s.claim_id = c.claim_id
      AND s.effective_at <= %(as_of)s
    ORDER BY s.effective_at DESC, s.event_id DESC
    LIMIT 1
) latest ON TRUE
WHERE c.employee_id = %(employee_id)s
  AND c.expense_date = %(expense_date)s
  AND c.category = 'FOOD'
  AND c.submitted_at <= %(as_of)s
  AND c.claim_id <> %(claim_id)s
  AND latest.status IN ('APPROVED','REIMBURSED');

