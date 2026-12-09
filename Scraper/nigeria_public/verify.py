"""Verify schemas, available-at cutoffs, disjoint text splits and file checksums."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from common import utc_now, write_json
from sentiment import text_key
from trajectory import DAY, FIRST_ORIGIN, LAGOS, OUTCOME, TEST_START, VALIDATION_START, WEEK, midnight


def csv_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def jsonl_rows(path):
    with path.open() as stream:
        return [json.loads(line) for line in stream]


def audit_sentiment(root):
    ids, keys = set(), set()
    counts = Counter()
    direct = re.compile(r"https?://|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|(?<!\w)@[\w.]|"
                        r"(?<!\w)\+?\d(?:[.()\s-]*\d){6,}(?!\w)", re.I)
    for split in ("train", "validation", "test"):
        for row in jsonl_rows(root / f"{split}.jsonl"):
            assert row["split"] == split and row["item_id"] not in ids
            key = text_key(row["text"])
            assert key not in keys and not direct.search(row["text"]), row["item_id"]
            assert row["source_url"] and row["source_sha256"] and row["licence"] and row["collected_at"]
            counts[(row["source"], row["language"], row["split"], row["label"])] += 1
            ids.add(row["item_id"])
            keys.add(key)
    assert {group[1] for group in counts} == {"eng", "hau", "ibo", "pcm", "yor"}
    assert all(any(group[2] == split for group in counts) for split in ("train", "validation", "test"))
    return len(ids), [dict(source=k[0], language=k[1], split=k[2], label=k[3], rows=v)
                      for k, v in sorted(counts.items())]


def audit_panel(root, lag):
    rows = csv_rows(root / f"trajectory_panel_fxlag{lag}.csv")
    matched = csv_rows(root / f"matched_tone_panel_fxlag{lag}.csv")
    actuals = {(row["entity_id"], row["week_start_utc"]): row
               for row in csv_rows(root / "public_proxy_outcomes.csv")}
    assert matched == [row for row in rows if row["common_tone_panel"] == "True"]
    assert rows == sorted(rows, key=lambda row: (row["origin_date_wat"], row["entity_id"], row["lead_weeks"]))
    ids, targets = set(), set()
    for row in rows:
        origin = date.fromisoformat(row["origin_date_wat"])
        asof = datetime.fromisoformat(row["as_of_utc"])
        target_date = date.fromisoformat(row["target_week_start_utc"])
        history = date.fromisoformat(row["last_observed_week_start_utc"])
        last_news = date.fromisoformat(row["gdelt_input_through_utc"])
        lead = int(row["lead_weeks"])
        assert origin.weekday() == 0 and origin >= FIRST_ORIGIN and asof == midnight(origin, LAGOS)
        assert target_date == origin + WEEK * (lead - 1)
        assert midnight(last_news + 3 * DAY) < asof
        assert datetime.fromisoformat(row["cpi_available_at_utc"]) < asof
        past = actuals[(row["entity_id"], history.isoformat())]
        actual = actuals[(row["entity_id"], target_date.isoformat())]
        assert past["coverage_status"] == actual["coverage_status"] == "complete"
        assert past["value"] == row["history_last"] and actual["value"] == row["target_value"]
        assert datetime.fromisoformat(past["available_at"]) < asof
        available = datetime.fromisoformat(row["target_available_at_utc"])
        assert available == datetime.fromisoformat(actual["available_at"]) > asof
        if row["split"] == "train":
            assert origin < VALIDATION_START and available < midnight(VALIDATION_START, LAGOS)
        elif row["split"] == "validation":
            assert VALIDATION_START <= origin < TEST_START and available < midnight(TEST_START, LAGOS)
        else:
            assert row["split"] == "test" and origin >= TEST_START
        identity = (row["entity_id"], origin, lead)
        target = (row["entity_id"], target_date, lead)
        assert identity not in ids and target not in targets and row["target_name"] == OUTCOME
        ids.add(identity)
        targets.add(target)
    counts = Counter((row["split"], row["lead_weeks"], row["entity_id"]) for row in matched)
    cpi = {row["reference_period"]: float(row["value"]) for row in csv_rows(root / "macro_cpi.csv")}
    expected = {"2025-02": 23.18, "2025-04": 23.71, "2025-05": 22.97, "2025-07": 21.88,
                "2025-09": 18.02, "2025-10": 16.05, "2026-01": 15.10, "2026-02": 15.06}
    assert all(cpi.get(period) == value for period, value in expected.items()), "Published CPI archive anchors failed"
    assert min(cpi.values()) > 10 and len(cpi) == 24
    return {"all_rows": len(rows), "matched_rows": len(matched), "target_rows": len(actuals),
            "monthly_controls": len(cpi),
            "daily_fx_controls": len(csv_rows(root / f"macro_nfem_fxlag{lag}.csv")),
            "matched_counts": [dict(split=k[0], lead_weeks=int(k[1]), entity=k[2], rows=v)
                               for k, v in sorted(counts.items())]}


def manifest(root):
    return [
        {"path": str(p.relative_to(root)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size}
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name not in {"manifest.json", ".gitignore"}
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    sentiment_total, labels = audit_sentiment(root / "sentiment")
    trajectory_counts = audit_panel(root / "trajectory", 7)
    sensitivity_counts = audit_panel(root / "trajectory", 14)
    weak = jsonl_rows(root / "weak" / "review_queue.jsonl")
    assert all(row["split"] == "weak_review_queue" and row["human_adjudication"] is None for row in weak)
    weak_keys = {text_key(row["text"]) for row in weak}
    assert not weak_keys & {
        text_key(row["text"]) for split in ("train", "validation", "test")
        for row in jsonl_rows(root / "sentiment" / f"{split}.jsonl")
    }
    spot_path = root / "weak" / "assistant_spot_check.csv"
    audit = csv_rows(spot_path) if spot_path.exists() else []
    if audit:
        assert {row["item_id"] for row in weak} == {row["item_id"] for row in audit}
    report = {"verified_at": utc_now(), "weak_diagnostic_rows": len(weak), "weak_spot_checked_rows": len(audit), "sentiment_total": sentiment_total, "label_counts": labels,
              "trajectory": trajectory_counts, "fx_lag14_sensitivity": sensitivity_counts}
    write_json(root / "verification.json", report)
    write_json(root / "manifest.json", {"verified_at": report["verified_at"], "files": manifest(root)})
    print(json.dumps({"sentiment": sentiment_total, "trajectory": trajectory_counts}, indent=2))


if __name__ == "__main__":
    main()
