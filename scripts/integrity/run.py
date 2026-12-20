"""Opt-in synthetic inference probe (#41); independent of the Dispatcher runtime."""
from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib import error, request

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from s03_live_smoke import loopback_url  # reuse existing endpoint restriction

REVERSE = ("Reverse the characters inside each space-separated word, preserving word "
           "order and spaces. Return only the result, no quotation marks or explanation.\n")
ALLOWED_PARAMS = {"temperature", "seed", "max_tokens", "top_k", "top_p", "min_p",
                  "repeat_penalty", "reasoning_effort", "reasoning_budget_tokens",
                  "presence_penalty", "frequency_penalty", "cache_prompt", "experimental_speed_projection"}


def js(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def reverse(value):
    return " ".join(word[::-1] for word in value.split(" "))


def script_counts(value):
    names = ("LATIN", "CYRILLIC", "GREEK", "ARABIC", "HEBREW", "HIRAGANA",
             "KATAKANA", "HANGUL", "CJK", "DEVANAGARI")
    return Counter(next((name for name in names if name in unicodedata.name(c, "")),
                        "OTHER") for c in value if c.isalpha())


def strict_object(value):
    def unique(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = item
        return result
    return json.loads(value, object_pairs_hook=unique)


def compile_cases(config, config_dir=HERE, long=False, diagnostic=False):
    cases = []
    items = list(config["cases"])
    if long or diagnostic:
        settings = config["diagnostic" if diagnostic else "long"]
        for original in config["cases"]:
            item = dict(original)
            kind = item["kind"]
            item["id"] = "long-" + item["id"]
            if kind == "copy":
                item["input"] = "\n".join(
                    f"{i:04d} [{i * (-1 if i % 2 else 1):+d}] {item['input']}"
                    for i in range(1, settings["copy_lines"] + 1))
            elif kind == "reverse":
                item["input"] = " ".join(
                    f"{i:04d} {item['input']}" for i in range(1, settings["reverse_groups"] + 1))
            elif kind == "prose":
                item["words"] = settings["prose_words"]
            elif kind == "retrieval":
                for length in settings["retrieval_lines"]:
                    items.append({**item, "id": f"{item['id']}-{length}", "lines": length})
                continue
            else:
                continue
            items.append(item)
    for item in items:
        case = dict(item)
        kind = case["kind"]
        value = case.get("input")
        if kind == "copy":
            prompt = "Copy exactly, preserving whitespace and punctuation. Return only the text, no code fence.\n" + value
            expected = value
        elif kind == "reverse":
            prompt, expected = REVERSE + value, reverse(value)
        elif kind == "mapping":
            expected = case["values"]
            if not isinstance(expected, dict) or not all(isinstance(v, str) for v in expected.values()):
                raise ValueError("mapping values must be quoted strings")
            value = "\n".join(f"{k}: {v} V" for k, v in expected.items())
            prompt = ("Extract the ID-to-value associations as a JSON object. Preserve signs, digits "
                      "and decimal places as strings; omit units. No markdown.\n" + value)
        elif kind == "retrieval":
            expected = case["value"]
            lines = [f"Unrelated entry {i:05d}: reference {i+10000}." for i in range(case["lines"])]
            lines.insert(len(lines)//2, f"Target identifier: {expected}")
            lines.append("Other identifier: K41-62815093")
            value = "\n".join(lines)
            prompt = "Return only the exact Target identifier, not the Other identifier.\n" + value
        elif kind == "prose":
            expected = None
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("invalid explicit prose prompt")
                prompt = value
            else:
                prompt = value = (f"In {case['language']} only, write about {case.get('words', 80)} words explaining measurement "
                                  "uncertainty in physics. No foreign words or quotations.")
        else:
            raise ValueError(f"unknown case kind: {kind}")
        cases.append({**case, "input": value, "prompt": prompt, "expected": expected})
    if config.get("execute_fixture"):
        external = yaml.safe_load((config_dir / config["execute_fixture"]).read_text(encoding="utf-8"))
        source = external["source"]
        for row in external["cases"]:
            value = row["input"]
            cases.append(dict(id=f"execute-{row['language']}-{row['row']}", kind="execute",
                              input=value, expected=row["expected"],
                              source={**source, "language": row["language"], "row": row["row"]},
                              prompt="Join the separated characters into one word. Return only the word.\n"+value))
    if diagnostic:
        by_id = {case["id"]: case for case in cases}
        selected = config["diagnostic"]["cases"]
        if not isinstance(selected, list) or any(key not in by_id for key in selected):
            raise ValueError("unknown diagnostic case")
        cases = [by_id[key] for key in selected]
    if not cases or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("empty suite or duplicate case ID")
    return cases


def score(case, result):
    if "error" in result:
        return "request_error", {}
    if result.get("finish") == "length":
        return "truncated", {}
    if result.get("finish") != "stop":
        return "incomplete", {}
    actual = result["actual"]
    if not actual:
        return "empty", {}
    expected = case["expected"]
    allowed = (case["scripts"] if expected is None else
               script_counts(expected if isinstance(expected, str) else js(expected)))
    foreign = {k:v for k,v in script_counts(actual).items() if k not in allowed}
    if expected is None:
        return ("script_alert" if foreign else "unscored_prose"), foreign
    if isinstance(expected, dict):
        try:
            correct = strict_object(actual) == expected
        except ValueError:
            correct = False
    else:
        correct = actual == expected
    return ("pass" if correct else "mismatch"), foreign


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def exchange(base, route, token, body=None, timeout=15):
    # Disable proxies and redirects; never send credentials beyond loopback.
    headers = {"Accept": "text/event-stream" if body and body.get("stream") else "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = request.Request(base+route, data=js(body).encode("utf-8") if body is not None else None,
                          headers=headers)
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(8*1024*1024+1)
        if len(raw) > 8*1024*1024:
            raise ValueError("response too large")
        return raw.decode("utf-8", "strict")


def decode(raw, stream):
    answer, reasoning, finish, usage = "", "", None, None
    if not stream:
        obj = json.loads(raw)
        choice = obj["choices"][0]
        message = choice["message"]
        answer = message.get("content") or ""
        reasoning = message.get("reasoning_content") or ""
        finish, usage = choice.get("finish_reason"), obj.get("usage")
    else:
        done = False
        for block in re.split(r"\r?\n\r?\n", raw):
            parts = [line[5:].lstrip(" ") for line in block.splitlines() if line.startswith("data:")]
            if not parts:
                continue
            data = "\n".join(parts)
            if data == "[DONE]":
                done = True
                break
            obj = json.loads(data)
            if obj.get("error"):
                raise ValueError("SSE error")
            usage = obj.get("usage") or usage
            for choice in obj.get("choices", []):
                if choice.get("index", 0) == 0:
                    delta = choice.get("delta", {})
                    answer += delta.get("content") or ""
                    reasoning += delta.get("reasoning_content") or ""
                    finish = choice.get("finish_reason") or finish
        if not done:
            raise ValueError("missing SSE DONE")
    if not isinstance(answer, str) or not isinstance(reasoning, str):
        raise ValueError("non-text answer")
    return dict(actual=answer, reasoning=reasoning, finish=finish, usage=usage)


def call(base, token, body, timeout):
    raw = None
    start = time.monotonic()
    try:
        raw = exchange(base, "/v1/chat/completions", token, body, timeout)
        result = decode(raw, body["stream"])
    except error.HTTPError as exc:
        result = {"error": f"HTTP {exc.code}"}
        exc.close()
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        result = {"error": type(exc).__name__}
    if raw is not None:
        result["raw"] = raw
    result["duration_s"] = round(time.monotonic()-start, 3)
    return result


def git_identity():
    def git(*args):
        try:
            return subprocess.check_output(["git", "-C", str(HERE), *args],
                                           stderr=subprocess.DEVNULL, text=True, timeout=3).strip()
        except (OSError, subprocess.SubprocessError):
            return None
    commit = git("rev-parse", "HEAD")
    status = git("status", "--porcelain")
    return {"commit": commit, "ref": git("symbolic-ref", "--quiet", "--short", "HEAD") or
            ("detached" if commit else None), "dirty": bool(status) if status is not None else None}


def console_color_enabled():
    if "NO_COLOR" in os.environ or not sys.stdout.isatty() or os.getenv("TERM") == "dumb":
        return False
    if os.name != "nt":
        return True
    # Enable virtual terminal processing on a real Windows console.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetConsoleMode.restype = wintypes.BOOL
    kernel.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.SetConsoleMode.restype = wintypes.BOOL
    handle = kernel.GetStdHandle(wintypes.DWORD(-11))
    mode = wintypes.DWORD()
    return bool(kernel.GetConsoleMode(handle, ctypes.byref(mode)) and
                kernel.SetConsoleMode(handle, mode.value | 4))


def console_outcome(text, outcome, color):
    if color and outcome not in {"pass", "unscored_prose", "skipped_stage"}:
        return "\x1b[31;1m" + text + "\x1b[0m"
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", default="dispatcher")
    parser.add_argument("--config", type=Path, default=HERE/"suite.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="One repetition, nonstream only")
    mode.add_argument("--diagnostic", action="store_true", help="Bounded troubleshooting profile")
    mode.add_argument("--long", action="store_true", help="Sustained workload with long inputs and outputs")
    parser.add_argument("--repeat", type=int, help="Override repetition count")
    parser.add_argument("--stop-after", type=int, help="Stop after this many failed checks (0 = disabled)")
    parser.add_argument("--speed-projection", choices=("on", "off"),
                        help="Override experimental speed projection per request (direct Strata only)")
    parser.add_argument("--case", help="Only matching case IDs (substring)")
    parser.add_argument("--out", type=Path, default=Path(os.getenv("LOCALAPPDATA", str(Path.home())))/
                        "Llama_Dispatcher"/"integrity")
    parser.add_argument("--list", action="store_true", help="List configured cases without contacting engine")
    args = parser.parse_args(argv)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if config["schema_version"] != 1:
        parser.error("unsupported suite schema")
    cases = [c for c in compile_cases(config, args.config.resolve().parent, args.long, args.diagnostic) if not args.case or args.case in c["id"]]
    if not cases:
        parser.error("no selected cases")
    if args.list:
        print("\n".join(c["id"] for c in cases))
        return 0
    target = config["targets"][args.target]
    base = loopback_url(target["url"])
    params = {**config["sampling"], **target.get("sampling", {})}
    if args.speed_projection is not None:
        params["experimental_speed_projection"] = args.speed_projection == "on"
    if set(params)-ALLOWED_PARAMS:
        parser.error("unsupported sampling parameter")
    if "experimental_speed_projection" in params:
        if args.target != "strata":
            parser.error("speed projection override requires the direct strata target")
        if type(params["experimental_speed_projection"]) is not bool:
            parser.error("experimental_speed_projection must be a YAML boolean")
    profile = config["diagnostic"] if args.diagnostic else config["long"] if args.long else config
    if args.long or args.diagnostic:
        params["max_tokens"] = profile["max_tokens"]
    repeat = args.repeat if args.repeat is not None else (1 if args.quick else profile["repeat"])
    modes = [False] if args.quick else profile.get("stream", config["stream"])
    stop_after = args.stop_after if args.stop_after is not None else profile.get("stop_after", 0)
    if type(stop_after) is not int or stop_after < 0:
        parser.error("stop-after must be a nonnegative integer")
    timeout = config["timeout"]
    if not isinstance(repeat, int) or repeat < 1 or not modes or any(type(m) is not bool for m in modes) or timeout <= 0:
        parser.error("invalid run settings")
    token = None
    if target.get("token_env"):
        token = os.getenv(target["token_env"]) or getpass.getpass(f"Bearer for {target['token_env']}: ")
        if not token:
            parser.error("empty bearer")
    models = json.loads(exchange(base, "/v1/models", token))
    if target["model"] not in {m["id"] for m in models["data"]}:
        parser.error("model not advertised")
    def payload(prompt, stream):
        return {**params, "model": target["model"], "stream": stream,
                "messages": [{"role": "user", "content": prompt}]}
    preview = None
    if target.get("preview"):
        obj = json.loads(exchange(base, "/debug/preview", token, payload("Synthetic preview", False)))
        forward = obj["forwarded_body"]
        preview = {"policy": obj.get("policy_mode"), "model": obj.get("forwarded_model"),
                   "parameters": {k:v for k,v in forward.items() if k in ALLOWED_PARAMS}}
    folder = args.out / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+"-"+
                         re.sub(r"[^A-Za-z0-9_-]", "_", args.target))
    folder.mkdir(parents=True)
    manifest = {"git": git_identity(), "target": args.target, "url": base, "model": target["model"],
                "requested_parameters": params, "dispatcher_preview": preview, "repeat": repeat,
                "stream": modes, "long": args.long, "diagnostic": args.diagnostic, "stop_after": stop_after,
                "deterministic_env_requested_in_client": os.getenv("STRATA_DETERMINISTIC"), "fixture_sha256": hashlib.sha256(js(cases).encode()).hexdigest(),
                "cases": cases, "engine_effective_settings": None}
    (folder/"manifest.json").write_text(js(manifest), encoding="utf-8")
    counts, groups, tokens = Counter(), Counter(), Counter()
    planned = repeat * len(modes) * sum(2 if c["kind"] == "reverse" else 1 for c in cases)
    started = time.monotonic()
    color = console_color_enabled()
    interrupted = False
    stopped = False
    print(f"Plan: up to {planned} requests; stop after {stop_after or 'unlimited'} failed checks.", flush=True)
    print(f"Reports: {folder}", flush=True)
    if "experimental_speed_projection" in params:
        print("Speed projection requested:", "ON" if params["experimental_speed_projection"] else "OFF",
              "(per request; effective engine setting not independently verified)", flush=True)
    def failures():
        return sum(v for k,v in counts.items() if k not in {"pass", "unscored_prose", "skipped_stage"})
    fields = ["id", "repeat", "stream", "stage", "outcome", "input", "expected",
              "actual", "unexpected_scripts", "roundtrip_pass", "error"]
    def one(case, stage, repetition, stream):
        print(f"[{sum(counts.values())+1}/{planned}] {case['id']} repeat={repetition} "
              f"stream={stream} stage={stage} ...", flush=True)
        result = call(base, token, payload(case["prompt"], stream), timeout)
        outcome, foreign = score(case, result)
        return {**case, **result, "stage": stage, "repeat": repetition, "stream": stream,
                "outcome": outcome, "unexpected_scripts": foreign}
    with (folder/"results.jsonl").open("w", encoding="utf-8") as log, \
         (folder/"summary.csv").open("w", encoding="utf-8-sig", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        def record(row):
            log.write(js(row)+"\n")
            log.flush()
            csv_row = dict(row)
            for key in ("expected", "unexpected_scripts"):
                if not isinstance(csv_row.get(key), str):
                    csv_row[key] = js(csv_row.get(key))
            # Excel-safe CSV cells; JSONL retains original values verbatim.
            for key, value in csv_row.items():
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                    csv_row[key] = "'"+value
            writer.writerow(csv_row)
            table.flush()
            usage = row.get("usage") or {}
            if isinstance(usage, dict):
                for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    if type(usage.get(field)) is int and usage[field] >= 0:
                        tokens[field] += usage[field]
                        tokens[field + "_reported_requests"] += 1
            if "duration_s" in row:
                tokens["requests"] += 1
            counts[row["outcome"]] += 1
            groups[(row["id"], row["stream"], row["stage"], row["outcome"])] += 1
            message = (f"  {row['outcome']} | {row.get('duration_s', 0):.1f}s | "
                       f"elapsed {time.monotonic()-started:.0f}s | failed checks {failures()}")
            print(console_outcome(message, row["outcome"], color), flush=True)
        try:
            for repetition in range(1, repeat+1):
                if stopped:
                    break
                for stream in modes:
                    if stopped:
                        break
                    for case in cases:
                        first = one(case, 1, repetition, stream)
                        record(first)
                        if case["kind"] == "reverse":
                            if first.get("actual") and first["outcome"] in {"pass", "mismatch"}:
                                second = one({**case, "input": first["actual"], "prompt": REVERSE+first["actual"],
                                              "expected": case["input"]}, 2, repetition, stream)
                                second["roundtrip_pass"] = first["outcome"] == second["outcome"] == "pass"
                                second["local_inverse_expected"] = reverse(first["actual"])
                            else:
                                second = {**case, "stage": 2, "repeat": repetition, "stream": stream,
                                          "outcome": "skipped_stage", "roundtrip_pass": False}
                            record(second)
                        if stop_after and failures() >= stop_after:
                            stopped = sum(counts.values()) < planned
                            if stopped:
                                break
        except KeyboardInterrupt:
            interrupted = True
            print("\nInterrupted by operator; preserving completed results.", flush=True)
    summary = {"counts": dict(counts), "observed_token_usage": dict(tokens),
               "status": "interrupted" if interrupted else "failure_limit" if stopped else "completed",
               "planned_checks": planned, "completed_checks": sum(counts.values()),
               "elapsed_s": round(time.monotonic()-started, 3), "by_case": [
        dict(id=k[0], stream=k[1], stage=k[2], outcome=k[3], count=v)
        for k,v in sorted(groups.items())]}
    (folder/"summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(js({"counts": dict(counts), "observed_token_usage": dict(tokens)}), flush=True)
    print(folder)
    return 130 if interrupted else int(any(k not in {"pass", "unscored_prose"} for k in counts))


if __name__ == "__main__":
    raise SystemExit(main())
