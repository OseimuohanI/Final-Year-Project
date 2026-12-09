# Backend API reference

This reference describes the Laravel JSON API registered in `Backend/routes/api.php`.
Unless otherwise noted, endpoints are under `/api`, accept and return JSON, and use
the current business or administrator workspace as described below.

## Base URL and conventions

Set the base URL to the Laravel server root, for example
`http://127.0.0.1:8000`. The local project launcher may use a different port; see
the [backend README](../Backend/README.md).

Send `Accept: application/json` and `Content-Type: application/json` for requests
with a JSON body. Authenticated requests must include:

```http
Authorization: Bearer <token>
```

### Authentication and ownership

- Business registration and login return a business-owner token. It expires after
  12 hours; logout revokes that token. Send it to business, product, review,
  outlook, commercial, forecast, scoring, and tracking endpoints.
- Each business user can access only their own business and its products. Foreign
  business/product IDs return `404` to avoid exposing whether another workspace
  exists. Review writes are assigned to the signed-in business; a supplied
  `business_id` must match it.
- Administrator tokens are separate from business tokens and also expire after
  12 hours. They are required for all `/api/admin/*` routes except admin login.
- The `admin` / `admin` fallback is for local loopback development only. It is
  unavailable in production and does not bypass a stored administrator password.

### Common responses

Validation errors return `422 Unprocessable Content`:

```json
{
  "message": "The given data was invalid.",
  "errors": {
    "email": ["The email field is required."]
  }
}
```

Unauthenticated or expired tokens return `401` with a `message`. Missing and
out-of-scope resources return `404`. Requests that hit a configured rate limit
return `429`. Service-dependent endpoint failures are described with those
endpoints below.

Dates in weekly review analytics and forecasting use the `Africa/Lagos` timezone.
Weekly periods start on Monday. `null` metric values mean there is no contributing
data; they are not zeroes.

## Endpoint index

| Method | Path | Access |
| --- | --- | --- |
| `GET` | `/api/status` | Public |
| `POST` | `/api/auth/register` | Public |
| `POST` | `/api/auth/login` | Public |
| `GET` | `/api/auth/me` | Business |
| `POST` | `/api/auth/logout` | Business |
| `POST` | `/api/admin/auth/login` | Public; rate limited |
| `GET` | `/api/admin/auth/me` | Administrator |
| `POST` | `/api/admin/auth/logout` | Administrator |
| `GET`, `POST` | `/api/admin/businesses` | Administrator |
| `POST` | `/api/admin/auth/admins` | Administrator |
| `GET` | `/api/businesses` | Business |
| `GET` | `/api/businesses/{id}` | Business |
| `GET` | `/api/businesses/{id}/activity` | Business |
| `GET` | `/api/businesses/{id}/trend` | Business |
| `GET`, `POST` | `/api/businesses/{id}/commercial` and `/commercial/generate` | Business |
| `GET`, `POST` | `/api/businesses/{id}/outlook` and `/outlook/generate` | Business |
| `GET`, `POST` | `/api/businesses/{id}/forecast`, `/forecast/generate`, `/forecast/accuracy` | Business |
| `GET`, `POST` | `/api/products` | Business |
| `GET`, `PATCH` | `/api/products/{id}` | Business |
| `GET`, `POST` | `/api/products/{id}/commercial`, `/commercial/import`, `/commercial/generate` | Business |
| `POST` | `/api/products/{id}/outlook/generate` | Business |
| `GET`, `POST` | `/api/products/{id}/reviews/scoring`, `/reviews/score-pending` | Business |
| `POST` | `/api/products/{id}/tracking/check` | Business |
| `GET`, `POST` | `/api/reviews`, `/api/reviews/batch` | Business |

## Service health

### `GET /api/status`

Public liveness check. No request body.

```json
{ "status": "ok" }
```

## Business account authentication

### `POST /api/auth/register`

