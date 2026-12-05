"""S05: bounded, opt-in Strata JSON observation; no process or request ownership."""
from __future__ import annotations

import asyncio
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import math
import re
import sqlite3
import time
from urllib.parse import urlsplit

import httpx

from telemetry_contract import encode, extension, fields

INTERVAL = 60.0
TIMEOUT = 5.0
MAX_BYTES = 2 * 1024 * 1024
MAX_HISTORY = 500
MAX_DATABASE_BYTES = 512 * 1024 * 1024
METRICS = "/metrics?requests=all"
TELEMETRY = "/v1/telemetry"
STATUS_PATH = "/v1/status"
PATHS = (METRICS, TELEMETRY, STATUS_PATH)

# Explicit numeric allowlists. No payloads, arbitrary labels, config, log text,
# URLs or dynamic keys from the server are stored.
REQUEST_FIELDS = {
    "prompt_tokens": "tokens", "prompt_total": "tokens", "prompt_read": "tokens",
    "reused": "tokens", "output_tokens": "tokens", "engine_generated": "tokens",
    "duration_s": "s", "first_engine_token_s": "s", "prompt_ms": "ms",
    "decode_ms": "ms", "decode_tok_s": "tokens/s", "hit_rate": "fraction",
    "pcie_share": "fraction", "drafts_offered": "tokens", "drafts_accepted": "tokens",
    "ram_blobs": "count", "file_blobs": "count", "file_mb": "native_MB",
}
TOTALS = {
    "requests": "count", "prompt_tokens": "tokens", "reused": "tokens",
    "output_tokens": "tokens", "prompt_ms": "ms", "decode_ms": "ms",
    "drafts_offered": "tokens", "drafts_accepted": "tokens",
    "tool_calls_from_reasoning": "count", "stray_think_closers": "count",
    "tool_args_repaired": "count", "tool_calls_unread": "count",
}
LIVE = {
    "queued": "count", "prompt_tokens": "tokens", "prompt_read": "tokens",
    "prompt_total": "tokens", "generated": "tokens", "max_tokens": "tokens",
    "elapsed_s": "s", "tok_s": "tokens/s", "tok_s_mean": "tokens/s",
    "prefill_tok_s_mean": "tokens/s", "reused": "tokens", "tok_s_window_s": "s",
    "parallel": "count", "running": "count", "outside_slots": "count",
    "waiting": "count", "admitting": "count",
}
CACHE = {"budget_mib": "MiB", "slots": "count", "parked": "count",
         "requests": "count", "requests_reused": "count", "last_reused": "tokens",
         "last_prompt": "tokens", "bytes": "bytes"}
CACHE_COUNTERS = {"parks": "count", "restores": "count", "evictions": "count",
                  "reused_tokens": "tokens", "prompt_tokens": "tokens", "refused_total": "count"}
GPU = {"util": "percent", "mem_used": "bytes", "mem_total": "bytes",
       "temp": "degC", "power": "W", "power_limit": "W",
       "pcie_gen": "generation", "pcie_gen_max": "generation",
       "pcie_width": "lanes", "pcie_width_max": "lanes",
       "pcie_rx_mb": "MiB/s", "pcie_tx_mb": "MiB/s"}
HARDWARE = {"cpu": "percent", "ram_used": "bytes", "ram_total": "bytes",
            **{"gpu_" + k: v for k, v in GPU.items()}}
ENGINE = {"max_context": "tokens", "conversation_cache_mib": "MiB",
          "conversation_cache_slots": "count", "expert_slots": "count", "vram_free_mib": "MiB"}
STATUS = {"uptime_s": "s", "cache_max_tokens": "tokens"}
REQUEST_EXTENSION = {"projection": "boolean", "reasoning_recoveries": "count",
                     "reasoning_repeat_coverage": "fraction",
                     "hit_rate": "fraction", "pcie_share": "fraction",
                     "drafts_offered": "count", "drafts_accepted": "count",
                     "ram_blobs": "count", "file_blobs": "count", "file_mb": "number"}
CONFIG_COMMON = {"model": "identifier", "version": "identifier", "max_context": "count",
                 "context": "count", "kv": ("int8", "int4", "fp16", "bf16", "fp32", "q8", "q4", "k8v4"),
                 "kv_resident": "count"}
