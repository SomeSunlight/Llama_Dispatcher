"""Small typed JSON extension contract. Adapters supply explicit field rules."""
from __future__ import annotations

import json
import math
import re

MAX_EXTENSION_BYTES = 8192


def scalar(value, rule):
    """Only bounded scalar types; a tuple is an explicit text enum."""
    if isinstance(rule, tuple):
        return value if isinstance(value, str) and value in rule else None
    if rule == "boolean":
        return value if type(value) is bool else None
    if rule == "label":
        return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.() +@-]{1,120}", value) else None
    if rule == "identifier":
        return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.+-]{1,180}", value) else None
    if rule == "decimal_fraction":
        if isinstance(value, str) and re.fullmatch(r"(?:0(?:\.\d{1,8})?|1(?:\.0{1,8})?)", value):
            value = float(value)
        rule = "fraction"
    if type(value) not in (int, float):
        return None
    try:
        if not math.isfinite(value) or not 0 <= value < 2**63 - 1024:
            return None
    except OverflowError:
        return None
    if rule == "count":
        return int(value) if value == int(value) else None
    if rule == "fraction":
        return value if value <= 1 else None
    if rule == "number":
        return value
    return None


def fields(data, rules):
    """Missing keys and explicit invalid/null values are kept distinct."""
    if not isinstance(data, dict):
        return {}
    return {k: scalar(data[k], rule) for k, rule in rules.items() if k in data}


def extension(kind, values, rules, *, version=1):
    """Engine-specific, validated, versioned scalar extension; no raw payload."""
    if not isinstance(kind, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", kind):
        raise ValueError("Invalid backend kind")
    if type(version) is not int or not 1 <= version <= 1000:
        raise ValueError("Invalid adapter schema version")
    result = {"backend_kind": kind, "schema_version": version, "values": fields(values, rules)}
    encode(result)
    return result


def encode(value):
    result = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    if len(result.encode("utf-8")) > MAX_EXTENSION_BYTES:
        raise ValueError("Native extension exceeds budget")
    return result