Creates a business, its first owner account, and a signed-in session.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `name` | string | Yes | Up to 120 characters |
| `business_name` | string | Yes | Up to 160 characters |
| `email` | string | Yes | Valid, unique email; trimmed and lowercased |
| `password` | string | Yes | At least 10 characters |
| `password_confirmation` | string | Yes | Must match `password` |

Returns `201 Created`:

```json
{
  "token": "returned-once-as-a-64-character-secret",
  "user": { "id": 12, "business_id": 8, "name": "Ada Owner", "email": "ada@example.com" },
  "business": { "id": 8, "name": "Ada's Shop", "platform": "online_business" }
}
```

The user and business include their ordinary database timestamps and other visible
model fields. Passwords and stored tokens are never returned.

### `POST /api/auth/login`

| Field | Type | Required |
| --- | --- | --- |
| `email` | string | Yes; valid email |
| `password` | string | Yes |

Returns `200 OK` with the same `token`, `user`, and `business` shape as
registration. Invalid credentials return `401`:

```json
{ "message": "The email or password is incorrect." }
```

Login is limited to 10 attempts per minute.

### `GET /api/auth/me`

Requires a business token. No body.

```json
{
  "user": { "id": 12, "business_id": 8, "name": "Ada Owner", "email": "ada@example.com" },
  "business": { "id": 8, "name": "Ada's Shop", "platform": "online_business" }
}
```

### `POST /api/auth/logout`

Requires a business token. No body. Revokes the current token and returns
`200 OK`:

```json
{ "message": "Signed out." }
```

## Administrator endpoints

### `POST /api/admin/auth/login`

Public, with a limit of 10 attempts per minute.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `username` | string | Yes | Up to 100 characters |
| `password` | string | Yes | |

Returns `200 OK`:

```json
{
  "token": "returned-once-as-a-64-character-secret",
  "admin": { "name": "Site Administrator", "username": "supervisor", "fallback": false }
}
```

Invalid credentials return `401` with `{"message":"Invalid admin credentials."}`.
For the local-only fallback, `fallback` is `true`.

### `GET /api/admin/auth/me`

Administrator token required. Returns `200 OK`:

```json
{ "admin": { "name": "Site Administrator", "username": "supervisor", "fallback": false } }
```

### `POST /api/admin/auth/logout`

Administrator token required. Revokes the current token; returns
`200 OK` with `{"message":"Signed out."}`.

### `GET /api/admin/businesses`

Administrator token required. Optional query parameter: `page` (integer, minimum
1). Returns businesses ordered by name, 20 per page, with product, review, and
user counts, using Laravel's paginator shape:

```json
{
  "current_page": 1,
  "data": [
    {
      "id": 8,
      "name": "Ada's Shop",
      "platform": "online_business",
      "products_count": 3,
      "reviews_count": 120,
      "users_count": 1
    }
  ],
  "first_page_url": "http://localhost/api/admin/businesses?page=1",
  "from": 1,
  "last_page": 1,
  "per_page": 20,
  "to": 1,
  "total": 1
}
```

Paginator URLs and the `links` array are included in the actual response.

### `POST /api/admin/businesses`

Administrator token required. Creates a business record only; it does not create
an owner account.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `name` | string | Yes | Up to 255 characters |
| `platform` | string | Yes | Up to 100 characters |
| `external_url` | string or `null` | No | Valid URL, up to 2048 characters |

Returns `201 Created` with the created business object.

### `POST /api/admin/auth/admins`

Administrator token required. Creates another administrator.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `name` | string | Yes | Up to 255 characters |
| `username` | string | Yes | Unique; up to 100 characters |
| `password` | string | Yes | At least 8 characters |
| `password_confirmation` | string | Yes | Must match `password` |

Returns `201 Created` with the administrator object. The password is excluded.

## Business workspace

### `GET /api/businesses`

Business token required. Returns the signed-in user's business in a `data` array:

