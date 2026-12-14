SELECT r.claim_id
FROM accepted_bill_registry r
WHERE r.canonical_key = %(canonical_key)s
   OR (
       CAST(%(document_sha256)s AS text) IS NOT NULL
       AND r.document_sha256 = CAST(%(document_sha256)s AS char(64))
   )
ORDER BY r.accepted_at, r.claim_id
LIMIT 1;

