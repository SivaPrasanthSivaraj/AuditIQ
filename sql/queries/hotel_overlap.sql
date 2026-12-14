SELECT c.claim_id
FROM claims c
JOIN bills b ON b.claim_id = c.claim_id
JOIN LATERAL (
    SELECT s.status
    FROM claim_status_events s
    WHERE s.claim_id = c.claim_id
      AND s.effective_at <= %(as_of)s
    ORDER BY s.effective_at DESC, s.event_id DESC
    LIMIT 1
) latest ON TRUE
WHERE c.employee_id = %(employee_id)s
  AND c.category = 'HOTEL'
  AND c.claim_id <> %(claim_id)s
  AND latest.status IN ('APPROVED','REIMBURSED')
  AND (b.validated_extraction #>> '{category_details,check_in}')::date < %(check_out)s
  AND (b.validated_extraction #>> '{category_details,check_out}')::date > %(check_in)s
ORDER BY c.claim_id
LIMIT 20;