```json
{
  "data": [
    { "id": 8, "name": "Ada's Shop", "platform": "online_business" }
  ]
}
```

### `GET /api/businesses/{id}`

Returns `200 OK` with the business dashboard, summary, product list, weekly trend,
collection coverage, saved outlook, activity version, and forecast/outlook flags:

```json
{
  "business": { "id": 8, "name": "Ada's Shop", "platform": "online_business" },
  "summary": {
    "total_reviews": 120,
    "scored_reviews": 118,
    "pending_reviews": 2,
    "label_counts": { "positive": 80, "neutral": 20, "negative": 18 },
    "positive_share": 67.7966,
    "average_compound_score": 0.41,
    "average_rating": 4.2
  },
  "products": [
    { "id": 25, "name": "Wireless Headphones", "summary": { "total_reviews": 120 } }
  ],
  "trend": [
    {
      "period_start": "2026-06-22",
      "review_volume": 12,
      "average_compound_score": 0.41,
      "average_rating": 4.2,
      "partial_week": false
    }
  ],
  "coverage": {
    "complete_collection": false,
    "collected_at": null,
    "as_of": "2026-12-01",
    "product_count": 1
  },
  "outlook": null,
  "activity_version": "sha256-fingerprint",
  "has_forecast": false,
  "has_outlook": false
}
```

Summary values combine underlying reviews, not averages of product averages.
`positive_share` is a percentage of scored reviews. Trend points exclude estimated
or undated review dates; gaps remain explicit, with `null` volume when collection
coverage is incomplete.

### `GET /api/businesses/{id}/activity`

Returns the current activity fingerprint, useful for checking if dashboard data
changed:

```json
{ "version": "sha256-fingerprint" }
```

### `GET /api/businesses/{id}/trend`

Returns weekly business trend data:

```json
{
  "trend": [
    {
      "period_start": "2026-06-22",
      "review_volume": 12,
      "average_compound_score": 0.41,
      "average_rating": 4.2,
      "partial_week": false
    }
  ]
}
```

## Products

### `GET /api/products`

Returns the signed-in business's products, each with a review summary:

```json
{
  "data": [
    {
      "id": 25,
      "business_id": 8,
      "name": "Wireless Headphones",
      "platform": "jumia",
      "external_id": "sku-123",
      "external_url": "https://www.jumia.com.ng/product-123.html",
      "summary": {
        "total_reviews": 120,
        "scored_reviews": 118,
        "pending_reviews": 2,
        "label_counts": { "positive": 80, "neutral": 20, "negative": 18 },
        "positive_share": 67.7966,
        "average_compound_score": 0.41,
        "average_rating": 4.2
      }
    }
  ]
}
```

### `POST /api/products`

Creates a product owned by the signed-in business.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `name` | string | Yes | Up to 180 characters |
| `platform` | string | Yes | `manual`, `jumia`, or `other` |
| `external_id` | string or `null` | No | Up to 255 characters |
| `external_url` | string or `null` | No | HTTP/HTTPS URL, up to 2000 characters |
| `business_id` | — | Prohibited | Ownership comes from the token |

Returns `201 Created` with the product object.

### `GET /api/products/{id}`

Returns `200 OK`:

```json
{
  "product": { "id": 25, "business_id": 8, "name": "Wireless Headphones", "platform": "jumia" },
  "business": { "id": 8, "name": "Ada's Shop", "platform": "online_business" },
  "summary": {
    "total_reviews": 120,
    "scored_reviews": 118,
    "pending_reviews": 2,
    "label_counts": { "positive": 80, "neutral": 20, "negative": 18 },
    "positive_share": 67.7966,
    "average_compound_score": 0.41,
    "average_rating": 4.2
  },
  "trend": [],
  "coverage": { "complete_collection": false, "collected_at": null, "as_of": "2026-12-01", "product_count": 1 },
  "outlook": null
}
```

### `PATCH /api/products/{id}`