CONFIG_NATIVE = {"experts": "count", "expert_slots": "count", "expert_cache_mib": "count",
                 "expert_slots_primary": "count", "expert_cache_primary_mib": "count",
                 "spec": "count", "mtp_max": "count", "lookup": "count",
                 "drafting": ("mtp", "dflash2", "none", "dspark", "auto"),
                 "pcie_frac": "decimal_fraction", "spec_min_p": "decimal_fraction",
                 "conversation_cache_mib": "count", "conversation_cache_slots": "count",
                 "conversation_cache_min_free_mib": "count", "conversation_cache_min_tokens": "count",
                 "prefill_cap": "count", "prefill_stages": "count", "prefill_pipe": "count",
                 "arena_mib": "count", "pool_workers": "count", "vram_elastic": "count"}
HARDWARE_INVENTORY = {"gpu_name": "label", "cpu_name": "label", "gpu_count": "count",
                      "cores": "count", "threads": "count"}
WORK = {"slots_requested": "count", "slots_effective": "count", "active": "count",
        "occupied_slots": "count", "queued": "count", "waiting": "count",
        "outside_slots": "count", "admission_reserved": "count", "admission_rejected": "count",
        "oldest_queue_s": "s", "queue_timeouts": "count", "client_disconnect_cancels": "count",
        "requests_omitted": "count"}
RATE = {"answer_tok_s": "tokens/s", "answer_window_s": "s", "prefill_tok_s": "tokens/s",
        "output_tokens_server_counter": "tokens"}
EVENT_KINDS = ("queued", "admitted", "first_token", "finished")
FINISHES = ("stop", "length", "cancel", "error", "tool_calls", "timeout", "end_turn", "disconnect")

INTEGER_UNITS = {"count", "tokens", "bytes", "generation", "lanes"}


def obj(value):
    return value if isinstance(value, dict) else {}


def number(value, unit=None):
    if type(value) not in (int, float):
        return None
    try:
        if not math.isfinite(value) or value < 0 or value > 2**63 - 1024:
            return None
    except OverflowError:
        return None
    if unit in INTEGER_UNITS and value != int(value):
        return None
    if unit == "fraction" and value > 1 or unit == "percent" and value > 100:
        return None
    return int(value) if unit in INTEGER_UNITS else value


def epoch(value):
    value = number(value)
    if value is None or not 0 < value < 253402300799:
        return None
    return float(value)


def iso(value):
    value = epoch(value)
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=value)).isoformat() if value is not None else None


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def identifier(value):
    # Server-declared model/version only; no arbitrary free text.
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:/+@ -]{1,180}", value) else None


def native_id(value):
    # Current upstream emits uuid4().hex[:12]. No timestamp/hash fallback.
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{12,32}", value) else None


def validate_endpoint(endpoint):
    u = urlsplit(endpoint)
    if (u.scheme not in ("http", "https") or not u.hostname or not u.port
            or u.username is not None or u.password is not None or u.query or u.fragment
            or u.path not in ("", "/")
            or (u.scheme == "http" and u.hostname not in ("127.0.0.1", "localhost", "::1"))):
        raise ValueError("Invalid native telemetry endpoint")
    return endpoint.rstrip("/")


