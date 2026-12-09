"""Build the public-attention forecasting panel without reading any sentiment corpus."""
import argparse
import csv
import io
import json
import re
import time
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import mean
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from common import Collection, write_csv, write_json


LAGOS = ZoneInfo("Africa/Lagos")
DAY = timedelta(days=1)
WEEK = 7 * DAY
FIRST_RAW = date(2024, 12, 1)
LAST_RAW = date(2026, 10, 4)
FIRST_ORIGIN = date(2025, 2, 3)
VALIDATION_START = date(2026, 1, 5)
TEST_START = date(2026, 4, 27)
OUTCOME = "weekly_english_wikipedia_user_pageviews_utc"
ENTITIES = (
    ("mtn", "MTN Nigeria Communications Plc", "MTN_Nigeria", "MTN Nigeria", True),
    ("glo", "Globacom Limited", "Globacom", "Globacom", False),
    ("airtel", "Airtel Networks Limited (Nigeria)", "Airtel_Nigeria", "Airtel Nigeria", False),
)
WIKI_TERMS = "https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html"
GDELT_TERMS = "https://www.gdeltproject.org/about.html"
CBN_TERMS = "https://www.cbn.gov.ng/Legal.html"
NBS_CATALOG = "https://microdata.nigerianstat.gov.ng/index.php/catalog/154/related-materials"
CBN_URL = "https://www.cbn.gov.ng/api/GetAllNFEM_Rates"
GDELT_API = "https://api.gdeltproject.org/api/v2/doc/doc"


def dates(start, end, step=DAY):
    while start <= end:
        yield start
        start += step


def midnight(day, zone=UTC):
    return datetime.combine(day, datetime.min.time(), zone).astimezone(UTC)


def fetch(collection, source, url, terms, snapshot, reuse):
    path = collection.output / "snapshots" / snapshot
    if reuse and path.exists():
        return path.read_bytes()
    return collection.get(source, url, terms, snapshot)[0]


def wikimedia(collection, reuse, end):
    result = {}
    for key, _, title, _, _ in ENTITIES:
        url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/"
               f"all-access/user/{quote(title)}/daily/{FIRST_RAW:%Y%m%d}00/{end:%Y%m%d}00")
        content = fetch(collection, "wikimedia_pageviews", url, WIKI_TERMS,
                        f"wiki-{key}-{end}.json", reuse)
        items = json.loads(content)["items"]
        daily = {datetime.strptime(item["timestamp"], "%Y%m%d%H").date(): int(item["views"])
                 for item in items}
        if len(daily) != len(items) or min(daily.values()) < 0:
            raise ValueError(f"Unexpected Wikimedia counts for {key}")
        result[key] = daily
    return result


def gdelt_timeline(collection, key, query, mode, reuse, end, offline):
    params = urlencode({"query": query, "mode": mode, "format": "json",
                       "startdatetime": f"{FIRST_RAW:%Y%m%d}000000",
                       "enddatetime": f"{end:%Y%m%d}235959", "timelinesmooth": 0},
                       quote_via=quote)
    url = f"{GDELT_API}?{params}"
    filename = f"gdelt-{key}-{mode}-{end}.json"
    if reuse and (collection.output / "snapshots" / filename).exists():
        return json.loads((collection.output / "snapshots" / filename).read_bytes())
    if offline:
        return None
    for attempt in range(2):
        try:
            raw, _, _ = collection.get("gdelt_doc_api", url, GDELT_TERMS, timeout=55)
            data = json.loads(raw)
            if data["query_details"]["date_resolution"] != "day" or not data["timeline"]:
                raise ValueError("No daily timeline")
            path = collection.output / "snapshots" / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            collection.log(source="gdelt_doc_api", entity=key, mode=mode, url=url, terms=GDELT_TERMS,
                           status="daily_timeline_validated", snapshot=filename)
            time.sleep(10)
            return data
        except HTTPError as exc:
            if exc.code not in {429, 503} or attempt:
                break
            time.sleep(max(int(exc.headers.get("Retry-After") or 0), 30))
        except (OSError, ValueError, KeyError) as exc:
            collection.log(source="gdelt_doc_api", entity=key, mode=mode, url=url,
                           terms=GDELT_TERMS, status="unusable_response", reason=str(exc))
            break
    time.sleep(10)
    return None


def daily_points(timeline):
    if not timeline:
        return {}
    series = timeline["timeline"][0]["data"]
    daily = {datetime.strptime(row["date"], "%Y%m%dT%H%M%SZ").date(): row for row in series}
    if len(daily) != len(series) or any(not row["date"].endswith("T000000Z") for row in series):
        raise ValueError("GDELT timeline is not a unique UTC daily series")
    return daily


