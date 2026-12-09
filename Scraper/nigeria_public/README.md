# Nigerian public research dataset

Collected 19 November 2026. The files are local to `outputs/nigeria_public_2026-11-19`. The output directory ignores the downloaded and derived inputs so that their terms and privacy review are handled before redistribution. Use a new directory for a new collection vintage.

## Dataset boundaries

- **Sentiment.** NollySenti is an author-released human-labelled product-review corpus for Nigerian films. Its four non-English versions include human translations. The publisher label covers the full review. Preserve the original language and train, validation and test roles. The test files are reserved for external evaluation. Code-mixing fields derived from lexical cues are candidates for audit. The benchmark has only the publisher's positive and negative classes. [Release and terms](https://huggingface.co/datasets/Davlan/nollysenti), [dataset paper](https://aclanthology.org/2023.acl-short.85/)
- **Trajectory.** The target is `weekly_english_wikipedia_user_pageviews_utc` for the named company article, globally observed and bot-filtered using the Wikimedia `user` parameter. Its scope is attention on an English Wikipedia article. Inputs include lagged complete weekly view counts, calendar month, CBN NFEM and NBS national headline inflation. GDELT tone measures document-level tone of news matched by the stated query. It can reflect other entities or market conditions in the same article. GDELT is an aggregated forecasting input and receives no text from the sentiment corpora. [Wikimedia access](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html), [GDELT timeline documentation](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/), [GDELT terms](https://www.gdeltproject.org/about.html)
- **Missingness.** A missing daily pageview observation makes that target week unusable. Incomplete media responses, missing denominators and ambiguous zero tone remain explicit missing fields. Records with fewer than four observed GDELT tone days in the 28-day window stay in the history panel and outside the matched tone panel. Models comparing tone with controls use identical rows from the matched file. A separate mask marks coverage for a tone-versus-volume comparison.
- **Time policy.** Origins are Monday 00:00 Africa/Lagos. The outcome sums the seven UTC Monday–Sunday reporting days supplied by Wikimedia, so each outcome week starts at 01:00 WAT. The original API buckets are preserved. Lead 1 targets the upcoming individual week. Lead 4 starts three Mondays later. The base panel uses an assumed two-day post-bucket-end publication lag for Wikimedia and GDELT, and seven calendar days for NFEM dates. The sensitivity table uses fourteen calendar days for NFEM. NBS catalogue release dates take effect at the next Lagos midnight. Where the catalogue lacks a release date the conservative fallback is 45 days after month-end. These assumptions enable a bounded retrospective replay with no known future feature date. A prospective collection is needed to verify actual historical availability and revisions.
- **Holdouts.** Train uses origins before 5 January 2026, validation before 27 April 2026, and test from 27 April through the last eligible origin before 4 October 2026. At each boundary, earlier rows with targets released at or after the boundary are purged. Earlier test outcomes can enter a later rolling-origin fit only after their release. Cross-firm transfer or sector transfer requires separate held-out entities.
- **Permissions.** The author-released NollySenti adaptation uses CC BY-SA 4.0. Attribution and share-alike apply to redistribution. GDELT permits open use. Wikimedia pageviews use CC0. CBN allows copying with attribution and requires source material to remain unaltered. Raw CBN is kept intact and transformed features are labelled derived. NBS figures are drawn from attributed public releases with no general open licence confirmed. Confirm rights for commercialization before deploying a model built from source materials with unresolved commercial terms. [CBN terms](https://www.cbn.gov.ng/Legal.html), [NBS CPI catalogue](https://microdata.nigerianstat.gov.ng/index.php/catalog/154/related-materials)

## Schema and files

| Location | Grain and fields |
| --- | --- |
| `sentiment/{train,validation,test}.jsonl` | One language version of a review. `item_id`, `source_url`, `source_row`, `source_sha256`, `source_revision`, `collected_at`, `licence`, `terms_url`, `language` (eng/hau/ibo/pcm/yor), `label`, `split`, `text`, `domain`, `label_scope`, `label_type`, `evidence_span`, `entity_id`, `published_at`, `translation`, `code_mixed_candidate`, `duplicate_cluster_id`. Blank original publication time and aspect values are unknown. Source row numbers refer to the exact pinned TSVs. |
| `sentiment/counts.json` | Kept and excluded counts, class balance by source/language/split, lexical code-mix candidate counts and name-screening method. |
| `trajectory/entity_registry.csv` | One row per company, with analytic scope, resolved article title, fixed GDELT query and NGX listing flag for the named entity. |
| `trajectory/public_proxy_outcomes.csv` | One company and UTC week. `value` is a count, `days_observed` is 0–7, `coverage_status` differentiates missing data, and `available_at` documents the assumed release rule. The source snapshot and date identify the observations. |
| `trajectory/trajectory_panel_fxlag7.csv` | One company, forecast origin and lead. Identifiers and dates precede the target, split, lagged view features and counts, point-in-time macro, media summaries and coverage masks. Never pass `target_value` or `target_available_at_utc` as model inputs. |
| `trajectory/matched_tone_panel_fxlag7.csv` | Exactly the rows eligible for the history + macro versus history + macro + tone comparison. Use `gdelt_tone_28d` for the base tone feature. The one-week tone window is a separately tested candidate with different missingness. |
| `trajectory/*fxlag14.csv` | NFEM lag sensitivity outputs and control facts. |
| `trajectory/macro_cpi.csv` and `macro_nfem_fxlag*.csv` | Released monthly CPI facts and dated daily NFEM. Contains source attribution, definition, availability basis and, for CPI, vintage and base regime. |
| `trajectory/gdelt_daily_*.csv` and `trajectory/snapshots/` | All received aggregate-only feeds and unmodified numeric API responses used for replay. Media fields may be missing even when the historical outcome is complete. In the matched file, only Globacom has observed volume denominators. Tone is count-weighted where all contributing days have counts, and day-weighted otherwise. |
| `weak/review_queue.jsonl`, where available | Weak-polarity candidates from attributed public editorial business text. Holds model confidence, abstentions, article revision, date and blank human adjudication. Kept outside the training and test sets. The model uses NollySenti train and validation only. |
| `weak/assistant_spot_check.csv` | Independent assistant reading of the quarantined editorial queue, joined by item ID. It records a factual-tone assessment, disagreement or abstention, and review limits. |
| `*_collection.jsonl` | Machine-readable route evidence, URL, terms, outcome, collection time, content checksum and snapshot name where applicable. |
| `verification.json`, `manifest.json` | Validation statistics and SHA-256 checksums. |

The film review scripts remove links, handles, emails and long number strings before saving, and screen for names. The name screen can over-mask film titles and words in uppercase. It can also miss names, especially unfamiliar lowercase names, so keep the result in the research workspace until a further privacy review. Random lexical code-switching candidates are separate from gold language annotation. Text otherwise retains accents, negation and punctuation. Conflicting labels with identical cleaned text are excluded. When identical surviving text crosses a split, only the original held-out occurrence is retained. No class upsampling or synthetic examples are applied.

## Reproduction

Run from this repository root with Python 3.11+ and the dependencies in `requirements-collection.txt`. The HTTPS collectors access public endpoints with no account or API token.

```sh
out=outputs/nigeria_public_refresh
mkdir -p "$out"
printf '*\n!.gitignore\n' > "$out/.gitignore"
python Scraper/nigeria_public/sentiment.py --out "$out/sentiment" --lexical-mask
python Scraper/nigeria_public/cpi.py --out "$out/trajectory"
python Scraper/nigeria_public/trajectory.py --out "$out/trajectory" --cpi "$out/trajectory/macro_cpi.csv"
python Scraper/nigeria_public/trajectory.py --out "$out/trajectory" --cpi "$out/trajectory/macro_cpi.csv" --offline --cbn-lag 14
python Scraper/nigeria_public/weak_labels.py --out "$out/weak" --sentiment "$out/sentiment" --lexical-mask
python Scraper/nigeria_public/verify.py "$out"
```

For replay against the existing snapshot, use `--offline` for trajectory with the archived inputs and `--reuse` to fetch only missing snapshots. The collection period ends 4 October 2026. A new trailing date is available via `--end YYYY-MM-DD`, preserving the same chronological split boundaries. Pre-register new boundaries before treating newly collected dates as a locked evaluation. Inspect each CPI excerpt when adding a new release. The CPI collector’s date range and sanity envelope are specific to this vintage.

## Minimal human check for a future target-domain benchmark

Use two fluent reviewers per language on a small blind pilot of 20 items per represented language or code-mixed group, sampled across predicted polarities and abstentions. Record the firm or product, relevant span, aspect, language tags, positive/neutral/negative/mixed/unclear label and adjudication. Estimate agreement and weak-label precision with confidence intervals, then widen toward the brief’s 100 adjudicated held-out items per reported language group. Reviewers should see the source and text with identity markers redacted. The project can hire or recruit this review independently of the requester. Until then, keep the weak candidates outside the gold split and keep domain-specific classifier confidence unverified.
