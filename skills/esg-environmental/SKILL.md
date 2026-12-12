---
name: esg-environmental
description: "Environmental proxies that ERPNext can really measure for an ESG question: electricity, fuel, water and utility spend by month, fuel litres per vehicle and kilometre, expired or near-expiry chemical batches, and why carbon, waste and water figures cannot be stated. Use when the question is about energy use, electricity, fuel, diesel, carbon footprint, emissions, waste, water, packaging or environmental impact."
---
# ESG environmental proxies

## Where the data is
- The dashboard has none: `get_esg_overview.status` is "not_implemented" and `.message` says ESG is not backed by real data. Call `dashboard_snapshot` once to confirm, then use run_pipeline.
- All figures below come from run_pipeline over ERPNext tables the person may read. Use find_tables first.
- Spend: GL Entry (account, debit, credit, posting_date, company, is_cancelled = 0) joined to Account (name, account_type, root_type = Expense). Candidate accounts are those whose names contain Electricity, Power, Fuel, Diesel, Petrol, Water, Gas, Generator, Freight or Vehicle. The chart of accounts decides; list the matching account names to the user rather than assuming.
- Quantities: Purchase Invoice Item (item_code, item_name, qty, uom, amount, expense_account) when the bill is booked against an item with UOM kWh, litre or unit; Vehicle Log (license_plate, date, odometer, last_odometer, fuel_qty, price); Batch (item, batch_id, expiry_date, batch_qty).
- Units: spend in INR, quantity in the UOM of the line, distance in odometer units. Never mix them.
- EMPTY CASE: no matching accounts, no kWh-UOM lines, no Vehicle Log rows means that area is not measured; say so.

## What it means
- Utility spend trend = monthly sum of (debit - credit) on utility accounts. A rise can be tariff, a bigger load, or a billing catch-up; it does not by itself mean higher consumption. Indian commercial tariffs change by state and season.
- Consumption needs quantity. kWh from bills allows energy intensity (kWh per INR crore of revenue or per tonne handled). Without kWh, intensity must be labelled "spend intensity".
- Fuel efficiency = litres / km, where km = odometer minus last_odometer per Vehicle Log row; needs both odometer readings. Rows with a zero or negative distance are data errors.
- Emissions: only estimate if the user supplies an emission factor for the exact fuel or grid; state "estimate = quantity x the factor you gave". Never pick a factor yourself.
- Waste exposure proxy: batches past `expiry_date` with `batch_qty` above 0, valued at stock rate from Stock Ledger Entry or Bin; expired chemicals are disposal and hazardous-waste obligations (Hazardous and Other Wastes Rules, 2016). Near-expiry (within 90 days) is the early warning.
- Water, waste tonnage, recycling, renewable share, packaging recycled share are NOT in ERPNext; say not recorded. Packaging types exist as names only (Packing Type, Packaging Material in jkm_production), not quantities.
- Healthy: stable or falling spend and litres per km; expired stock near zero. Concerning: expired batch value growing, spend jumps without matching sales growth, vehicles with no logs.

## Reading patterns
- Utility spend up while sales flat: efficiency or tariff issue; check the bill quantity if present.
- Fuel litres up but km flat: idling, leakage or logging error; compare per vehicle.
- Expired chemical stock concentrated in few items: over-buying or slow movers; link to inventory ageing.
- Freight spend high versus revenue: consolidating dispatches reduces both cost and transport emissions.
- No Vehicle Log at all: transport fuel is invisible; ask whether logistics is outsourced (then it sits in freight expense).
- A utility account with credits: refunds or reversals; check is_cancelled and the voucher.

## Drill down
GL Entry grouped by account and month for the matching expense accounts; Purchase Invoice by supplier for utility vendors; Purchase Invoice Item by item for kWh or litre quantities; Vehicle Log by license_plate; Batch with Item (item_group) where expiry_date is before today and batch_qty above 0; Stock Ledger Entry or Bin for valuation; Delivery Note count by month for dispatch volume; Cost Center to split by branch or warehouse.

## Answer playbook
- "How much do we spend on electricity/fuel": run_pipeline on GL Entry by utility account and month; give total and the months; say spend not consumption.
- "What is our carbon footprint": decline a number without quantities and a user-given factor; offer to list kWh and litres found (or state none).
- "Fuel efficiency of our vehicles": Vehicle Log litres per km by plate; flag rows with bad odometer.
- "Do we have expired chemicals": Batch query with expiry before today and quantity above 0, by item and value; list top 10.
- "Water or waste": state not recorded in ERPNext; name the input needed (meter readings, disposal manifests).

## Reply shape
Headline: the measured proxy with its figure and unit, or "not measured". Bullets: trend or top item, the data limit, what is refused. Under 150 words. Next action with owner: finance maps utility accounts and books bills with kWh quantity; logistics records Vehicle Log; stores disposes expired batches.

## Grounding
Call `dashboard_snapshot(dashboard="ESG", skill="nakhoda/esg-environmental")` once for instructions and topic data. Topics: `get_esg_overview.status`. Use `section` only for a narrower follow-up. Every figure from a tool result with unit INR or UOM. Name missing accounts or logs as missing. Never invent consumption, emissions, recycling or intensity figures. For proxies, call find_tables then run_pipeline as the same user; do not bypass a permission refusal.