All fields are optional; unknown ownership is never transferred. Accepted fields:

| Field | Type | Constraints |
| --- | --- | --- |
| `name` | string | Required when present; up to 180 characters |
| `external_url` | string or `null` | HTTP/HTTPS URL, up to 2000 characters |
| `platform` | string | `manual`, `jumia`, or `other` |
| `external_id` | string or `null` | Up to 255 characters |
| `review_history_complete` | boolean | |
| `reviews_collected_at` | date/time or `null` | Cannot be in the future |
| `tracking_enabled` | boolean | |
| `tracking_interval_hours` | integer | `6`, `12`, `24`, or `168` |
| `business_id` | — | Prohibited |

If `review_history_complete` is true, `reviews_collected_at` must be set. Enabling
tracking requires an HTTPS Jumia Nigeria product or review URL (no URL credentials
or non-standard ports). Returns `200 OK` with the updated product object.

### `GET /api/products/{id}/reviews/scoring`

Returns current scoring counts:

```json
{ "product_id": 25, "total_reviews": 120, "scored_reviews": 118, "pending_reviews_count": 2 }
```

### `POST /api/products/{id}/reviews/score-pending`

Scores up to 50 pending reviews for this product. No body. Returns `200 OK` if
complete, or `202 Accepted` if reviews remain pending:

```json
{
  "product_id": 25,
  "scored_reviews_count": 2,
  "pending_reviews_count": 0,
  "scoring_available": true,
  "sentiment_status": "scored",
  "message": null
}
```

If the NLP service is unavailable, the reviews remain saved and the result has
`scoring_available: false`, `sentiment_status: "pending"`, and a message.

### `POST /api/products/{id}/tracking/check`

Schedules an immediate collection check; it does not hold the request open while
the worker collects. Tracking must already be enabled. Returns `202 Accepted`:

```json
{
  "message": "Collection scheduled. The worker will check this product.",
  "product": { "id": 25, "tracking_enabled": true, "tracking_status": "scheduled" }
}
```

If tracking is disabled, returns `422` with a validation error on
`tracking_enabled`.

## Reviews

### `GET /api/reviews`

Returns a Laravel-paginated list of the current business's reviews. Optional
query parameters:

| Parameter | Type | Meaning |
| --- | --- | --- |
| `week_start` | `YYYY-MM-DD` | Monday for the requested week in `Africa/Lagos`; when set, adds `period` and `summary` |
| `metric` | string | `review_volume` (default), `average_compound_score`, or `average_rating` |
| `label` | string | Filter to `positive`, `neutral`, or `negative` scored reviews |
| `product_id` | integer | Filter to an owned product |
| `page` | integer | Page number, minimum 1 |
| `per_page` | integer | Page size, 1–100; defaults to 20 |

The `week_start` parameter must be a Monday. The selected metric controls the
contributing rows (for example, average-rating results exclude reviews without a
star rating); estimated review dates are excluded from weekly drilldowns. `summary`
contains `total_reviews`, `scored_reviews`, `label_counts`,
`average_compound_score`, and `average_rating`.

Example request:

```http
GET /api/reviews?week_start=2026-06-22&metric=average_rating&product_id=25&per_page=10
```

Example response:

```json
{
  "current_page": 1,
  "data": [
    {
      "id": 501,
      "business_id": 8,
      "product_id": 25,
      "source": "jumia_scrape",
      "raw_text": "Great sound quality.",
      "star_rating": 5,
      "reviewed_at": "2026-06-24T10:30:00.000000Z",
      "date_is_estimated": false,
      "product": { "id": 25, "name": "Wireless Headphones" },
      "sentiment_result": {
        "label": "positive",
        "confidence": 0.97,
        "compound_score": 0.75,
        "model_mode": "both_loaded",
        "model_used": "general"
      }
    }
  ],
  "per_page": 10,
  "total": 1,
  "period": {
    "start_date": "2026-06-22",
    "end_date": "2026-06-28",
    "timezone": "Africa/Lagos",
    "metric": "average_rating",
    "estimated_dates_excluded": true
  },
  "summary": {
    "total_reviews": 1,
    "scored_reviews": 1,
    "label_counts": { "positive": 1, "neutral": 0, "negative": 0 },
    "average_compound_score": 0.75,
    "average_rating": 5
  }
}
```

