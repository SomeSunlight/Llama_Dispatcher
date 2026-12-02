-- S05: additive native observation. Server epoch is not an engine-process ID.
CREATE TABLE IF NOT EXISTS backend_native_scrapes (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES backend_sessions(session_id),
    collected_at TEXT NOT NULL,
    endpoint_path TEXT NOT NULL,
    source_at TEXT,
    server_epoch REAL,
    epoch_source TEXT,
    observed_model TEXT,
    observed_version TEXT,
    engine_generation INTEGER,
    live_state TEXT,
    outcome TEXT NOT NULL,
    http_status INTEGER,
    duration_ms REAL NOT NULL,
    history_rows INTEGER,
    new_requests INTEGER,
    unidentified_requests INTEGER,
    history_kept INTEGER
);
CREATE INDEX IF NOT EXISTS idx_native_scrape_session ON backend_native_scrapes(session_id,id);

CREATE TABLE IF NOT EXISTS backend_native_requests (
    id INTEGER PRIMARY KEY,
    endpoint TEXT NOT NULL,
    server_epoch REAL NOT NULL,
    native_request_id TEXT NOT NULL,
    first_scrape_id INTEGER NOT NULL REFERENCES backend_native_scrapes(id),
    started_at TEXT,
    engine_generation INTEGER,
    finish TEXT,
    prompt_tokens INTEGER,
    prompt_total INTEGER,
    prompt_read INTEGER,
    reused INTEGER,
    output_tokens INTEGER,
    engine_generated INTEGER,
    duration_s REAL,
    first_engine_token_s REAL,
    prompt_ms REAL,
    decode_ms REAL,
    decode_tok_s REAL,
    hit_rate REAL,
    pcie_share REAL,
    drafts_offered INTEGER,
    drafts_accepted INTEGER,
    ram_blobs INTEGER,
    file_blobs INTEGER,
    file_mb REAL,
    UNIQUE(endpoint,server_epoch,native_request_id)
);

CREATE VIEW IF NOT EXISTS v_backend_native_requests AS
SELECT r.*, s.session_id AS first_observer_session_id,
       s.collected_at AS first_collected_at, s.endpoint_path AS source,
       s.observed_model AS model_at_scrape, s.observed_version AS version_at_scrape,
       s.engine_generation AS generation_at_scrape,
       NULL AS dispatcher_request_id, NULL AS client_id,
       r.hit_rate AS expert_vram_hit_fraction, r.pcie_share AS routed_pcie_fraction,
       CASE WHEN r.prompt_read IS NOT NULL AND r.prompt_ms > 0
            THEN 1000.0*r.prompt_read/r.prompt_ms END AS prompt_read_tok_s,
       CASE WHEN r.reused IS NOT NULL AND r.prompt_total > 0
            THEN 1.0*r.reused/r.prompt_total END AS reused_prompt_fraction,
       CASE WHEN r.drafts_accepted IS NOT NULL AND r.drafts_offered > 0
            THEN 1.0*r.drafts_accepted/r.drafts_offered END AS draft_acceptance_fraction
FROM backend_native_requests r JOIN backend_native_scrapes s ON s.id=r.first_scrape_id;

CREATE VIEW IF NOT EXISTS v_backend_native_samples AS
SELECT m.*, s.endpoint_path, s.server_epoch, s.epoch_source,
       s.observed_model, s.observed_version, s.engine_generation,
       b.endpoint, b.backend_kind
FROM backend_metric_samples m
JOIN backend_native_scrapes s ON s.id=m.native_scrape_id
JOIN backend_sessions b ON b.session_id=m.session_id;

CREATE VIEW IF NOT EXISTS v_backend_native_scrapes AS
SELECT s.*, b.endpoint, b.backend_kind
FROM backend_native_scrapes s JOIN backend_sessions b ON b.session_id=s.session_id;
