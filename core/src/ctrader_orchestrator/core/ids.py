from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass
from typing import Any, Mapping


def canonical_json(value: Any) -> str:
    """
    Deterministic JSON for hashing IDs.

    Decision: stable IDs are derived from canonical JSON, so we sort keys and use compact separators.
    """

    def _normalize(v: Any) -> Any:
        if is_dataclass(v):
            return _normalize(asdict(v))
        if isinstance(v, Mapping):
            return {str(k): _normalize(v[k]) for k in sorted(v.keys(), key=lambda x: str(x))}
        if isinstance(v, (list, tuple)):
            return [_normalize(x) for x in v]
        return v

    normalized = _normalize(value)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def stable_hash(value: Any, *, n: int) -> str:
    digest = hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
    return digest[:n]


def params_id(params_json: Mapping[str, Any]) -> str:
    return stable_hash(params_json, n=12)


def scenario_id(scenario_json: Mapping[str, Any]) -> str:
    return stable_hash(scenario_json, n=12)


def build_id(build_fingerprint: Mapping[str, Any]) -> str:
    # build_fingerprint should include toolchain versions + build config + source revision marker/path.
    return stable_hash(build_fingerprint, n=12)


def job_id(build_id_: str, params_id_: str, scenario_id_: str) -> str:
    return stable_hash(
        {"build_id": build_id_, "params_id": params_id_, "scenario_id": scenario_id_},
        n=16,
    )