def gdelt(collection, reuse, end, offline):
    by_entity = {}
    for key, _, _, query, _ in ENTITIES:
        tone = daily_points(gdelt_timeline(collection, key, query, "timelinetone", reuse, end, offline))
        volume = daily_points(gdelt_timeline(collection, key, query, "timelinevolraw", reuse, end, offline))
        daily = {}
        for day in sorted(tone.keys() | volume.keys()):
            mentions = int(volume[day]["value"]) if day in volume else None
            value = float(tone[day]["value"]) if day in tone else None
            # A source zero without a denominator is ambiguous.
            if mentions == 0 or (mentions is None and value == 0):
                value = None
            daily[day] = (value, mentions)
        by_entity[key] = daily
    return by_entity


def cbn_rates(collection, reuse):
    content = fetch(collection, "cbn_nfem", CBN_URL, CBN_TERMS, "cbn_nfem.json", reuse)
    rates = {}
    for row in json.loads(content):
        day = datetime.strptime(row["ratedate"], "%B-%d-%Y").date()
        value = float(row["weightedAvgRate"])
        if value <= 0 or (day in rates and rates[day] != value):
            raise ValueError(f"Invalid or conflicting official rates on {day}")
        rates[day] = value
    return dict(sorted(rates.items()))


def read_cpi(path):
    rows = []
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            release = datetime.fromisoformat(row["available_at"])
            rows.append((release, row["reference_period"], float(row["value"])))
    return sorted(rows)


def weekly_views(daily, start):
    days = list(dates(start, start + WEEK - DAY))
    if not all(day in daily for day in days):
        return None
    return sum(daily[day] for day in days)


def split_for(origin):
    if origin < VALIDATION_START:
        return "train", VALIDATION_START
    if origin < TEST_START:
        return "validation", TEST_START
    return "test", None


def fx_window(rates, origin_utc, lag):
    eligible = [value for day, value in rates.items() if midnight(day + lag * DAY, LAGOS) < origin_utc]
    if len(eligible) < 20:
        return None, None
    return eligible[-1], eligible[-1] / eligible[-20] - 1


def media_window(daily, origin_utc, days, lag):
    end = origin_utc.date() - (lag + 1) * DAY
    records = [daily[day] for day in dates(end - (days - 1) * DAY, end) if day in daily]
    known = [(tone, count) for tone, count in records if tone is not None]
    matched = [(tone, count) for tone, count in known if count is not None and count > 0]
    if matched and len(matched) == len(known):
        score = sum(tone * count for tone, count in matched) / sum(count for _, count in matched)
    else:
        score = mean(tone for tone, _ in known) if known else None
    coverage = sum(count is not None for _, count in records)
    volume = sum(count for _, count in records if count is not None) if coverage == days else None
    return score, volume, len(known), coverage, end


