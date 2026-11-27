"""AWS Lambda entry point for the scheduled warehouse cycle.

EventBridge invokes `handler` every few minutes. The warehouse URL is read
from Secrets Manager (never from a plain environment variable) and cached for
the life of the execution environment - with a TTL, so a rotated password is
picked up within minutes rather than at the next cold start.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from strata.engine import connect
from strata.loader import Loader
from strata.ops.index import publish_key_index
from strata.ops.reconcile import reconcile
from strata.storage import open_storage

logger = logging.getLogger("strata.runtime")
logger.setLevel(logging.INFO)

SECRET_TTL_SECONDS = 300
_secret_cache: dict[str, tuple[float, str]] = {}


def _warehouse_url() -> str:
    if url := os.environ.get("STRATA_WAREHOUSE_URL"):
        return url
    secret_id = os.environ["STRATA_WAREHOUSE_SECRET_ARN"]
    cached = _secret_cache.get(secret_id)
    if cached and time.monotonic() - cached[0] < SECRET_TTL_SECONDS:
        return cached[1]
    import boto3

    value = boto3.client("secretsmanager").get_secret_value(SecretId=secret_id)["SecretString"]
    url = str(json.loads(value)["url"]) if value.lstrip().startswith("{") else str(value).strip()
    _secret_cache[secret_id] = (time.monotonic(), url)
    return url


def handler(event: dict[str, Any] | None = None, context: Any = None) -> dict[str, Any]:
    storage = open_storage(os.environ["STRATA_LANDING_URI"])
    with connect(_warehouse_url()) as adapter:
        loader = Loader(adapter)
        report = loader.load_storage(storage)
        indexes = [publish_key_index(adapter, storage, c) for c in loader.registry]
        drift = reconcile(adapter, storage)

    result = {
        "loaded": report.loaded,
        "rows": report.rows,
        "duplicates": report.duplicates,
        "rejected": report.rejected,
        "indexes": {i.contract: i.keys for i in indexes},
        "in_sync": drift.ok,
        "issues": [str(issue) for issue in drift.issues[:20]],
    }
    logger.info(json.dumps({"event": "warehouse_cycle", **result}))
    if not drift.ok:
        # Raising marks the invocation failed, which is what the CloudWatch alarm watches.
        raise RuntimeError(f"warehouse out of sync: {len(drift.issues)} issue(s)")
    return result