def samples(payload, metrics, telemetry=False):
    """Yield (name,value,unit,method,source_at). Unknown within a reported group is NULL."""
    at = iso(payload.get("time" if metrics else "sampled_at")) if metrics or telemetry else None

    def group(prefix, data, fields, method, source_at=None):
        if not isinstance(data, dict):
            return
        for key, unit in fields.items():
            yield prefix + "." + key, number(data.get(key), unit), unit, method, source_at

    if metrics:
        yield from group("totals", payload.get("totals"), TOTALS, "cumulative_native_reported", at)
        yield from group("live", payload.get("live"), LIVE, "periodic_native_state", at)
        yield from group("engine", payload.get("engine"), ENGINE, "periodic_native_state", at)
        if isinstance(payload.get("engine"), dict):
            warning = obj(payload.get("engine")).get("commit_warning")
            # Upstream emits a warning string only on affected starts. Never store it.
            yield "engine.commit_warning_present", (1 if isinstance(warning, str) and warning else None), "boolean", "periodic_native_state", at
        slots = obj(payload.get("live")).get("slots")
        if isinstance(slots, list) and len(slots) <= 256 and all(isinstance(s, dict) and isinstance(s.get("state"), str) for s in slots):
            yield "live.slots_reported", len(slots), "count", "periodic_native_state", at
            yield "live.slots_non_idle", sum(s["state"] != "idle" for s in slots), "count", "derived_native_state", at
        cache = payload.get("conversation_cache")
        yield from group("conversation_cache", cache, CACHE, "periodic_native_state", at)
        yield from group("conversation_cache", cache, CACHE_COUNTERS, "cumulative_native_reported", at)
        # Hardware's cached sensor reading has no measurement timestamp in JSON.
        hardware = payload.get("hardware")
        yield from group("hardware", hardware, HARDWARE, "periodic_native_sensor")
        gpus = obj(hardware).get("gpus")
        if isinstance(gpus, list):
            seen = set()
            for card in gpus[:32]:
                idx = number(obj(card).get("index"), "count")
                if idx is None or idx >= 256 or idx in seen:
                    continue
                seen.add(idx)
                yield from group(f"hardware.gpus.{idx}", card, GPU, "periodic_native_sensor")
    elif telemetry:
        work = obj(payload.get("work"))
        yield from group("work", work, WORK, "periodic_native_state", at)
        rates = obj(payload.get("rates"))
        yield from group("rates", rates, {k: v for k, v in RATE.items()
                                         if k != "output_tokens_server_counter"},
                         "periodic_native_state", at)
        yield from group("rates", rates, {"output_tokens_server_counter": "tokens"},
                         "native_completed_plus_inflight", at)
        yield from group("model", payload.get("model"), {"context": "tokens"},
                         "periodic_native_state", at)
        loaded = obj(payload.get("model")).get("loaded")
        yield "model.loaded", int(loaded) if type(loaded) is bool else None, "boolean", "periodic_native_state", at
        slots = work.get("slots")
        effective = number(work.get("slots_effective"), "count")
        if (isinstance(slots, list) and effective is not None and 0 < effective <= 64
                and len(slots) == effective and all(isinstance(s, dict) for s in slots)
                and {number(s.get("slot"), "count") for s in slots} == set(range(effective))
                and all(s.get("state") in ("idle", "reading", "decoding") for s in slots)):
            for phase in ("reading", "decoding"):
                yield "work.slots_" + phase, sum(s["state"] == phase for s in slots), "count", "derived_native_state", at
        else:
            for phase in ("reading", "decoding"):
                yield "work.slots_" + phase, None, "count", "derived_native_state", at
    else:
        yield from group("status", payload, STATUS, "periodic_native_state")
        yield from group("status.concurrency", payload.get("concurrency"),
                         {"serving": "count", "requested": "count"}, "periodic_native_state")
        # activity.requests includes active requests; not a completed counter.
        yield from group("status.activity", payload.get("activity"),
                         {"requests": "count", "in_flight": "count"}, "periodic_native_state")
        loaded = payload.get("loaded")
        yield "status.loaded", int(loaded) if type(loaded) is bool else None, "boolean", "periodic_native_state", None


def observed_configuration(payload, path):
    if path == METRICS:
        engine = obj(payload.get("engine"))
        common = fields(engine, CONFIG_COMMON)
        native = extension("strata", engine, CONFIG_NATIVE)
        hardware = fields(payload.get("hardware_static"), HARDWARE_INVENTORY)
        if common or native["values"] or hardware:
            return {"schema_version": 1, "backend_kind": "strata", "common": common,
                    "native": native, "hardware": hardware}
    elif path == TELEMETRY:
        model, work = obj(payload.get("model")), obj(payload.get("work"))
        common = fields(model, {"id": "identifier", "context": "count"})
        if "id" in common:
            common["model"] = common.pop("id")
        common.update(fields(work, {"slots_requested": "count", "slots_effective": "count"}))
        if common:
            return {"schema_version": 1, "backend_kind": "strata", "common": common}
    return None


def config_revision(conn, session_id, endpoint, path, payload, collected, source_at):
    config = observed_configuration(payload, path)
    if config is None:
        return None
    serialized = encode(config)
    source = "strata:" + path
    previous = conn.execute(
        """SELECT c.id,c.config_json FROM backend_config_snapshots c
           JOIN backend_sessions b USING(session_id)
           WHERE b.endpoint=? AND b.backend_kind='strata'
             AND c.stage='engine_observed' AND c.source=?
           ORDER BY c.id DESC LIMIT 1""", (endpoint, source)).fetchone()
    if previous and previous[1] == serialized:
        return previous[0]
    return conn.execute(
        """INSERT INTO backend_config_snapshots
           (session_id,collected_at,source_at,stage,source,config_json)
           VALUES (?,?,?,'engine_observed',?,?)""",
        (session_id,collected,source_at,source,serialized)).lastrowid