Paginator navigation fields such as `first_page_url`, `next_page_url`, and
`links` are also included. Without `week_start`, the response omits `period` and
`summary`.

### `POST /api/reviews`

Creates one review and attempts sentiment scoring immediately.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `product_id` | integer | Yes | Must belong to the signed-in business |
| `business_id` | integer | Added from token | If supplied, must match the signed-in business |
| `source` | string | Yes | Up to 100 characters |
| `raw_text` | string | Yes | Must contain a non-whitespace character |
| `star_rating` | integer or `null` | No | 1–5 |
| `reviewed_at` | date/time or `null` | No | |
| `date_is_estimated` | boolean | No | Defaults according to the stored model value |
| `source_review_id` | string or `null` | No | Up to 255 characters; used for product-scoped deduplication |

New and successfully scored review: `201 Created`.

```json
{
  "review": { "id": 501, "business_id": 8, "product_id": 25, "source": "jumia_scrape", "raw_text": "Great sound quality.", "star_rating": 5 },
  "sentiment_result": {
    "id": 501,
    "review_id": 501,
    "label": "positive",
    "confidence": 0.97,
    "compound_score": 0.75,
    "model_mode": "both_loaded",
    "model_used": "general"
  },
  "sentiment_status": "scored"
}
```

If NLP is unavailable, the review is still persisted and the API returns
`202 Accepted`, `sentiment_result: null`, `sentiment_status: "pending"`, and a
message. If `source_review_id` already exists for that product, it is not inserted
again; the response has `duplicate_skipped: true` and returns the existing review
(with `200 OK`).

### `POST /api/reviews/batch`

Imports 1–1000 reviews in one request. Each entry uses the same fields and
constraints as `POST /api/reviews`. The API assigns the current `business_id` to
each entry; every `product_id` must belong to that business. If `source_review_id`
is provided, duplicates are skipped per product. The batch is validated before
any rows are written.

Request example:

```json
{
  "reviews": [
    {
      "product_id": 25,
      "source": "jumia_scrape",
      "source_review_id": "review-abc",
      "raw_text": "Great sound quality.",
      "star_rating": 5,
      "reviewed_at": "2026-06-24T10:30:00Z"
    }
  ]
}
```

The service scores at most 50 pending reviews in this request. If more remain
pending or scoring is unavailable, the response is `202 Accepted`; otherwise newly
created rows return `201 Created`, and a fully duplicate/no-change batch returns
`200 OK`.

```json
{
  "saved_reviews_count": 1,
  "duplicate_reviews_skipped": 0,
  "scored_reviews_count": 1,
  "pending_reviews_count": 0,
  "scoring_available": true,
  "sentiment_status": "scored",
  "message": null
}
```

## Outlook forecasts

Outlooks are model-selected review-count and average-rating forecasts with saved
quality metadata. Business and product scopes are separate. Automatic generation
is the recommended mode; refreshes can reuse a recent result when the input data
has not changed.

### `GET /api/businesses/{id}/outlook`

Returns the saved business outlook (`200 OK`). If none exists, returns
`404 Not Found`:

```json
{ "message": "No research outlook generated yet." }
```

### `POST /api/businesses/{id}/outlook/generate`
### `POST /api/products/{id}/outlook/generate`

#### Automatic mode (recommended)

No body is required. An optional `model` may be `"auto"`; optional `refresh` is a
boolean. `as_of` and `complete_collection` are prohibited in automatic mode: the
API derives these from stored coverage metadata.

