# Nigerian public research dataset · data card

Collection date **19 November 2026**. The deliverables serve two separate studies. One measures sentiment classification on reviews of Nigerian films. The other tests forecasts of weekly attention to specific company articles on English Wikipedia.

## Sentiment data

The pinned author release `Davlan/nollysenti@8960e8b24aa5b65eeec145b5858142892e1c0154` supplied human-labelled Nollywood product reviews. It uses CC BY-SA 4.0. Four language versions contain human translations. The authors assigned parallel validation and test reviews to the same partition across languages. The nominal row count includes translations and is larger than the count of independent reviews. Original review timestamps, individual entities and aspect labels were unavailable in the released TSVs. [Source card and terms](https://huggingface.co/datasets/Davlan/nollysenti), [ACL paper, §3](https://aclanthology.org/2023.acl-short.85.pdf)

| Language | Negative | Positive | Total review versions |
| --- | ---: | ---: | ---: |
| English | 806 | 968 | 1,774 |
| Hausa | 481 | 489 | 970 |
| Igbo | 488 | 492 | 980 |
| Nigerian Pidgin | 486 | 481 | 967 |
| Yoruba | 721 | 733 | 1,454 |
| **Total** | **2,982** | **3,163** | **6,145** |

There are **3,249 train, 485 validation and 2,411 test** rows. The class totals are **3,163 positive and 2,982 negative**. The binary source has no neutral or mixed-polarity gold. Lexical code-switching cues found 240 candidates, mainly Pidgin. The cues can fire on borrowed words and have not been adjudicated. The public author release contains 15 language-split TSVs. Blank or malformed rows, very short or very long text, repost markers, redaction-only content and cleaned duplicates were filtered.

Raw review text was processed in memory. The delivered copies replace contact and account-like identifiers and screen person names with uppercase/lexicon rules and author-annotated person spans from MasakhaNER 2.0. Across splits, redaction markers account for approximately 10% of whitespace tokens. This is conservative and can mask ordinary words, titles and characters. Unfamiliar lowercase names remain harder to identify. A privacy review is needed before redistribution. The workspace dataset excludes raw Twitter text because the author availability and downstream platform terms are distinct. [MasakhaNER 2.0](https://huggingface.co/datasets/masakhane/masakhaner2), [NaijaSenti source instructions](https://github.com/hausanlp/NaijaSenti/blob/main/sections/annotated_twitter_corpus.md)

**Assessment.** The files support an initial binary human-labelled benchmark of Nigerian film-review sentiment in all five languages. Use the supplied splits to measure multilingual transfer and report results per language. A direct benchmark of actual Nigerian customer service, market news or financial sentiment still requires local in-domain annotations, including neutral, unclear and code-mixed examples. Separate weak evidence is provided for diagnosis where sources permit. Strong conclusions about training on unaltered text also require an independent sample that measures redaction effects.

## Weak-label transfer check

The separate Wikimedia candidate queue has ten English and one Nigerian Pidgin factual business sentences and retains revision attribution. A word and bigram naïve Bayes classifier fitted on NollySenti train scored macro-F1 0.760 on 96 English validation reviews and 0.580 on 94 Pidgin validation reviews. The classification test split was held out. The classifier proposed eight positive labels and abstained on three business candidates. An assistant read all 11 without the model labels and assessed the sentences as primarily factual. This review found no support for using the eight positive predictions as business sentiment labels. All 11 are therefore quarantined in a diagnostic queue and none enter training or evaluation. This spot check did not provide native-speaker gold labels. [Wikimedia text terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)

## Trajectory data

**Outcome** `weekly_english_wikipedia_user_pageviews_utc`. The entities are MTN Nigeria, Globacom and Airtel Nigeria. The horizon is one or four weeks to the individual target week. The inputs include official CBN daily NFEM rates and NBS monthly national headline inflation. News tone and article counts are pre-aggregated inputs from GDELT. The design uses no review training text or labels. [Wikimedia methodology](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html), [CBN NFEM](https://www.cbn.gov.ng/rates/exchratebycurrency.html), [NBS CPI](https://microdata.nigerianstat.gov.ng/index.php/catalog/154/related-materials), [GDELT tone](https://blog.gdeltproject.org/doc-2-0-api-debuts/)

The full history-and-macro panel has **394 rows** across the three firms, drawn from **265 complete observed entity-weeks**. After matching on available tone, **303 rows** remain across Globacom and MTN Nigeria. Repeated forecast leads share some origins.

| Horizon | Train | Validation | Test | Distinct test-week origins |
| --- | ---: | ---: | ---: | ---: |
| One week | 92 | 27 | 41 | 23 |
| Four weeks | 86 | 22 | 35 | 20 |

Airtel Nigeria's pageview history is retained with the tone field missing. The GDELT queries could not recover its historical tone or MTN Nigeria's article counts after bounded retries. The smaller tone-and-volume ablation has 137 rows from Globacom alone. Macro facts include **487 daily NFEM values** and **24 monthly CPI observations** for November 2024 through October 2026. There are 11 NBS catalogue release dates and 13 conservatively lagged CPI releases with no exact catalogue publication date. Historical controls in the panel follow the earlier stage-specific as-of gates.

Use the matched panel for the history-and-macro versus history-and-macro-plus-tone comparison. Keep the estimator, horizon and training and evaluation dates identical in each arm. The numeric target represents global article traffic, with no geographic filter. Media coverage varies by firm, publisher and time, and GDELT article tone can cover additional topics beyond the matched organisation. The source does not supply retrospective release vintages for all inputs. All feature cutoffs, availability rules and the FX timing sensitivity file are documented in the schema.

**Assessment.** The panel supports exploratory regularised baselines and an ablation for the named outcome. The long row count includes two horizons on the same origins. Shared macro shocks affect all entities. The number of independent holdout weeks, sectors and firms limits uncertainty estimates and does not support a reliable deep model, cross-sector generalisation, or prediction of company revenue or survival.

## Terms and handoff

See the source log for failed and rejected routes, the collection README for the schema and reproducible commands, and the verification and manifest files for row-level checks. The public-only scope substituted article pageviews for partner-supplied completed orders. Wikimedia reporting buckets remain in UTC while forecast origins follow the brief’s Africa/Lagos schedule. The data can support a retrospective comparison under the stated availability assumptions. Exact historical release vintages remain unavailable for some sources. The partner request is ready for future use and remains a local draft.

- [Schema and scripts](../Scraper/nigeria_public/README.md)
- [Source investigation](../Scraper/nigeria_public/SOURCE_ATTEMPTS.md)
- [Partner request draft](NIGERIAN_PARTNER_DATA_REQUEST.md)
