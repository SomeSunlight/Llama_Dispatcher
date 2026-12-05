-- Read-only. Latest S08 receipt in this database (including after a reattach).
SELECT s.session_id, s.ownership, s.legacy_run_id, s.engine_run_id, s.engine_started_at,
       s.endpoint, c.source_at AS ready_at, json_extract(c.config_json,'$.plan_digest') AS plan_digest,
       json_extract(c.config_json,'$.process.pid') AS listener_pid,
       json_extract(c.config_json,'$.process.executable') AS observed_executable,
       json_extract(c.config_json,'$.ready_model') AS advertised_model
FROM v_engine_sessions s JOIN v_engine_configuration c USING(session_id)
WHERE c.source='aiw_process_receipt' ORDER BY c.snapshot_id DESC LIMIT 1;

SELECT client_id, client_model, resolved_profile, target_model, policy_mode, resolved_policy_json,
       client_params_json, forwarded_params_json, engine_observed_params_json, upstream_status_code, outcome
FROM v_engine_requests
WHERE session_id=(SELECT session_id FROM backend_config_snapshots WHERE source='aiw_process_receipt'
                  ORDER BY id DESC LIMIT 1)
ORDER BY request_id DESC LIMIT 40;

SELECT source, source_at, config_json FROM v_engine_configuration
WHERE stage='engine_observed' AND session_id=(SELECT session_id FROM backend_config_snapshots
    WHERE source='aiw_process_receipt' ORDER BY id DESC LIMIT 1)
ORDER BY snapshot_id DESC LIMIT 6;

SELECT source, native_request_id, started_at, output_tokens, native_extension_json
FROM v_backend_native_request_core WHERE first_scrape_id IN (
  SELECT id FROM backend_native_scrapes WHERE session_id=(
    SELECT session_id FROM backend_config_snapshots WHERE source='aiw_process_receipt'
    ORDER BY id DESC LIMIT 1))
ORDER BY observation_id DESC LIMIT 12;