```json
{ "model": "auto", "refresh": false }
```

#### Explicit research mode

Supply all three fields:

| Field | Type | Required | Allowed values |
| --- | --- | --- | --- |
| `as_of` | `YYYY-MM-DD` | Yes | Today or an earlier date; must not exceed the known collection cutoff |
| `model` | string | Yes | `last_value`, `recent_mean`, `history`, `history_sentiment`, `history_economy`, `history_sentiment_economy` |
| `complete_collection` | boolean | Yes | Whether unobserved weeks in the saved history represent zero reviews |

`as_of` is an input cutoff, not a way to include newer records. Business coverage
is derived from its products when the business has products.

Successful requests return `200 OK`. Representative response:

```json
{
  "schema_version": 1,
  "model": "auto",
  "as_of": "2026-01-29",
  "horizon_weeks": 4,
  "generated_at": "2026-01-29T12:00:00+01:00",
  "status": "ready",
  "scope": "product",
  "business_id": 8,
  "product_id": 25,
  "stale": false,
  "quality": {
    "total_reviews": 120,
    "completed_week_reviews": 100,
    "pending_sentiment_reviews": 2,
    "unknown_weeks": 0,
    "complete_collection_assumed": true
  },
  "method": {},
  "economy": {},
  "targets": {
    "review_count": {
      "status": "ready",
      "forecasts": [
        { "period_start": "2026-02-02", "value": 8.4 },
        { "period_start": "2026-02-09", "value": 8.1 },
        { "period_start": "2026-02-16", "value": 8.3 },
        { "period_start": "2026-02-23", "value": 8.5 }
      ]
    },
    "average_rating": {
      "status": "ready",
      "forecasts": [
        { "period_start": "2026-02-02", "value": 4.1 },
        { "period_start": "2026-02-09", "value": 4.1 },
        { "period_start": "2026-02-16", "value": 4.2 },
        { "period_start": "2026-02-23", "value": 4.2 }
      ]
    }
  }
}
```

Each target can instead have `status: "insufficient_data"` and an empty
`forecasts` array. The top-level response also includes `input_fingerprint` and
`api_model_revision`. A failed or invalid prediction-service response returns
`503` with a `message`; the previously saved outlook is preserved.

## Commercial sales endpoints

These endpoints forecast **gross approved order item value**, excluding freight.
They do not deduct refunds, fees, or costs and are not a profit forecast.

### `GET /api/businesses/{id}/commercial`
### `GET /api/products/{id}/commercial`

Returns a commercial-sales overview. The `status` explains readiness, for example
`no_sales`, `mixed_currencies`, `incomplete_product_coverage`,
`no_common_periods`, `missing_sales_weeks`, `review_coverage_needed`,
`insufficient_data`, `pending_scoring`, or `ready_to_generate`.

```json
{
  "target": "approved_merchandise_value",
  "target_label": "Approved merchandise value",
  "currency": "NGN",
  "history": [
    {
      "period_start": "2025-01-06",
      "merchandise_value": 120000,
      "order_count": 30,
      "text_review_count": 12,
      "scored_review_count": 12,
      "compound_mean": 0.42,
      "negative_share": 0.08
    }
  ],
  "weeks_of_history": 28,
  "minimum_weeks_required": 28,
  "forecast": null,
  "scope": "product",
  "product_count": 1,
  "products_with_sales": 1,
  "meaning": "Gross approved order item value, excluding freight. Refunds, fees and costs are not deducted.",
  "status": "ready_to_generate",
  "data_through": "2025-07-20",
  "stale": true,
  "excluded_partial_product_periods": 0,
  "message": "Sales and review history are available."
}
```

Business-level totals require matching weekly coverage across all products and a
single currency. The API does not automatically convert or add mixed currencies.

### `POST /api/products/{id}/commercial/import`

