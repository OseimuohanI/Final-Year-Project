"""Shared provenance and I/O for the public Nigerian research dataset."""
import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from http.client import HTTPException
from urllib.request import Request, urlopen


USER_AGENT = "PulseboardResearch/1.0 (public Nigerian research dataset; https://www.openai.com/)"


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def utc_now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=handle)


def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        if not rows:
            raise ValueError(f"No rows for {path.name}")
        fields = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class Collection:
    def __init__(self, output, stream):
        self.output = output
        self.output.mkdir(parents=True, exist_ok=True)
        self.ledger = output / f"{stream}_collection.jsonl"

    def log(self, **row):
        with self.ledger.open("a", encoding="utf-8") as handle:
            print(json.dumps(row, ensure_ascii=False), file=handle)

    def get(self, source, url, terms, snapshot=None, timeout=60):
        measured = utc_now()
        try:
            with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as response:
                content = response.read()
        except (OSError, HTTPException) as exc:
            self.log(source=source, url=url, terms=terms, collected_at=measured,
                     status="failed", reason=str(exc))
            if isinstance(exc, HTTPException):
                raise OSError(f"Incomplete HTTP response for {source}: {exc}") from exc
            raise
        digest = sha256(content)
        self.log(source=source, url=url, terms=terms, collected_at=measured,
                 status="fetched", sha256=digest, bytes=len(content), snapshot=snapshot)
        if snapshot:
            path = self.output / "snapshots" / snapshot
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return content, measured, digest