def record_activity(conn, endpoint, instance, server_epoch, scrape_id, payload):
    activity = obj(payload.get("activity"))
    events = activity.get("events")
    last = number(activity.get("last_seq"), "count")
    if instance is None or last is None or not isinstance(events, list) or len(events) > 32:
        return None, None, None
    sequences = [number(obj(item).get("seq"), "count") for item in events]
    if (any(seq is None or seq < 1 or seq > last for seq in sequences)
            or sequences != sorted(set(sequences))
            or (sequences and sequences[-1] != last)):
        return None, None, None
    previous = conn.execute(
        """SELECT MAX(s.activity_last_seq) FROM backend_native_scrapes s
           JOIN backend_sessions b USING(session_id)
           WHERE b.endpoint=? AND b.backend_kind='strata' AND s.instance_id=? AND s.id<>?""",
        (endpoint, instance, scrape_id)).fetchone()[0]
    first = sequences[0] if sequences else None
    # Initial coverage is not an observed gap. Unknown / malformed rings are not zero.
    gap = None if previous is None else max(0, (first if first is not None else last+1) - previous - 1)
    if previous is not None and last < previous:
        return None, None, None
    if sequences:
        start = max(first, previous + 1) if previous is not None else first
        internal_gap = max(0, last - start + 1) - sum(seq >= start for seq in sequences)
        gap = internal_gap if gap is None and internal_gap else (gap + internal_gap if gap is not None else None)
    for item, seq in zip(events, sequences):
        item = obj(item)
        rid, at = native_id(item.get("request_id")), epoch(item.get("at"))
        event = item.get("event")
        if rid is None or at is None or event not in EVENT_KINDS:
            if previous is None or seq > previous:
                gap = (gap or 0) + 1
            continue
        finish = item.get("outcome")
        finish = finish if finish in FINISHES and event == "finished" else None
        conn.execute(
            """INSERT INTO backend_native_activity
               (endpoint,backend_kind,instance_id,server_epoch,sequence,native_request_id,
                event_type,source_epoch,source_at,outcome,first_scrape_id)
               VALUES (?,'strata',?,?,?,?,?,?,?,?,?)
               ON CONFLICT(endpoint,backend_kind,instance_id,sequence) DO NOTHING""",
            (endpoint,instance,server_epoch,seq,rid,event,at,iso(at),finish,scrape_id))
    return first, last, gap


class StorageLimit(Exception):
    """No implicit deletion: stop collection when the database reaches its budget."""


