# Draft email requesting weekly completed-order totals

**Subject** Request for weekly completed-order totals for a Nigerian forecasting study

Hello [Name],

We’re evaluating whether public feedback helps forecast weekly completed orders after accounting for your order history, the calendar and Nigerian economic indicators. We’ll test two otherwise identical models on the same later weeks and report the size of any improvement and its uncertainty. The study can use aggregate totals from your business. We don’t need customer or employee records.

Could you share **104 complete Monday–Sunday weeks in Africa/Lagos time** for the same business unit? **78 consecutive, complete weeks** is the minimum for the initial comparison. We’ll reserve roughly 20–26 later weeks for evaluation when coverage permits. Please use a CSV in UTF-8, with one row per pseudonymous business unit, metric, week and revision. The pilot metric is the **number of distinct orders completed in the week**, attributed to the date of completion. We can agree the exact status definition before using the export.

| Column | Required value |
| --- | --- |
| `entity_id` | A stable pseudonym such as `partner_01`. Keep the mapping on your side. |
| `product_or_branch_id` | Stable optional pseudonym for the product, branch or sales channel. Use `all` for a single consistent business-wide total. |
| `period_start` | Monday local date in `YYYY-MM-DD` format, inclusive. |
| `period_end_exclusive` | The next Monday’s local date in the same format. The count covers your preceding Monday–Sunday. |
| `timezone` | `Africa/Lagos`. |
| `available_at` | ISO 8601 timestamp with offset when this revision of the weekly total first became available to staff. If there is only a release date, tell us its precision. Leave unknown values blank. |
| `revision` | `1` for the original record and increasing integers for corrections. Send prior versions when available. |
| `metric` | `completed_order_count`. |
| `value` | Integer order count. Use zero for a verified zero and leave blank for a missing observation. |
| `currency` | Leave blank for counts. |
| `scope` | Anonymous, consistent description of included channels or operations. |
| `completeness` | `complete`, `partial` or `missing`. Include missing weeks explicitly. |
| `closure_flag` | `true` for a full-week closure, `false` for no full-week closure, blank if unknown. |
| `refund_basis` | Short identifier for the policy. State whether completed orders that are later refunded remain in this count and flag changes in that policy. |
| `source_system` | Generic code for the export source, such as `pos`, `storefront` or `erp`. |

Please include a short note with the exact completed and cancelled status definitions, deduplication logic, excluded channels, unmatched or missing weeks, changes in reporting and a grand total for reconciliation. If possible, identify when major planned promotions or closures were first known. Those events can be provided separately as weekly aggregate flags.

Please leave out names, addresses, emails, phone numbers, payment details, account or transaction references, individual order IDs and free-text notes. We only need stable anonymous business or branch labels and weekly totals. If a week is too small to disclose, mark the value missing and tell us which suppression rule was applied. We can arrange a private transfer and agree permitted access and retention before you send the file.

The first deliverable would be an internal report on forecast accuracy. We would seek your permission before publishing any firm-identifying result or underlying data.

Thank you,

[Your name]
