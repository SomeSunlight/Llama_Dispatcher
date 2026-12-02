-- S04 / schema v10. No historical backfill. A session is Dispatcher-side
-- observation/context, not proof of a physical engine process or its lifetime.
CREATE TABLE IF NOT EXISTS backend_sessions (
    session_id TEXT PRIMARY KEY,
    machine_id TEXT NOT NULL,
    backend_kind TEXT NOT NULL,
    ownership TEXT NOT NULL CHECK (ownership IN ('legacy_managed', 'attached')),
    dispatcher_platform TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    endpoint TEXT,
    legacy_run_id TEXT UNIQUE REFERENCES execution_runs(run_id),
    engine_run_id TEXT,
    engine_started_at TEXT,
    engine_version TEXT,
    config_artifact_sha256 TEXT,
    config_artifact_source TEXT,
    CHECK (ownership != 'attached' OR legacy_run_id IS NULL)
);

CREATE TABLE IF NOT EXISTS backend_lifecycle_events (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES backend_sessions(session_id),
    collected_at TEXT NOT NULL,
    source_at TEXT,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    process_id INTEGER,
    exit_code INTEGER
);
CREATE INDEX IF NOT EXISTS idx_backend_events_session ON backend_lifecycle_events(session_id, id);

-- An existing proxy row and its new provenance are committed atomically.
-- Prepared controls are not evidence that the engine received/applied them.
CREATE TABLE IF NOT EXISTS backend_request_provenance (
    request_id INTEGER PRIMARY KEY REFERENCES metrics_proxy_requests(id),
    session_id TEXT NOT NULL REFERENCES backend_sessions(session_id),
    received_at TEXT,
    policy_source TEXT,
    resolved_policy_json TEXT,
    upstream_status_code INTEGER,
    outcome TEXT,
    engine_observed_params_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_backend_request_session ON backend_request_provenance(session_id, request_id);

-- Identify how the existing model arguments were acquired. In legacy single
-- profile mode they are generated, not observed. Historical rows stay unknown.
CREATE TABLE IF NOT EXISTS backend_model_provenance (
    runtime_instance_id INTEGER PRIMARY KEY REFERENCES serve_model_instances(id),
    args_source TEXT NOT NULL CHECK (args_source IN ('generated', 'engine_log'))
);

-- Configuration evidence is stage-specific. Loaded attach policy is not
-- proof of declaration, generation or native interpretation.
CREATE TABLE IF NOT EXISTS backend_config_snapshots (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES backend_sessions(session_id),
    collected_at TEXT NOT NULL,
    source_at TEXT,
    stage TEXT NOT NULL CHECK (stage IN ('declared', 'generated', 'loaded', 'engine_observed')),
    source TEXT NOT NULL,
    artifact_sha256 TEXT,
    config_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_backend_config_session ON backend_config_snapshots(session_id, id);

-- S05 will provide actual native metric collection. Do not invent samples here.
CREATE TABLE IF NOT EXISTS backend_metric_samples (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES backend_sessions(session_id),
    collected_at TEXT NOT NULL,
    source_at TEXT,
    metric_name TEXT NOT NULL,
    value REAL,
    unit TEXT,
    source TEXT NOT NULL,
    method TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_backend_samples_session_time ON backend_metric_samples(session_id, collected_at);

CREATE VIEW IF NOT EXISTS v_engine_requests AS
SELECT p.id AS request_id, p.machine_id, p.timestamp AS recorded_at,
       q.received_at, q.session_id, s.backend_kind, s.ownership,
       s.dispatcher_platform, s.endpoint AS engine_endpoint,
       p.run_id AS legacy_run_id, s.engine_run_id, s.engine_started_at,
       s.engine_version, r.llama_version AS legacy_binary_version,
       p.client_id, p.client_model, p.resolved_profile, p.target_model,
       p.policy_mode, q.policy_source, q.resolved_policy_json,
       p.client_params_json, p.effective_params_json AS prepared_params_json,
       CASE WHEN q.upstream_status_code IS NOT NULL THEN p.effective_params_json END
           AS forwarded_params_json,
       q.engine_observed_params_json,
       p.parameter_changes_json, q.upstream_status_code, q.outcome,
       p.prompt_tokens, p.completion_tokens, p.ttft, p.duration, p.status_code,
       p.finish_reason, p.stream, p.endpoint AS request_endpoint
FROM metrics_proxy_requests p
LEFT JOIN backend_request_provenance q ON q.request_id = p.id
LEFT JOIN backend_sessions s ON s.session_id = q.session_id
LEFT JOIN execution_runs r ON r.run_id = p.run_id;

CREATE VIEW IF NOT EXISTS v_engine_sessions AS
SELECT s.*, r.tool_mode, r.ensemble_name, r.llama_version AS legacy_binary_version,
       r.llama_binary AS generated_binary, r.cli_command AS generated_command,
       r.startup_params AS generated_startup_params, r.preset_sha256 AS generated_preset_sha256
FROM backend_sessions s
LEFT JOIN execution_runs r ON r.run_id = s.legacy_run_id;

CREATE VIEW IF NOT EXISTS v_engine_model_config AS
SELECT i.id AS runtime_instance_id, i.run_id AS legacy_run_id,
       s.session_id, s.backend_kind, i.model_alias, i.loaded_at, i.unloaded_at,
       i.status, i.declared_params AS compiled_model_params,
       p.args_source,
       CASE WHEN p.args_source = 'generated' THEN i.effective_args END AS generated_args,
       CASE WHEN p.args_source = 'engine_log' THEN i.effective_args END AS engine_logged_args,
       i.effective_args AS legacy_effective_args
FROM serve_model_instances i
LEFT JOIN backend_model_provenance p ON p.runtime_instance_id = i.id
LEFT JOIN backend_sessions s ON s.legacy_run_id = i.run_id;

CREATE VIEW IF NOT EXISTS v_engine_lifecycle AS
SELECT e.id AS event_id, e.session_id, s.machine_id, s.backend_kind, s.ownership,
       s.legacy_run_id, e.collected_at, e.source_at, e.source, e.event_type,
       e.process_id, e.exit_code
FROM backend_lifecycle_events e JOIN backend_sessions s USING (session_id);

-- Historical run and native model inference views remain separate from proxy
-- requests: there is no reliable one-to-one join between these measurements.
CREATE VIEW IF NOT EXISTS v_engine_runs AS
SELECT r.run_id AS legacy_run_id, s.session_id, r.machine_id, r.timestamp,
       s.backend_kind, s.ownership, s.dispatcher_platform, s.endpoint,
       r.tool_mode, r.ensemble_name, r.llama_version AS legacy_binary_version,
       r.llama_binary AS generated_binary, r.cli_command AS generated_command,
       r.startup_params AS generated_startup_params, r.preset_sha256
FROM execution_runs r LEFT JOIN backend_sessions s ON s.legacy_run_id = r.run_id;

CREATE VIEW IF NOT EXISTS v_engine_inference_metrics AS
SELECT m.id AS measurement_id, m.run_id AS legacy_run_id, s.session_id,
       r.machine_id, s.backend_kind, m.timestamp, m.model_alias,
       m.runtime_instance_id, m.p_tokens AS prompt_tokens,
       m.g_tokens AS completion_tokens, m.i_speed AS ingest_tokens_per_second,
       m.g_speed AS generation_tokens_per_second, m.duration, m.child_port,
       m.slot_id, m.task_id
FROM metrics_serve m JOIN execution_runs r ON m.run_id = r.run_id
LEFT JOIN backend_sessions s ON s.legacy_run_id = m.run_id;

CREATE VIEW IF NOT EXISTS v_engine_configuration AS
SELECT c.id AS snapshot_id, s.session_id, s.machine_id, s.backend_kind, s.ownership,
       c.collected_at, c.source_at, c.stage, c.source, c.artifact_sha256, c.config_json
FROM backend_config_snapshots c JOIN backend_sessions s USING (session_id)
UNION ALL
SELECT NULL, s.session_id, s.machine_id, s.backend_kind, s.ownership,
       r.timestamp, NULL, 'generated', 'legacy_dispatcher_launch',
       r.preset_sha256, r.startup_params
FROM backend_sessions s JOIN execution_runs r ON r.run_id = s.legacy_run_id;