def record(db, session_id, endpoint, path, payload, outcome, status, duration_ms):
    """Atomic scrape + new native requests + S04 metric samples. No speculative join."""
    metrics = path == METRICS
    telemetry = path == TELEMETRY
    collected = utc_now()
    payload = obj(payload)
    engine = obj(payload.get("engine")) if metrics else {}
    totals = obj(payload.get("totals"))
    server_epoch = epoch(totals.get("since") if metrics or telemetry else payload.get("started"))
    epoch_source = ("totals.since" if metrics or telemetry else "status.started") if server_epoch is not None else None
    source_at = iso(payload.get("time" if metrics else "sampled_at")) if metrics or telemetry else None
    instance = native_id(obj(payload.get("instance")).get("id")) if telemetry else None
    model = identifier(engine.get("model") if metrics else
                       obj(payload.get("model")).get("id") if telemetry else payload.get("model"))
    version = identifier(engine.get("version") if metrics else payload.get("engine"))
    gen = number(engine.get("gen"), "count")
    state = obj(payload.get("live")).get("state")
    state = state if isinstance(state, str) and state in ("idle", "reading", "generating", "unloaded") else None
    history = payload.get("requests") if metrics else None
    kept = number(payload.get("requests_kept"), "count") if metrics else None
    count = len(history) if isinstance(history, list) else None
    with closing(sqlite3.connect(db.db_path, timeout=2.0)) as conn, conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")
        pages = conn.execute("PRAGMA page_count").fetchone()[0]
        page_size = conn.execute("PRAGMA page_size").fetchone()[0]
        if pages * page_size >= MAX_DATABASE_BYTES:
            raise StorageLimit
        sid = conn.execute("SELECT endpoint, backend_kind FROM backend_sessions WHERE session_id=?",
                           (session_id,)).fetchone()
        if sid != (endpoint, "strata"):
            raise ValueError("Telemetry observation session mismatch")
        scrape_id = conn.execute(
            """INSERT INTO backend_native_scrapes
               (session_id,collected_at,endpoint_path,source_at,server_epoch,epoch_source,
                observed_model,observed_version,engine_generation,live_state,outcome,http_status,
                duration_ms,history_rows,history_kept)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (session_id, collected, path, source_at, server_epoch, epoch_source,
             model, version, gen, state, outcome, status, duration_ms, count, kept)
        ).lastrowid
        if outcome in ("ok", "partial"):
            revision = config_revision(conn, session_id, endpoint, path, payload, collected, source_at)
            if telemetry:
                quality = extension("strata", obj(payload.get("quality")), {
                    "request_correlation": ("reported", "unavailable"),
                    "batch_window_rows": ("reported", "unavailable"),
                    "per_device": ("measured", "unavailable"),
                })
                quality["instance"] = fields(payload.get("instance"), {
                    "boot_time": "number", "state": ("ready", "draining")})
                first, last, gap = record_activity(conn, endpoint, instance, server_epoch, scrape_id, payload)
                conn.execute("""UPDATE backend_native_scrapes
                    SET instance_id=?,native_extension_json=?,config_snapshot_id=?,
                        activity_first_seq=?,activity_last_seq=?,activity_gap=? WHERE id=?""",
                    (instance,encode(quality),revision,first,last,gap,scrape_id))
            elif revision is not None:
                conn.execute("UPDATE backend_native_scrapes SET config_snapshot_id=? WHERE id=?",
                             (revision,scrape_id))
        inserted = unidentified = 0
        if isinstance(history, list):
            unidentified = max(0, len(history) - MAX_HISTORY)
            for item in history[:MAX_HISTORY]:
                item = obj(item)
                rid = native_id(item.get("id"))
                if rid is None or server_epoch is None:
                    unidentified += 1
                    continue
                finish = item.get("finish")
                if not isinstance(finish, str) or finish not in (
                    "stop", "length", "cancel", "error", "tool_calls", "timeout", "end_turn", "disconnect"
                ):
                    finish = None
                request_keys = list(REQUEST_FIELDS)
                columns = ",".join(request_keys)
                values = [number(item.get(k), REQUEST_FIELDS[k]) for k in request_keys]
                args = (endpoint, server_epoch, rid, scrape_id, iso(item.get("time")),
                        number(item.get("gen"), "count"), finish, *values,
                        encode(extension("strata", item, REQUEST_EXTENSION)))
                marks = ",".join("?" for _ in args)
                inserted += conn.execute(
                    f"""INSERT INTO backend_native_requests
                        (endpoint,server_epoch,native_request_id,first_scrape_id,started_at,
                         engine_generation,finish,{columns},native_extension_json) VALUES ({marks})
                        ON CONFLICT(endpoint,server_epoch,native_request_id) DO NOTHING""", args
                ).rowcount
            conn.execute("UPDATE backend_native_scrapes SET new_requests=?,unidentified_requests=? WHERE id=?",
                         (inserted, unidentified, scrape_id))
        if outcome in ("ok", "partial"):
            conn.executemany(
                """INSERT INTO backend_metric_samples
                   (session_id,collected_at,source_at,metric_name,value,unit,source,method,native_scrape_id)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                ((session_id, collected, at, name, value, unit, "strata:" + path, method, scrape_id)
                 for name, value, unit, method, at in samples(payload, metrics, telemetry))
            )
    return inserted


