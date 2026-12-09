"""Extract the national year-on-year headline CPI rate from NBS releases."""
import argparse
import calendar
import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup
from openpyxl import load_workbook
from pypdf import PdfReader

from common import Collection, write_csv
from trajectory import LAGOS, NBS_CATALOG, midnight


MONTHS = {calendar.month_name[i].lower(): i for i in range(1, 13)}
TITLE = re.compile(r"(" + "|".join(MONTHS) + r") (202[4-6]) CPI Report", re.I)
RATE = r"(?:was|stood at|is|of|recorded at|at|rose to|fell to|eased to|increased to|declined to|decreased to)\s*([0-9]{1,2}(?:\.\d{1,3})?)\s*%"


def report_index(content):
    soup = BeautifulSoup(content, "html.parser")
    for block in soup.select("div.resource"):
        title = block.select_one(".resource-info")
        link = block.select_one('a[href*="/download/"]')
        if not title or not link:
            continue
        match = TITLE.fullmatch(title.get_text(strip=True))
        if match:
            month, year = match.groups()
        elif title.get_text(strip=True) == "Highlights of 2024 CPI Rebasing Results":
            month, year = "January", 2025
        else:
            continue
        period = date(int(year), MONTHS[month.lower()], 1)
        if not date(2024, 11, 1) <= period <= date(2026, 10, 1):
            continue
        published = None
        for cell in block.select("td.caption"):
            if cell.get_text(strip=True) == "Date":
                published = cell.find_next_sibling("td").get_text(strip=True)
        yield period, link["href"], published


def report_text(content):
    if content.startswith(b"PK"):
        with ZipFile(io.BytesIO(content)) as bundle:
            filename = next(name for name in bundle.namelist()
                            if name.lower().endswith(".pdf") and not name.startswith("__MACOSX"))
            content = bundle.read(filename)
    pdf = PdfReader(io.BytesIO(content))
    text = " ".join(page.extract_text() or "" for page in pdf.pages[:10])
    return re.sub(r"\s+", " ", text).replace("in- flation", "inflation")


def extract_headline(text, period):
    named_month = period.strftime("%B %Y")
    heading = r"headline inflation(?: rate)?"
    yoy = r"(?:year\s*-?\s*on\s*-?\s*year)"
    basis = rf"(?:\s+(?:on a )?{yoy}(?: basis)?)?\s*"
    patterns = [
        rf"(?:in|the) {named_month}\s*,?\s*(?:the\s+)?(?:{yoy}\s+)?{heading}{basis}{RATE}",
        rf"{heading}{basis}{RATE}\s*(?:for|in) {named_month}\b",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text, re.I):
            value = float(match.group(1))
            # Verified historical range for this snapshot. Reject month-on-month
            # rates even when the PDF extraction has broken a heading or line.
            if 10 <= value <= 40 and "month-on-month" not in match.group(0).lower():
                return value, match.group(0)
    raise ValueError(f"No unambiguous national headline year-on-year value for {named_month}")


def extract_workbook(content, period):
    if not content.startswith(b"PK"):
        raise ValueError("No companion workbook")
    with ZipFile(io.BytesIO(content)) as bundle:
        name = next(name for name in bundle.namelist()
                    if name.lower().endswith(".xlsx") and not name.startswith("__MACOSX"))
        book = load_workbook(io.BytesIO(bundle.read(name)), read_only=True, data_only=True)
    sheet = book.worksheets[0]
    row_iter = sheet.iter_rows(min_col=1, max_col=12, values_only=True)
    title = next(row_iter)
    headers = next(row_iter)
    units = next(row_iter)
    assert any(isinstance(cell,str) and "Composite Consumer Price Index" in cell for cell in title)
    assert str(headers[2]).strip().lower() in {"all items index", "all items"}
    year_on_change = next(i for i, cell in enumerate(units)
                          if isinstance(cell,str) and re.match(r"Year[- ]on change", cell.strip(), re.I))
    if not 2 <= year_on_change <= 6:
        raise ValueError("The year-on-year column is outside the national All Items group")
    current_year = None
    value = None
    for sheet_row, row in enumerate(row_iter, 4):
        year, month = row[:2]
        if isinstance(year, int) and 2000 <= year <= 2100:
            current_year = year
        if current_year == period.year and str(month).strip().lower()[:3] == period.strftime("%b").lower():
            value = row[year_on_change]
            if not isinstance(value, (int, float)) or not 10 <= value <= 40:
                raise ValueError("Unexpected year-on-year table value")
            excerpt = (f"In {period:%B %Y}, the headline inflation rate was {value:.2f}% "
                       f"(NBS companion workbook {name}, {sheet.title}, row {sheet_row}, All Items / Year-on change)")
            return round(value, 2), excerpt
    raise ValueError("No exact period in the companion workbook")