def build_panel(views, news, rates, cpi, end, release_lag=2, cbn_lag=7):
    panel, outcomes = [], []
    for key, _, title, _, _ in ENTITIES:
        daily = views[key]
        for week in dates(date(2024, 12, 2), end - 6 * DAY, WEEK):
            count = weekly_views(daily, week)
            observations = sum(d in daily for d in dates(week, week + 6 * DAY))
            outcomes.append(dict(entity_id=key, platform_scope=f"en.wikipedia:{title}:user:all-access",
                                 week_start_utc=week, target_name=OUTCOME, value=count, days_observed=observations,
                                 coverage_status="complete" if count is not None else "missing_days",
                                 available_at=midnight(week + WEEK + release_lag * DAY),
                                 source_snapshot=f"wiki-{key}-{end}.json"))
        for origin in dates(FIRST_ORIGIN, end - 6 * DAY, WEEK):
            asof = midnight(origin, LAGOS)
            partition, boundary = split_for(origin)
            latest = origin - 2 * WEEK
            last = weekly_views(daily, latest)
            values = [weekly_views(daily, latest - i * WEEK) for i in range(4)]
            recent = [v for v in values if v is not None]
            fx, fx_change = fx_window(rates, asof, cbn_lag)
            cpi_record = next((row for row in reversed(cpi) if row[0] < asof), None)
            if last is None or len(recent) < 3 or fx is None or cpi_record is None:
                continue
            tone7, volume7, tone_n7, volume_n7, _ = media_window(news[key], asof, 7, release_lag)
            tone28, volume28, tone_n28, volume_n28, news_end = media_window(news[key], asof, 28, release_lag)
            for lead in (1, 4):
                target_week = origin + (lead - 1) * WEEK
                if target_week + 6 * DAY > end:
                    continue
                target = weekly_views(daily, target_week)
                known_at = midnight(target_week + WEEK + release_lag * DAY)
                if target is None or (boundary and known_at >= midnight(boundary, LAGOS)):
                    continue
                panel.append(dict(entity_id=key, origin_date_wat=origin, as_of_utc=asof,
                                  lead_weeks=lead, target_name=OUTCOME, target_week_start_utc=target_week,
                                  target_available_at_utc=known_at, target_value=target, split=partition,
                                  last_observed_week_start_utc=latest, history_last=last,
                                  history_last4_mean=round(mean(recent), 6), history_last4_nonmissing=len(recent),
                                  calendar_month=target_week.month, nfem_last_ngn_per_usd=fx,
                                  nfem_change_20_observations=round(fx_change, 8),
                                  cpi_yoy_pct=cpi_record[2], cpi_reference_month=cpi_record[1],
                                  cpi_available_at_utc=cpi_record[0], gdelt_input_through_utc=news_end,
                                  gdelt_tone_7d=round(tone7, 6) if tone7 is not None else None,
                                  gdelt_tone_28d=round(tone28, 6) if tone28 is not None else None,
                                  gdelt_matched_articles_7d=volume7, gdelt_matched_articles_28d=volume28,
                                  gdelt_tone_days_7d=tone_n7, gdelt_tone_days_28d=tone_n28,
                                  gdelt_count_days_7d=volume_n7, gdelt_count_days_28d=volume_n28,
                                  common_tone_panel=tone_n28 >= 4,
                                  common_tone_and_volume_panel=tone_n28 >= 4 and volume28 is not None))
    panel.sort(key=lambda row: (row["origin_date_wat"], row["entity_id"], row["lead_weeks"]))
    outcomes.sort(key=lambda row: (row["week_start_utc"], row["entity_id"]))
    return panel, outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cpi", required=True, type=Path)
    parser.add_argument("--end", type=date.fromisoformat, default=LAST_RAW)
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--offline", action="store_true", help="Reuse saved snapshots and leave missing GDELT series absent")
    parser.add_argument("--cbn-lag", type=int, choices=(7, 14), default=7)
    args = parser.parse_args()
    collection = Collection(args.out, "trajectory")
    if args.offline:
        required = [collection.output / "snapshots" / f"wiki-{key}-{args.end}.json" for key, *_ in ENTITIES]
        required.append(collection.output / "snapshots" / "cbn_nfem.json")
        if not all(path.is_file() for path in required):
            parser.error("--offline requires existing Wikimedia and CBN snapshots")
    views = wikimedia(collection, args.reuse or args.offline, args.end)
    rates = cbn_rates(collection, args.reuse or args.offline)
    news = gdelt(collection, args.reuse or args.offline, args.end, args.offline)
    cpi = read_cpi(args.cpi)
    panel, outcomes = build_panel(views, news, rates, cpi, args.end, cbn_lag=args.cbn_lag)
    write_csv(args.out / "public_proxy_outcomes.csv", outcomes)
    write_csv(args.out / f"trajectory_panel_fxlag{args.cbn_lag}.csv", panel)
    write_csv(args.out / f"matched_tone_panel_fxlag{args.cbn_lag}.csv",
              [row for row in panel if row["common_tone_panel"]], fields=list(panel[0]))
    write_csv(args.out / "entity_registry.csv", [
        dict(entity_id=key, name=name, listed_on_ngx=listed, sector="telecommunications", country="NG",
             actual_scope=title, wikimedia_article=f"https://en.wikipedia.org/wiki/{title}",
             gdelt_query=query, target_name=OUTCOME)
        for key, name, title, query, listed in ENTITIES
    ])
    write_csv(args.out / f"macro_nfem_fxlag{args.cbn_lag}.csv", [
        dict(reference_date=d, value=v, unit="NGN per USD", series="CBN weighted average NFEM",
             available_at=midnight(d + args.cbn_lag * DAY, LAGOS), availability_basis=f"assumed {args.cbn_lag} days",
             source_url=CBN_URL, terms_url=CBN_TERMS, snapshot="cbn_nfem.json")
        for d, v in rates.items()
    ])
    for key, _, _, _, _ in ENTITIES:
        rows = [dict(entity_id=key, reporting_date_utc=d, gdelt_tone=v, matched_articles=n,
                     available_at=midnight(d + 3 * DAY), source="GDELT DOC, matched news document tone",
                     source_snapshot=f"gdelt-{key}-timelinetone-{args.end}.json",
                     source_volume_snapshot=f"gdelt-{key}-timelinevolraw-{args.end}.json" if n is not None else None)
                for d, (v, n) in news[key].items()]
        if rows:
            write_csv(args.out / f"gdelt_daily_{key}.csv", rows)
    counts = defaultdict(lambda: [0, 0, 0])
    for row in panel:
        k = f'{row["entity_id"]}:{row["lead_weeks"]}:{row["split"]}'
        counts[k][0] += 1
        counts[k][1] += int(row["common_tone_panel"])
        counts[k][2] += int(row["common_tone_and_volume_panel"])
    write_json(args.out / f"panel_counts_fxlag{args.cbn_lag}.json", dict(outcome_rows=len(outcomes), feature_rows=len(panel),
               counts_order=["all", "common_tone_panel", "common_tone_and_volume_panel"], counts=dict(counts)))
    print(f"{len(panel)} feature/target rows across {(len(ENTITIES))} entities")


if __name__ == "__main__":
    main()