class NativeCollector:
    def __init__(self, db, session_id, endpoint, headers, *, transport=None,
                 interval=INTERVAL, timeout=TIMEOUT, request_hooks=None):
        self.db, self.session_id = db, session_id
        self.endpoint = validate_endpoint(endpoint)
        self.headers = {**headers, "accept": "application/json", "accept-encoding": "identity"}
        self.transport = transport
        self.request_hooks = request_hooks
        if not math.isfinite(interval) or not 15 <= interval <= 3600:
            raise ValueError("Telemetry interval must be 15..3600 seconds")
        if not math.isfinite(timeout) or not 0 < timeout <= 15:
            raise ValueError("Telemetry timeout must be >0 and <=15 seconds")
        self.interval, self.timeout = interval, timeout

    async def poll(self, client, path):
        if path not in PATHS:
            raise ValueError("Unsupported telemetry route")
        payload, status, outcome = {}, None, "transport_error"
        start = time.monotonic()
        try:
            async with asyncio.timeout(self.timeout):
                async with client.stream("GET", self.endpoint + path, headers=self.headers) as response:
                    status = response.status_code
                    if status != 200:
                        outcome = "unsupported" if path == TELEMETRY and status == 404 else "http_error"
                    else:
                        raw = bytearray()
                        async for chunk in response.aiter_bytes(chunk_size=65536):
                            raw.extend(chunk)
                            if len(raw) > MAX_BYTES:
                                outcome = "oversized"
                                break
                        else:
                            value = json.loads(raw)
                            if not isinstance(value, dict):
                                outcome = "invalid_json"
                            else:
                                if path.startswith("/metrics"):
                                    meaningful = (isinstance(value.get("requests"), list) or any(
                                        isinstance(value.get(k), dict) for k in ("totals", "hardware", "live", "engine")))
                                    complete = (isinstance(value.get("requests"), list)
                                                and epoch(obj(value.get("totals")).get("since")) is not None
                                                and isinstance(value.get("hardware"), dict)
                                                and isinstance(value.get("live"), dict)
                                                and isinstance(value.get("engine"), dict))
                                elif path == TELEMETRY:
                                    meaningful = (type(value.get("schema_version")) is int
                                                  and value["schema_version"] == 1
                                                  and value.get("source") == "server-v1"
                                                  and isinstance(value.get("work"), dict))
                                    complete = (meaningful and native_id(obj(value.get("instance")).get("id")) is not None
                                                and epoch(value.get("sampled_at")) is not None
                                                and epoch(obj(value.get("totals")).get("since")) is not None)
                                else:
                                    meaningful = value.get("service") == "strata"
                                    complete = meaningful and epoch(value.get("started")) is not None
                                if meaningful:
                                    payload = value
                                    outcome = "ok" if complete else "partial"
                                else:
                                    outcome = "invalid_schema"
        except (TimeoutError, httpx.TimeoutException):
            payload, outcome = {}, "timeout"
        except (ValueError, UnicodeError, RecursionError):
            payload, outcome = {}, "invalid_json"
        except httpx.HTTPError:
            payload, outcome = {}, "transport_error"
        elapsed = (time.monotonic() - start) * 1000
        # DB writes off the inference event loop. No response data in errors/logs.
        try:
            writer = asyncio.create_task(asyncio.to_thread(
                record, self.db, self.session_id, self.endpoint, path, payload, outcome, status, elapsed))
            try:
                inserted = await asyncio.shield(writer)
            except asyncio.CancelledError:
                # Finish the already-started atomic write before closing the observation session.
                try:
                    await writer
                except (sqlite3.Error, ValueError, OverflowError, OSError, StorageLimit):
                    pass
                raise
        except StorageLimit:
            return "storage_limit", 0
        except (sqlite3.Error, ValueError, OverflowError, OSError):
            return "storage_error", 0
        return outcome, inserted

    async def run(self, stop, *, report=None):
        """Sequential bounded scrapes; independent per-endpoint backoff; graceful stop."""
        due = {METRICS: 0.0, TELEMETRY: 0.0}
        failures = dict.fromkeys(PATHS, 0)
        previous = dict.fromkeys(PATHS)
        async with httpx.AsyncClient(transport=self.transport, trust_env=False,
                                     follow_redirects=False, timeout=self.timeout, event_hooks=self.request_hooks) as client:
            while not stop.is_set():
                now = time.monotonic()
                for path in tuple(due):
                    if stop.is_set():
                        break
                    if now < due[path]:
                        continue
                    outcome, inserted = await self.poll(client, path)
                    if report:
                        report(path, outcome, inserted)
                    elif outcome != previous[path] and (outcome != "ok" or previous[path] is not None):
                        print(f"[STRATA] Native telemetry {path}: {outcome}")
                    previous[path] = outcome
                    if outcome == "storage_limit":
                        return
                    if path == TELEMETRY and outcome == "unsupported":
                        del due[path]
                        due[STATUS_PATH] = 0.0
                        continue
                    failures[path] = 0 if outcome in ("ok", "partial") else min(failures[path] + 1, 5)
                    due[path] = time.monotonic() + min(3600, self.interval * 2**failures[path])
                if stop.is_set():
                    break
                try:
                    await asyncio.wait_for(stop.wait(), timeout=max(0.05, min(due.values()) - time.monotonic()))
                except TimeoutError:
                    pass
