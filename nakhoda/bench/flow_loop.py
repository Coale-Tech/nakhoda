# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The gate for moving Ask onto Flow (`docs/adr/0002-ai-on-flow.md`): the Nakhoda Analyst's
tool loop, scored with the same questions, gold data and grader as the published single-shot
95.8% (`00-REPORT.md` §6.2).

    python -m nakhoda.bench.flow_loop --model chatgpt/gpt-5.6-terra [--set frozen|full] [--limit N] [--workers 4]

Same instructions and tool schemas as `nakhoda.ai.analyst` (read from it, not copied). What
differs from the live agent, on purpose:
- Flow's daemon is not in the loop; litellm is. The daemon is plumbing and is verified apart.
- `find_tables` hands back the frozen benchmark context instead of running retrieval, so the
  model sees what the published run saw. Retrieval is measured on its own.
- `find_verified_query` never matches; the benchmark has no verified queries.
- `run_pipeline` compiles against the DuckDB fixture, with no Frappe permission check.

The artifact graded is the last pipeline that ran without error.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from nakhoda.ai import analyst
from nakhoda.bench import grade as grading
from nakhoda.bench.__main__ import FIXTURES, _contexts, _ordered, _questions, report
from nakhoda.bench.driver import grammar

MAX_TURNS = 12
TOOLS = [analyst.find_verified_query, analyst.find_tables, analyst.run_pipeline]


def _schemas() -> list[dict]:
	return [
		{
			"type": "function",
			"function": {"name": t.name, "description": t.description, "parameters": t.parameters},
		}
		for t in TOOLS
	]


def ask(model: str, question: str, context: str, resolve) -> dict:
	"""One question through the loop. Returns the artifact, the turns used and the calls made."""
	import litellm

	from nakhoda.engine.operations import compile_pipeline

	messages = [
		{"role": "system", "content": analyst.INSTRUCTIONS.format(grammar=grammar())},
		{"role": "user", "content": question},
	]
	artifact, calls, answer, turns = None, [], "", 0
	for _ in range(MAX_TURNS):
		turns += 1
		reply = (
			litellm.completion(model=model, messages=messages, tools=_schemas(), timeout=240)
			.choices[0]
			.message
		)
		messages.append(reply.model_dump(exclude_none=True))
		if not reply.tool_calls:
			answer = reply.content or ""
			break
		for call in reply.tool_calls:
			args = json.loads(call.function.arguments or "{}")
			name = call.function.name
			calls.append(name)
			if name == "find_verified_query":
				result = {"matched": False}
			elif name == "find_tables":
				result = context
			else:
				try:
					df = compile_pipeline(args["operations"], resolve).to_pandas()
					result = {"columns": list(df.columns), "row_count": len(df)} | {
						"rows": json.loads(
							df.head(analyst.MODEL_ROWS).to_json(orient="records", date_format="iso")
						)
					}
					artifact = args["operations"]
				except Exception as exc:
					result = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
			messages.append(
				{
					"role": "tool",
					"tool_call_id": call.id,
					"content": result if isinstance(result, str) else json.dumps(result, default=str),
				}
			)
	return {"artifact": artifact, "turns": turns, "calls": calls, "answer": answer}


def main(argv: list[str] | None = None) -> int:
	import duckdb
	import ibis

	parser = argparse.ArgumentParser(prog="nakhoda.bench.flow_loop")
	parser.add_argument("--model", required=True)
	parser.add_argument("--set", choices=tuple(FIXTURES), default="frozen")
	parser.add_argument("--limit", type=int, default=0)
	parser.add_argument("--workers", type=int, default=4)
	parser.add_argument("--run", default="/tmp/nakhoda-flow-bench")
	# A subscription model stops at its usage limit; resume re-asks only what errored.
	parser.add_argument("--resume", action="store_true")
	args = parser.parse_args(argv)

	fixture = FIXTURES[args.set] / "erp.duckdb"
	context = _contexts(args.set, ("B_semantic",))["B_semantic"]
	con = duckdb.connect(str(fixture), read_only=True)
	ibis_con = ibis.duckdb.connect(str(fixture), read_only=True)
	questions = _questions(args.set)[: args.limit or None]

	def one(q: dict) -> dict:
		base = {"qid": q["id"], "arm": "B_semantic", "target": "ops", "tier": "default"}
		try:
			return base | ask(args.model, q["q"], context, ibis_con.table)
		except Exception as exc:
			return base | {
				"artifact": None,
				"turns": 0,
				"calls": [],
				"err": f"{type(exc).__name__}: {str(exc)[:200]}",
			}

	run = Path(args.run)
	run.mkdir(parents=True, exist_ok=True)
	kept = {}
	if args.resume and (run / "records.json").exists():
		kept = {r["qid"]: r for r in json.loads((run / "records.json").read_text()) if not r.get("err")}
	with ThreadPoolExecutor(max_workers=args.workers) as pool:
		fresh = {r["qid"]: r for r in pool.map(one, [q for q in questions if q["id"] not in kept])}
	records = [kept.get(q["id"]) or fresh[q["id"]] for q in questions]
	(run / "records.json").write_text(json.dumps(records, indent=1, default=str))
	gold = {q["id"]: con.execute(q["sql"]).df() for q in questions}
	graded = grading.grade(records, gold, con, ibis_con.table, ordered_ids=_ordered(args.set))
	(run / "graded.json").write_text(json.dumps(graded, indent=1))
	report(graded)
	turns = [r["turns"] for r in records]
	print(
		f"\nturns per question: mean {sum(turns) / len(turns):.1f}, max {max(turns)}; failed calls {sum(1 for r in records if r.get('err'))}"
	)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
