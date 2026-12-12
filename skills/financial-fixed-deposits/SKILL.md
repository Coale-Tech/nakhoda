---
name: financial-fixed-deposits
description: "Fixed deposits inside the Financial dashboard Cash Flow tab: FD balance and share of cash, placements and releases by month, sweep account, bank reference numbers, interest booked and yield. Use when the question is about fixed deposits, FD interest or yield, sweep or auto-release, TDS on FD interest, or how much cash is locked in deposits."
---
# Financial Fixed Deposits

## Where the data is
INR, root `financial_intelligence.cash_flow.fixed_deposits` (null when no account whose name starts "Fixed Deposit" holds a balance).
- `balance`, `pct_of_cash` (share of `cash_flow.total_cash`.
  - Above 100 means other cash accounts are negative), `accounts` [{account, account_name, balance}].
- `window_months` (12): the activity window.
- `placed`, `released`, `placement_count`, `release_count`, `avg_ticket` (placed / placement_count), `last_placement`, `last_release`.
- `monthly` [{period, placed, released, net, closing}]: months with activity only.
  - Closing is walked back from today's balance.
- `swept_with`: up to 3 counterpart accounts, usually the operating current account, which shows how the deposit is funded and released.
- `recent_activity` last 12 [{posting_date, voucher_no, amount, direction placement|release, reference}]: `reference` is the bank deposit or sweep number pulled from journal remarks (10+ digits), null if none quoted.
- `interest_booked_fy`: interest income booked this fiscal year to accounts named like interest on deposit or FD. `interest_accrued`: balance on an interest receivable asset account.
  - `fiscal_year`: the FY label used.
  - `yield_pct`: interest booked in the 12-month window divided by average monthly closing balance.
- Not in the data: maturity date, tenor, contracted rate, lien or margin-money marking. ERPNext has no deposit model, so never state a maturity or rate.

## What it means
- A FD is cash-like but not liquid: it is excluded from `liquid_cash` and runway.
  - If it sits on a sweep facility it is callable the same day, and many placements and releases (hundreds a year) is the signature of a sweep, not of discrete term deposits.
- Large `placed` and `released` of similar size with small net change: an automated sweep moving surplus in and out.
  - The balance is a buffer, not a locked reserve.
- `yield_pct` under 3 is the page's flag "check interest posting".
  - Sweep FDs often earn about 3 to 6.5%, so a yield well below the bank's rate means interest is posted elsewhere (to the bank account, as a lump sum at year end) or not at all.
- Interest is taxable income and banks deduct TDS under Section 194A (threshold per bank per year.
  - Form 26AS and AIS show it).
  - The TDS receivable account should be claimed in the return; missing TDS entries mean an unclaimed credit.
- Accrued interest at year end should be booked even if the bank pays at maturity (accrual basis).
  - `interest_accrued` of 0 with a large balance suggests it is not being accrued.

## Reading patterns
- Balance more than 100% of total cash while bank is negative: the company is running an overdraft or sweep-funded current account backed by FDs.
  - Flag the interest-rate spread (overdraft cost vs FD yield).
- Releases exceeding placements recently: the buffer is being drawn down to fund operations.
  - Pair with `net_burn_rate`.
- Placements rising: surplus cash is building, or money is parked rather than used to pay overdue payables.
- Yield low and interest_booked_fy tiny relative to balance: bookkeeping gap, ask accounts to post bank interest credits.
- `last_placement` and `last_release` on the same date: intraday sweep, ordinary behaviour.
- Single large release in `recent_activity` just before a big supplier payment: the FD is functioning as designed.
- `swept_with` shows an account the user does not recognise: check Account tree and bank mapping.

## Drill down
- GL Entry joined to Account where account_name like "Fixed Deposit%": voucher_type, voucher_no, debit, credit, remarks, against.
- Journal Entry (voucher_no from `recent_activity`): the deposit and sweep vouchers with narration and bank reference.
- GL Entry on accounts named like "Interest on FD", "Interest on Deposit", "TDS Receivable": by fiscal year.
- Bank Account and Bank Guarantee (fixed_deposit_number) if FDs are held as margin money.
- Account (is_group 0, root_type Asset) to see how the FD ledger is named.

## Answer playbook
- "How much is in fixed deposits?": fetch `financial_intelligence.cash_flow.fixed_deposits`.
  - Give balance, pct_of_cash, and that it is excluded from liquid cash.
- "Are we earning enough on FDs?": `yield_pct`, `interest_booked_fy`, `fiscal_year`.
  - Compare with a typical 3 to 6.5% and flag low as a posting check, not as proof of low earnings.
- "Is this a sweep?": `placement_count`, `release_count`, `swept_with`, `avg_ticket`.
  - Many small movements with a current-account counterpart means sweep.
- "When do the FDs mature?": say maturity is not recorded in the ledger.
  - Ask for the bank statement or deposit advice.
- "How are FDs moving?": `monthly` last 6 rows, net and closing.

## Reply shape
Headline: FD balance and its share of cash. 3-4 bullets: sweep or term behaviour, last 6 months net movement, interest booked and yield with the caveat, what is not known (maturity). Under 150 words. One action with owner, for example "Accounts to post bank interest credits and TDS entries on the FD account for the year and confirm accruals."

## Grounding
Call `dashboard_snapshot(dashboard="Financial", skill="nakhoda/financial-fixed-deposits")` once for instructions and topic data. Topics: `financial_intelligence.cash_flow`. Use `section` only for a narrower follow-up. Report only ledger-derived facts. Say plainly that tenor, maturity and contracted rate are not available. If the section is empty, say no fixed deposit account carries a balance.
