---
name: customer-actions
description: "The prioritised customer action queue: churn prevention, payment follow-up, re-engagement, upsell and new-customer nurture, the at-risk customer list, and what each action means. Use when the question is about the Actions tab: who should we call, next best action, retain or win back customers, who owes us, upsell targets, what to do about churn."
---
# Actions tab

## Where the data is

Root `customer_intelligence`. Currency `customer_intelligence.base_currency`.

- Queue: `customer_intelligence.next_best_actions`, capped at 100 entries. The true count is `customer_intelligence.next_best_actions_total`.
- Entry fields: `customer_id`, `customer_name`, `clv_tier`, `health_status`, `churn_risk`, `historical_clv`, `predicted_12m_clv`, `outstanding_amount`, `recency_days`, `recommendations`.
- Each recommendation has `action`, `priority`, `description`, `suggestion`.
- First entry: `customer_intelligence.next_best_actions.0`. Its first action: `customer_intelligence.next_best_actions.0.recommendations.0`.
- At-risk list: `customer_intelligence.at_risk_customers`. All High or Critical churn, sorted by `historical_clv`. Fields add `order_count`, `recency_days`, `outstanding_amount`, `churn_score`, `churn_risk`.
- Distributions: `customer_intelligence.summary.churn_risk_distribution` and `customer_intelligence.summary.health_distribution`.
- Server brief: `customer_intelligence.tab_briefs.cust-actions` (queue size, Critical and High counts, the first action).
- Not in the snapshot: action-type counts across all customers. The queue shown is capped at 100, high priority first. For a count of one action type, use run_pipeline.
- Empty case: `next_best_actions_total` of 0 means no customer trips any rule.

## What it means

The five rules, applied per customer from the scored row:
- CHURN_PREVENTION (High priority): churn risk High or Critical. Bands: Low below 30, Medium 30 to 50, High 50 to 70, Critical 70 or more.
- PAYMENT_FOLLOW_UP: any `outstanding_amount` above 0. High priority when it is more than twice the customer's average order value, else Medium.
- `outstanding_amount` is all open balance, including invoices not yet due. It does not mean overdue. Check `due_date` before dunning.
- RE_ENGAGEMENT (High): no purchase for over 60 days and tier Silver or above, so valuable and silent.
- UPSELL_OPPORTUNITY (Medium): tier Gold, Platinum or Diamond and health Healthy or Excellent. Health rarely reaches Healthy on this scale, so few upsell entries appear.
- NEW_CUSTOMER_NURTURE (Medium): 2 or fewer orders and last purchase under 60 days ago.
- Ordering: entries with any High action first, then by number of recommendations.
- The money fields show what is at stake. Churn and re-engagement put `historical_clv` at risk. Payment follow-up puts `outstanding_amount` at risk. Upsell and nurture concern `predicted_12m_clv`.
- 60 days of silence is long for a weekly buyer and short for a seasonal one. The churn score judges against the customer's own cycle, so prefer it over `recency_days` alone.
- Priorities are rule labels, not probabilities. Two High actions on one customer means two rules fired, not that the risk is double.

## Reading patterns

- Many PAYMENT_FOLLOW_UP entries with Low churn: routine open invoices. List only those past `due_date`.
- Critical churn with high `historical_clv` and large `outstanding_amount`: the most dangerous combination, since exposure is credit plus lost sales. Escalate to the owner.
- High or Critical churn but small `recency_days`: the score is driven by balances or order-size decline, not silence. Ask why spend fell.
- RE_ENGAGEMENT customers with an outstanding balance: collect before discounting.
- High `next_best_actions_total` relative to buyers: the rules fire on most customers. Triage by value, not by count.
- Few UPSELL entries: not a lack of opportunity but the Healthy gate. Pick Gold and above with Low churn and good recency by query.
- Large NEW_CUSTOMER_NURTURE list: strong new-customer inflow. See customer-cohorts for retention.
- A customer with both CHURN_PREVENTION and PAYMENT_FOLLOW_UP: collect first, then re-engage. Offering terms to a late payer worsens exposure.

## Drill down

- Customer: `customer_name`, `account_manager`, `mobile_no`, `email_id`.
- Sales Invoice: `customer`, `outstanding_amount`, `due_date`, `posting_date`, `base_net_total`, `docstatus = 1`, `is_return = 0`.
- Overdue balance per customer is `outstanding_amount` where `due_date` is before today.
- Payment Entry: `party`, `posting_date`, `paid_amount`.
- Quotation: `party_name`, `status`, for open quotes to an at-risk customer.
- Overdue recipe: Sales Invoice where `outstanding_amount > 0` and `due_date` is before today, grouped by `customer`, with the oldest `due_date`.

## Answer playbook

- "Who should we call first?": from `at_risk_customers`, the top five by `historical_clv`. Give name, value, recency, outstanding and churn risk. Say why that order.
- "How many customers need action?": `next_best_actions_total`, then Critical and High counts from `summary.churn_risk_distribution`.
- "Who owes us money and is at risk?": entries with PAYMENT_FOLLOW_UP and churn High or Critical, sorted by `outstanding_amount`. Confirm overdue via query.
- "Who can we upsell?": query for tier Gold or above, churn Low, recent purchases. The queue alone is thin.
- "What does a CHURN_PREVENTION action mean?": the rule, plus the suggestion text from the entry.
- "Which actions are overdue to be taken?": the queue has no owner or date. Say so, and propose logging each call as a ToDo on the Customer.

## Reply shape

Headline: queue size and the Critical count. Bullets: three named accounts with the action, money at stake and recency, the payment exposure, and a caveat on the capped list. Under 150 words. Action: "Account managers: log a call for each Critical account on the Customer record. Accounts: send statements for overdue balances."

## Grounding

Call `dashboard_snapshot(dashboard="Customer", skill="nakhoda/customer-actions")` once for instructions and topic data. Topics: `customer_intelligence.next_best_actions`, `customer_intelligence.at_risk_customers`. Use `section` only for a narrower follow-up. Every figure comes from a tool result. State that the queue is capped at 100 when listing. Do not claim an invoice is overdue without checking its due date.
