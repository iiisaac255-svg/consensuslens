"""Live data client.

Primary source: the public tao.com Data API (no API key, documented at
https://docs.tao.com/data/sdk/). Responses are normalised into a snapshot
dict and can be saved to disk; every report is then reproducible offline
from that snapshot, including the block height it was read at.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "https://api.tao.com"
USER_AGENT = "ConsensusLens/0.1 (+https://github.com/iiisaac255-svg/consensuslens)"


class ApiError(RuntimeError):
    pass


def _get(path, timeout=30, retries=3):
    url = BASE + path
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                    "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                wait = exc.headers.get("Retry-After")
                time.sleep(min(float(wait) if wait else 2 ** attempt, 30))
                last = exc
                continue
            raise ApiError(f"GET {path} -> HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise ApiError(f"GET {path} failed after {retries} attempts: {last}")


def fetch_snapshot(netuid):
    """Metagraph + emissions for one subnet, normalised to a snapshot."""
    meta = _get(f"/data/v1/subnets/{netuid}/metagraph")
    name = None
    try:
        latest = _get(f"/data/v1/subnets/latest?netuids={netuid}")
        subnets = (latest.get("_embedded") or {}).get("subnets") or []
        if subnets:
            name = subnets[0].get("name")
    except ApiError:
        pass
    emissions = None
    try:
        em = _get(f"/data/v1/subnet-emissions/latest?netuids={netuid}")
        rows = (em.get("_embedded") or {}).get("subnet_emissions") or []
        if rows:
            r = rows[0]
            emissions = {
                "emission_percent": r.get("emission_percent"),
                "emissions_per_day_tao": r.get("emissions_per_day_tao"),
                "owner_emissions_per_day_tao": r.get("owner_emissions_per_day_tao"),
                "miner_emissions_per_day_tao": r.get("miner_emissions_per_day_tao"),
                "validator_emissions_per_day_tao": r.get("validator_emissions_per_day_tao"),
                "incentive_burn_percent": r.get("incentive_burn_percent"),
            }
    except ApiError:
        pass
    return {
        "netuid": netuid,
        "name": name,
        "as_of_block": meta.get("as_of_block"),
        "as_of_time": meta.get("as_of_time"),
        "summary": meta.get("summary") or {},
        "neurons": (meta.get("_embedded") or {}).get("neurons") or [],
        "emissions": emissions,
        "source": "api.tao.com public Data API (no key)",
    }


def fetch_top_netuids(limit=20):
    """Netuids ranked by daily emissions (the subnets where consensus
    quality moves the most money)."""
    data = _get("/data/v1/subnet-emissions/latest")
    rows = (data.get("_embedded") or {}).get("subnet_emissions") or []

    def per_day(r):
        try:
            return float(r.get("emissions_per_day_tao") or 0)
        except (TypeError, ValueError):
            return 0.0

    rows.sort(key=per_day, reverse=True)
    return [r["netuid"] for r in rows[:limit] if r.get("netuid") is not None]


def save_snapshot(snapshot, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(snapshot, fh, indent=1, sort_keys=True)
        fh.write("\n")


def load_snapshot(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
