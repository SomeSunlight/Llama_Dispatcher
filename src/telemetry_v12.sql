-- S05 refinement: additive tables/columns; old v11 observations are unchanged.
CREATE TABLE IF NOT EXISTS backend_native_activity (
    id INTEGER PRIMARY KEY,
    endpoint TEXT NOT NULL,
    backend_kind TEXT NOT NULL,
    instance_id TEXT NOT NULL,
    server_epoch REAL,
    sequence INTEGER NOT NULL,
    native_request_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK(event_type IN ('queued','admitted','first_token','finished')),
    source_epoch REAL NOT NULL,
    source_at TEXT NOT NULL,
    outcome TEXT,
    first_scrape_id INTEGER NOT NULL REFERENCES backend_native_scrapes(id),
    UNIQUE(endpoint,backend_kind,instance_id,sequence)
);
CREATE INDEX IF NOT EXISTS idx_native_activity_request
ON backend_native_activity(endpoint,backend_kind,instance_id,native_request_id);
CREATE INDEX IF NOT EXISTS idx_native_scrape_instance_seq
ON backend_native_scrapes(instance_id,activity_last_seq);

-- An event is not a proxy request. Duplicate event types are ambiguous.
CREATE VIEW IF NOT EXISTS v_backend_native_lifecycle AS
WITH times AS (
    SELECT endpoint, backend_kind, instance_id, native_request_id,
           CASE WHEN COUNT(server_epoch)=COUNT(*) AND MIN(server_epoch)=MAX(server_epoch)
                THEN MIN(server_epoch) END AS server_epoch,
           CASE WHEN SUM(event_type='queued')=1 THEN MAX(CASE WHEN event_type='queued' THEN source_epoch END) END AS queued_epoch,
           CASE WHEN SUM(event_type='admitted')=1 THEN MAX(CASE WHEN event_type='admitted' THEN source_epoch END) END AS admitted_epoch,
           CASE WHEN SUM(event_type='first_token')=1 THEN MAX(CASE WHEN event_type='first_token' THEN source_epoch END) END AS first_token_epoch,
           CASE WHEN SUM(event_type='finished')=1 THEN MAX(CASE WHEN event_type='finished' THEN source_epoch END) END AS finished_epoch,
           CASE WHEN SUM(event_type='queued')=1 THEN MAX(CASE WHEN event_type='queued' THEN sequence END) END AS queued_seq,
           CASE WHEN SUM(event_type='admitted')=1 THEN MAX(CASE WHEN event_type='admitted' THEN sequence END) END AS admitted_seq,
           CASE WHEN SUM(event_type='first_token')=1 THEN MAX(CASE WHEN event_type='first_token' THEN sequence END) END AS first_token_seq,
           CASE WHEN SUM(event_type='finished')=1 THEN MAX(CASE WHEN event_type='finished' THEN sequence END) END AS finished_seq
    FROM backend_native_activity GROUP BY endpoint,backend_kind,instance_id,native_request_id
)
SELECT t.*, r.id AS native_history_row_id,
       CASE WHEN admitted_seq > queued_seq AND admitted_epoch >= queued_epoch THEN admitted_epoch-queued_epoch END AS queue_wait_s,
       CASE WHEN first_token_seq > admitted_seq AND first_token_epoch >= admitted_epoch THEN first_token_epoch-admitted_epoch END AS admission_to_first_token_s,
       CASE WHEN finished_seq > first_token_seq AND finished_epoch >= first_token_epoch THEN finished_epoch-first_token_epoch END AS first_token_to_finish_s,
       CASE WHEN finished_seq > queued_seq AND finished_epoch >= queued_epoch THEN finished_epoch-queued_epoch END AS queue_to_finish_s
FROM times t LEFT JOIN (
    SELECT r.*, b.backend_kind FROM backend_native_requests r
    JOIN backend_native_scrapes s ON s.id=r.first_scrape_id
    JOIN backend_sessions b ON b.session_id=s.session_id
) r ON r.backend_kind=t.backend_kind AND r.endpoint=t.endpoint AND r.server_epoch=t.server_epoch
AND r.native_request_id=t.native_request_id;

