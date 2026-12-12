---
name: ml-model-health
description: "The Machine Learning (model health) dashboard: the seven models (sales forecast, demand forecast, lead conversion, ledger anomaly, payment model, product recommendations, customer segmentation), their state, method, rows and quality figure, and how far to trust each. Use when the question is about model status, accuracy, forecast error, which models are trained or blocked, whether a model is reliable, or what a model does."
---
# ML Model Health

## Where the data is
Root `model_health` (needs read permission on Nakhoda Intelligence Settings; otherwise the snapshot returns a permission error, say the user cannot view it).
- `trained` (count of models in state trained), `total` (7).
- `models` [{key, label, kind, trainer, gate, trained_at, state, method, rows, quality, detail}].
  - Use `model_health.models.0` for one row.
- `state`:
  - `trained`: the trainer ran successfully just now (see the trained_at caveat).
  - `blocked_on_data`: not enough source data; `detail` holds the message, `gate` states the minimum.
  - `error`: the trainer raised; `detail` holds the exception text.
  - `never_trained`: the trainer returned nothing.
- `trained_at`: the time of this health check, not a past training run.
  - There is no training history or schedule in the payload.
- `rows`: model-specific, so read it with `method`:
  - sales_forecast: number of forecast rows produced (the horizon), not training data size.
  - demand_forecast: items analysed. lead_conversion: closed leads used. gl_anomaly: ledger entries scanned.
  - payment_model: training samples. product_recommendations: transactions. customer_segmentation: customers.
- `quality`: text such as "Forecast error 68.5% over 537 days" or "rule-based scorer; no test set or accuracy metric".
- `libraries` {pandas, numpy, scikit-learn, statsmodels, prophet: version or null} and `libraries_missing` (see ml-data-dependencies).

## What it means
- Only the sales forecast reports a measured accuracy, sMAPE (symmetric mean absolute percentage error, range 0 to 200%, lower is better) computed in-sample: the fitted trend line against actual daily sales (not a held-out test, so real future error is usually worse).
  - Under about 20% is good, 20 to 40% acceptable, above 50% means the daily point forecast is unreliable.
    - Use its band and weekly totals, not single days.
  - Daily invoices for a B2B trader are lumpy (bulk orders), so 40 to 70% is common and does not mean the code is broken.
- The method is a closed-form linear trend over daily sales (flat mean below 7 days of history, nothing below 2 days). It does not model seasonality or promotions.
- lead_conversion and payment_model are weighted rule scores (hand-set weights), not trained classifiers, and report no accuracy.
  - Call them heuristics.
- gl_anomaly flags z-score outliers against the ledger distribution.
  - "N flagged" is a review list, not confirmed errors.
- demand_forecast: weighted 3-month average with trend per item.
  - The quality text counts items to reorder now and to monitor.
- product_recommendations: co-occurrence pairs from invoices with 2 or more lines.
  - Pair rules need at least 3 co-occurrences.
- customer_segmentation: RFM quintiles (recency, frequency, monetary), always computable.
- Gates: lead model needs 50 or more won and 50 or more lost leads.
  - Ledger anomaly needs 500 or more entries.
  - Recommendations need 10 or more multi-line invoices.
  - Demand needs item sales within 24 months.

## Reading patterns
- `trained` below `total`: read each blocked model's `detail` for the missing data volume.
- All 7 trained but `quality` of the forecast is poor: availability is not accuracy.
  - Say the model runs but is weak.
- `blocked_on_data` for lead_conversion: too few closed leads.
  - The cure is data entry discipline (status won/lost), not code.
- `error` states: usually a missing table or permission; quote the detail verbatim.
- High forecast error with low rows: short history; wait for more days.
- Anomaly count very high: threshold too loose or ledger noisy (many small journal entries).
  - Inspect samples before acting.
- Recommendations with few rules but many transactions: orders are single-item, so cross-sell signal is weak.
- Segmentation with one dominant segment: customer base is homogeneous or data is thin.

## Drill down
- Sales Invoice (docstatus 1): daily grand_total by posting_date, to compare with the forecast.
- Sales Invoice Item: item_code qty by month for demand.
- Lead (status Converted/Lost counts); Quotation for conversion.
- GL Entry (posting_date, account, debit, credit) for anomaly review.
  - Payment Entry for payment behaviour.
  - Customer for segments.

## Answer playbook
- "Are our models healthy?": fetch `model_health`; give `trained` of `total`, list any non-trained with detail.
- "How accurate is the sales forecast?": `model_health.models` row with key sales_forecast.
  - Quote `quality` and say what sMAPE means.
  - Note it is the only measured accuracy.
- "Why is a model blocked?": that row's `gate` and `detail`; give the data volume needed.
- "Can I trust the lead score?": it is a weighted rule score with no test set; use it to rank, not to predict.
- "What does model X do?": method, rows meaning and gate from the rules above.

## Reply shape
Headline: models trained out of total and the main weakness (for example forecast error). 3-4 bullets: accuracy of the forecast, heuristic models without accuracy, any blocked or errored model with reason, one data action. Under 150 words. One concrete action with owner, for example "Sales ops to record won or lost status on every closed lead so the lead model can pass its data gate."

## Grounding
Call `dashboard_snapshot(dashboard="ML", skill="nakhoda/ml-model-health")` once for instructions and topic data. Topics: `model_health.models`. Use `section` only for a narrower follow-up. Quote method, rows and quality exactly as returned and explain what rows counts for that model. Do not claim an accuracy that is not in `quality`. Say that trained_at is the check time. Never invent training dates or metrics.
