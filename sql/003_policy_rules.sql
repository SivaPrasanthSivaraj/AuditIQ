-- Policy rule text for retrieval (RAG step). One row per (rule_id, policy version).
-- tsv is a generated column: title weighted A, body weighted B; the GIN index serves @@ queries.
CREATE TABLE IF NOT EXISTS policy_rules (
    rule_id text NOT NULL CHECK (rule_id ~ '^R[0-9]{2}$'),
    version text NOT NULL,
    title text NOT NULL,
    body text NOT NULL,
    categories text[] NOT NULL CHECK (cardinality(categories) > 0),
    tsv tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', title), 'A') || setweight(to_tsvector('english', body), 'B')
    ) STORED,
    PRIMARY KEY (rule_id, version)
);

CREATE INDEX IF NOT EXISTS idx_policy_rules_tsv ON policy_rules USING gin (tsv);