Imports weekly sales totals for one product. A record's `period_start` must be a
Monday before the current week in `Africa/Lagos`. Each record must be complete;
use explicit zeroes for genuinely inactive weeks. Importing an identical existing
week is idempotent; conflicting existing totals reject the whole transaction.

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `currency` | string | Yes | `NGN`, `BRL`, `USD`, `GBP`, `EUR`, `GHS`, `KES`, or `ZAR` |
| `frequency` | string | Yes | Must be `weekly` |
| `target` | string | Yes | Must be `approved_merchandise_value` |
| `source` | string | Yes | Up to 180 characters |
| `records` | array | Yes | 1–520 records |
| `records[].period_start` | `YYYY-MM-DD` | Yes | Unique Monday, completed week |
| `records[].merchandise_value` | number | Yes | 0–1,000,000,000,000; up to 2 decimal places |
| `records[].order_count` | integer | Yes | 0–1,000,000,000; positive value requires at least one order |
| `business_id`, `product_id` | — | Prohibited | Product is selected by the URL |

Request example:

```json
{
  "currency": "NGN",
  "frequency": "weekly",
  "target": "approved_merchandise_value",
  "source": "Order ledger",
  "records": [
    { "period_start": "2025-07-14", "merchandise_value": "120000.00", "order_count": 30 }
  ]
}
```

Returns the import counts and the updated commercial overview. Newly inserted
records return `201 Created`; a request containing only matching duplicates
returns `200 OK`.

```json
{
  "created": 1,
  "duplicates_skipped": 0,
  "target": "approved_merchandise_value",
  "currency": "NGN",
  "history": [],
  "weeks_of_history": 1,
  "minimum_weeks_required": 28,
  "forecast": null,
  "scope": "product",
  "status": "insufficient_data"
}
```

### `POST /api/businesses/{id}/commercial/generate`
### `POST /api/products/{id}/commercial/generate`

Optional JSON body:

```json
{ "refresh": false }
```

`refresh` is a boolean. `as_of` and `model` are prohibited. The response is the
commercial overview with the forecast populated when generation is ready; if
history or review requirements are not met, `200 OK` returns the applicable
readiness `status` and `message` without contacting the prediction service.
A service failure returns `503`:

```json
{ "message": "The commercial forecasting service is unavailable. Your imported records are saved." }
```

## Legacy business review forecast

These routes remain available for compatibility. The main dashboard uses the
scoped outlook routes above.

### `GET /api/businesses/{id}/forecast`

Returns the saved forecast model (`200 OK`), including `business_id`,
`weeks_of_history`, `insufficient_data`, `sentiment_forecast`, `rating_forecast`,
`volume_forecast`, `metadata`, and `generated_at`.

```json
{
  "business_id": 8,
  "weeks_of_history": 8,
  "insufficient_data": false,
  "sentiment_forecast": {
    "trend_direction": "increasing",
    "projected_values": [0.1, 0.2, 0.3, 0.4],
    "projected_period_starts": ["2026-09-07", "2026-09-14", "2026-09-21", "2026-09-28"]
  },
  "rating_forecast": null,
  "volume_forecast": null,
  "metadata": null,
  "generated_at": "2026-08-31T11:00:00.000000Z"
}
```

If none exists, returns `404` with `{"message":"No forecast generated yet."}`.

### `POST /api/businesses/{id}/forecast/generate`

No body is required. Generates and saves a forecast based on the business review
history; returns the same forecast shape as the GET endpoint. If the NLP service is
unavailable, returns `503`:

```json
{
  "message": "Forecast generation failed because the NLP service is unavailable.",
  "detail": "NLP service is unavailable."
}
```

### `GET /api/businesses/{id}/forecast/accuracy`

Returns evaluation metrics recorded from later observed data:

```json
{
  "metrics": [
    { "metric": "sentiment", "evaluated_points": 12, "mean_absolute_error": 0.18 }
  ]
}
```

An empty `metrics` array means there are no evaluated forecasts yet.