-- Only requests actually observed by this Dispatcher session, not engine slots.
CREATE INDEX IF NOT EXISTS idx_backend_request_interval
ON backend_request_provenance(session_id,request_started_monotonic,request_finished_monotonic);
CREATE VIEW IF NOT EXISTS v_dispatcher_request_intervals AS
SELECT p.id AS request_id, q.session_id, b.machine_id, b.backend_kind, b.endpoint AS engine_endpoint,
       p.target_model, p.client_model, p.client_id,
       q.request_started_at, q.request_finished_at,
       q.request_started_monotonic, q.request_finished_monotonic,
       CASE WHEN q.request_finished_monotonic >= q.request_started_monotonic
            THEN q.request_finished_monotonic-q.request_started_monotonic END AS observed_interval_s,
       CASE WHEN p.target_model IS NOT NULL AND q.request_finished_monotonic > q.request_started_monotonic THEN (
          SELECT COUNT(*) FROM backend_request_provenance other
          JOIN metrics_proxy_requests op ON op.id=other.request_id
          WHERE other.session_id=q.session_id AND other.request_id<>q.request_id
            AND op.target_model = p.target_model
            AND other.request_finished_monotonic>other.request_started_monotonic
            AND other.request_started_monotonic<q.request_finished_monotonic
            AND other.request_finished_monotonic>q.request_started_monotonic
       ) END AS overlapping_recorded_requests,
       p.prompt_tokens,p.completion_tokens,p.ttft,p.duration,q.outcome
FROM backend_request_provenance q JOIN metrics_proxy_requests p ON p.id=q.request_id
JOIN backend_sessions b ON b.session_id=q.session_id;

-- Adjacent observed counter values, not an instantaneous rate or sum of per-request rates.
CREATE VIEW IF NOT EXISTS v_backend_output_intervals AS
WITH observations AS (
    SELECT s.id AS scrape_id,b.endpoint,b.backend_kind,s.instance_id,s.source_at,m.value AS output_counter,
           LAG(s.source_at) OVER w AS previous_at,
           LAG(m.value) OVER w AS previous_counter
    FROM backend_metric_samples m
    JOIN backend_native_scrapes s ON s.id=m.native_scrape_id
    JOIN backend_sessions b ON b.session_id=s.session_id
    WHERE m.metric_name='rates.output_tokens_server_counter' AND s.instance_id IS NOT NULL
    WINDOW w AS (PARTITION BY b.endpoint,b.backend_kind,s.instance_id ORDER BY s.id)
), intervals AS (
    SELECT *, (julianday(source_at)-julianday(previous_at))*86400.0 AS interval_s
    FROM observations
)
SELECT *, CASE WHEN interval_s>0 AND output_counter>=previous_counter
               THEN (output_counter-previous_counter)/interval_s END AS aggregate_output_tok_s
FROM intervals;

-- Generic native facts, with an adapter extension instead of new engine-specific columns.
-- No client association or historical config attribution is implied.
CREATE VIEW IF NOT EXISTS v_backend_native_request_core AS
SELECT r.id AS observation_id,b.machine_id,b.backend_kind,r.endpoint,r.server_epoch,
       r.native_request_id,r.started_at,r.duration_s,r.first_engine_token_s,r.finish,
       r.prompt_tokens,r.prompt_total,r.prompt_read,r.reused,r.output_tokens,r.engine_generated,
       r.prompt_ms,r.decode_ms,r.decode_tok_s,r.engine_generation,
       r.native_extension_json,r.first_scrape_id,s.collected_at AS first_collected_at,
       s.endpoint_path AS source
FROM backend_native_requests r
JOIN backend_native_scrapes s ON s.id=r.first_scrape_id
JOIN backend_sessions b ON b.session_id=s.session_id;