def extract_release(report, collection, accepted):
    period, url, published = report
    try:
        if url in accepted:
            value, snippet, collected, digest = accepted[url]
        else:
            for attempt in range(2):
                try:
                    content, collected, digest = collection.get("nbs_cpi", url, NBS_CATALOG)
                    break
                except OSError:
                    if attempt:
                        raise
                    time.sleep(6)
            try:
                value, snippet = extract_headline(report_text(content), period)
            except ValueError:
                value, snippet = extract_workbook(content, period)
        month_end = period.replace(day=calendar.monthrange(period.year, period.month)[1])
        if published:
            release_day = (datetime.strptime(published, "%d/%m/%Y").date()
                           if "/" in published else date.fromisoformat(published))
            if not month_end < release_day <= month_end + timedelta(days=70):
                raise ValueError(f"Unexpected NBS catalogue publication date {release_day}")
            available = release_day + timedelta(days=1)
            basis = "NBS catalogue release date, available next WAT day"
        else:
            release_day = None
            available = month_end + timedelta(days=45)
            basis = "publication date absent in catalogue; assumed 45 days after month-end"
        if period < date(2025, 1, 1):
            regime = "legacy_price_base_2009"
        else:
            regime = "rebased_price_base_2024; as reported"
        collection.log(source="nbs_cpi", url=url, terms=NBS_CATALOG, status="extracted_yoy",
                       reference_period=period.isoformat(), excerpt=snippet, rows=1)
        return dict(series_id="nbs_national_headline_cpi_yoy", reference_period=period.isoformat()[:7],
                    published_date=release_day, available_at=midnight(available, LAGOS), value=value,
                    unit="percent year over year", regime=regime, vintage="own-month report",
                    availability_basis=basis, source_url=url, terms_url=NBS_CATALOG,
                    licence="NBS public release; explicit general reuse licence unconfirmed",
                    source_sha256=digest, collected_at=collected)
    except (ValueError, OSError, StopIteration, KeyError, AssertionError) as exc:
        collection.log(source="nbs_cpi", url=url, terms=NBS_CATALOG, status="not_included",
                       reference_period=period.isoformat(), reason=str(exc))
        print(f"Skipped {period} ({exc})", flush=True)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    collection = Collection(args.out, "nbs")
    catalog, _, _ = collection.get("nbs_catalog", NBS_CATALOG, NBS_CATALOG)
    accepted, fetched = {}, {}
    for line in collection.ledger.read_text().splitlines():
        row = json.loads(line)
        url = row.get("url")
        if row["status"] == "fetched":
            fetched[url] = row
        if row["status"] in {"extracted", "extracted_yoy"} and url in fetched:
            try:
                value, snippet = extract_headline(row["excerpt"], date.fromisoformat(row["reference_period"]))
            except ValueError:
                continue
            raw = fetched[url]
            accepted[url] = (value, snippet, raw["collected_at"], raw["sha256"])
    with ThreadPoolExecutor(max_workers=3) as pool:
        data = list(pool.map(lambda report: extract_release(report, collection, accepted), report_index(catalog)))
    rows = sorted((row for row in data if row), key=lambda r: r["reference_period"])
    if len({row["reference_period"] for row in rows}) != len(rows):
        raise ValueError("Duplicate CPI release months require manual verification")
    if len(rows) < 16:
        raise ValueError("Insufficient confirmed monthly releases for the panel")
    write_csv(args.out / "macro_cpi.csv", rows)
    print(f"Extracted {len(rows)} own-month NBS CPI releases", flush=True)


if __name__ == "__main__":
    main()
