---
name: tax-gst
description: "Output GST on sales, input GST on purchases, net GST payable, effective rate, CGST/SGST/IGST split and HSN-wise tax. Use when the question is about the GST tab: how much GST we charge or pay, net GST, effective tax rate, interstate versus intrastate mix, a month's GST, HSN code rates."
---
# GST Tab: Output, Input, Net and HSN

## Where the data is
Fetch `dashboard_snapshot(dashboard="Tax", section=...)`:
- `tax_intelligence.gst_summary`: one row per month with `month` (YYYY-MM), `cgst`, `sgst`, `igst`, `total_revenue` (net of GST), `invoice_count`. Output tax on submitted Sales Invoices, credit notes netted.
- `tax_intelligence.input_tax`: same shape with `total_purchase` instead of `total_revenue`. Input tax on submitted Purchase Invoices, plain heads only (reverse charge heads are separate).
- `tax_intelligence.net_gst`: sum of output minus sum of input over the window. `tax_intelligence.effective_tax_rate`: output tax divided by `total_revenue`, in percent.
- `tax_intelligence.total_revenue` with `total_revenue_label` (window text) and `total_revenue_basis` (net of GST, so it differs from the Financial dashboard, which uses ledger income).
- `tax_intelligence.hsn_summary`: top 10 HSN by revenue: `hsn_code`, `revenue`, `actual_gst`, `effective_gst_rate`, `invoice_count`. GST is allocated to each line pro rata from the invoice tax total.
- `tax_intelligence.tax_cash_outlook.gst_periods`: per month `output_tax`, `input_tax`, `net_payable` (clamped at 0), `due_date`, `filing_state` (filed, not_filed, not_logged), `overdue`.
- `tax_intelligence.tab_briefs.gst.headline` is written from the 2A/2B angle. The GST tab strip shows net GST, credit used, IRN coverage and match rate.
The latest month is usually partial (still accruing). Amounts are INR. An empty `gst_summary` means no GST invoices in the window, not zero tax.

## What it means
- Component amounts and effective rates describe booked tax, not the statutory rate for an HSN. Compare invoice tax templates, place of supply, exemptions, returns and the applicable official notification with the Tax Accountant. Do not infer interstate sales share from IGST share.
- `net_gst` is a books-based output-minus-input estimate. A negative amount is not proof of an eligible refund or usable credit.
- Confirm return deadlines and filing restrictions on the GST portal for the company, period and filing frequency; the dashboard calendar is only a planning assumption.

## Reading patterns
- Output tax down while `invoice_count` flat: lower rates or more exempt supplies, not fewer sales.
  - compare `effective_tax_rate` by month.
- Input tax rising faster than output tax: credit accumulating.
  - check `tax-itc` for utilisation and whether suppliers have filed.
- IGST rising as a share: more interstate or export business; check place-of-supply on Sales Invoice.
- One HSN with revenue large and `actual_gst` zero: nil-rated or export line; confirm LUT or exemption on file.
- `total_purchase` far above `total_revenue` for a month: stocking up ahead of sales.
  - net GST will be low or negative that month.

## Drill down
- Sales Invoice: `posting_date`, `customer`, `gst_category`, `place_of_supply`, `base_net_total`, `base_grand_total`, `base_total_taxes_and_charges`, `docstatus`=1. Group by month, `gst_category` or customer.
- Sales Invoice Item: `gst_hsn_code`, `base_net_amount`, `item_tax_template`; join `parent` to Sales Invoice `name`, selecting uniquely named parent `company`, `posting_date`, `docstatus` and filtering submitted headers in the requested window. Group line values by HSN.
- Sales Taxes and Charges / Purchase Taxes and Charges: `account_head`, `gst_tax_type`, `base_tax_amount`; constrain `parenttype` and `parentfield="taxes"`, join `parent` to the matching submitted invoice header. Sum child tax amounts, never repeat header totals per tax row.
- Purchase Invoice: `supplier`, `supplier_gstin`, `base_net_total`, `base_total_taxes_and_charges`, `company`, `posting_date`, `docstatus`=1.

## Answer playbook
- "How much GST do we owe?": `net_gst` and the unfiled rows of `tax_cash_outlook.gst_periods` (sum `net_payable` where `filing_state` is not filed).
  - name the due dates.
- "Why is our effective rate X%?": fetch `hsn_summary`.
  - list codes whose `effective_gst_rate` differs from the headline.
  - say what that implies.
- "GST for month M": pick the row from `gst_summary` and `input_tax`, show output, input, net.
- "Interstate share?": IGST share is tax-component mix only; use invoice place-of-supply data and reviewed classifications for a sales-value split.
- "Which HSN pays most GST?": sort `hsn_summary` by `actual_gst`; note it is a top 10 by revenue, not complete.

## Reply shape
Headline with net GST and the window, then bullets: output, input, effective rate, one anomaly. Under 150 words. Next action with owner: for example Tax Accountant to review items with an off-slab rate in Item Tax Template.

## Grounding
Call `dashboard_snapshot(dashboard="Tax", skill="nakhoda/tax-gst")` once for instructions and topic data. Topics: `tax_intelligence.gst_summary`, `tax_intelligence.input_tax`, `tax_intelligence.net_gst`, `tax_intelligence.hsn_summary`. Use `section` only for a narrower follow-up. Every figure from a tool result, window stated. If `gst_summary` or `input_tax` is empty say so. Never infer a rate that the payload does not give.
