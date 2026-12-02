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

INTERVAL = 60.0
TIMEOUT = 5.0
MAX_BYTES = 2 * 1024 * 1024
MAX_HISTORY = 500
MAX_DATABASE_BYTES = 512 * 1024 * 1024
PATHS = ("/metrics?requests=all", "/v1/status")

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
         "last_prompt": "tokens"}
CACHE_COUNTERS = {"parks": "count", "restores": "count", "evictions": "count",
                  "reused_tokens": "tokens", "prompt_tokens": "tokens"}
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


def samples(payload, metrics):
    """Yield (name,value,unit,method,source_at). Unknown within a reported group is NULL."""
    at = iso(payload.get("time")) if metrics else None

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
    else:
        yield from group("status", payload, STATUS, "periodic_native_state")
        yield from group("status.concurrency", payload.get("concurrency"),
                         {"serving": "count", "requested": "count"}, "periodic_native_state")
        # activity.requests includes active requests; not a completed counter.
        yield from group("status.activity", payload.get("activity"),
                         {"requests": "count", "in_flight": "count"}, "periodic_native_state")
        loaded = payload.get("loaded")
        yield "status.loaded", int(loaded) if type(loaded) is bool else None, "boolean", "periodic_native_state", None


class StorageLimit(Exception):
    """No implicit deletion: stop collection when the database reaches its budget."""


def record(db, session_id, endpoint, path, payload, outcome, status, duration_ms):
    """Atomic scrape + new native requests + S04 metric samples. No speculative join."""
    metrics = path.startswith("/metrics")
    collected = utc_now()
    payload = obj(payload)
    engine = obj(payload.get("engine")) if metrics else {}
    totals = obj(payload.get("totals"))
    server_epoch = epoch(totals.get("since") if metrics else payload.get("started"))
    epoch_source = ("totals.since" if metrics else "status.started") if server_epoch is not None else None
    source_at = iso(payload.get("time")) if metrics else None
    model = identifier(engine.get("model") if metrics else payload.get("model"))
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
                fields = list(REQUEST_FIELDS)
                columns = ",".join(fields)
                values = [number(item.get(k), REQUEST_FIELDS[k]) for k in fields]
                args = (endpoint, server_epoch, rid, scrape_id, iso(item.get("time")),
                        number(item.get("gen"), "count"), finish, *values)
                marks = ",".join("?" for _ in args)
                inserted += conn.execute(
                    f"""INSERT INTO backend_native_requests
                        (endpoint,server_epoch,native_request_id,first_scrape_id,started_at,
                         engine_generation,finish,{columns}) VALUES ({marks})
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
                 for name, value, unit, method, at in samples(payload, metrics))
            )
    return inserted


class NativeCollector:
    def __init__(self, db, session_id, endpoint, headers, *, transport=None,
                 interval=INTERVAL, timeout=TIMEOUT):
        self.db, self.session_id = db, session_id
        self.endpoint = validate_endpoint(endpoint)
        self.headers = {**headers, "accept": "application/json", "accept-encoding": "identity"}
        self.transport = transport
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
                        outcome = "http_error"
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
        due = {path: 0.0 for path in PATHS}
        failures = dict.fromkeys(PATHS, 0)
        previous = dict.fromkeys(PATHS)
        async with httpx.AsyncClient(transport=self.transport, trust_env=False,
                                     follow_redirects=False, timeout=self.timeout) as client:
            while not stop.is_set():
                now = time.monotonic()
                for path in PATHS:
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
                    failures[path] = 0 if outcome in ("ok", "partial") else min(failures[path] + 1, 5)
                    due[path] = time.monotonic() + min(3600, self.interval * 2**failures[path])
                if stop.is_set():
                    break
                try:
                    await asyncio.wait_for(stop.wait(), timeout=max(0.05, min(due.values()) - time.monotonic()))
                except TimeoutError:
                    pass
