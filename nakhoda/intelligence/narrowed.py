# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Wide DocType tables as one leaf, and column pruning before compilation.

`t("Sales Invoice")` is a ~266-column table. Ibis plans every relation as a
`Select` that names every column of its parent, so a plain
`filter -> group_by -> aggregate` over it costs ~0.4 s to compile (vs ~0.05 s over
the 7 columns it reads) and ships 5-12 KB of SQL naming columns nobody uses. A
dashboard compiles 10-35 such queries, which was most of its cold time.

* `NarrowedTable` is a leaf whose schema is only the columns the caller may read
  (the column permission boundary), compiled as `SELECT <those columns> FROM tabX`.
* `prune_columns` rewrites one expression just before compilation so each
  `NarrowedTable` selects only the columns the query reaches, dropping unused
  `mutate` pass-through columns on the way. It changes nothing about which rows or
  which output columns the query returns; anything it cannot prove (unknown
  relation types, a changed output schema, any error) falls back to the original.
"""

from __future__ import annotations

import ibis.expr.operations as ops
from ibis.common.graph import Graph
from ibis.expr.operations.relations import DatabaseTable


class NarrowedTable(DatabaseTable):
    """A database table whose schema is only the columns the caller may read.

    Its compiler must be one made by `narrowing`; every connection
    `ibis_source.connection()` opens is.
    """


class NarrowedTablesMixin:
    """Compiler mixin: a `NarrowedTable` selects its columns by name."""

    def visit_NarrowedTable(self, op, *, name, schema, source, namespace):
        import sqlglot as sg

        table = sg.table(name, db=namespace.database, catalog=namespace.catalog, quoted=self.quoted)
        return sg.select(*[sg.column(c, quoted=self.quoted) for c in schema.names], copy=False).from_(
            table, copy=False
        )


def narrowing(compiler_cls):
    """`compiler_cls` able to compile a `NarrowedTable`."""
    return type(f"Narrowed{compiler_cls.__name__}", (NarrowedTablesMixin, compiler_cls), {})()


# Relations whose output columns are exactly what their own explicit expressions (or,
# for the pass-through ones, their parent) provide. Any other relation (Distinct,
# Union, DropColumns, FillNull, ...) depends on every column of its input, so its
# inputs are never pruned.
_PASSTHROUGH = (ops.Filter, ops.Sort, ops.Limit, ops.SelfReference, ops.JoinReference)


def _fields_on(values, rels):
    """`{rel: {column names read from it}}` over the value expressions `values`."""
    found: dict = {rel: set() for rel in rels}
    for value in values:
        for field in value.find(ops.Field):
            if field.rel in found:
                found[field.rel].add(field.name)
    return found


def _demand(root: ops.Relation) -> dict:
    """Columns each relation must still produce: consumers first, union over consumers."""
    graph, _ = Graph.from_bfs(root).toposort()
    relations = [n for n in graph if isinstance(n, ops.Relation)]
    need: dict = {n: set() for n in relations}
    need[root] = set(root.schema.names)

    def everything(rel):
        need[rel] |= set(rel.schema.names)

    # A relation inside a subquery expression is read whole, wherever it is used.
    for node in graph:
        if isinstance(node, ops.Subquery):
            everything(node.rel)

    for node in reversed(relations):
        want = need[node]
        if isinstance(node, ops.Project):
            keep = [v for k, v in node.values.items() if k in want] or list(node.values.values())[:1]
            need[node.parent] |= _fields_on(keep, [node.parent])[node.parent]
        elif isinstance(node, ops.Aggregate):
            exprs = [*node.groups.values(), *node.metrics.values()]
            need[node.parent] |= _fields_on(exprs, [node.parent])[node.parent]
        elif isinstance(node, ops.JoinChain):
            keep = [v for k, v in node.values.items() if k in want] or list(node.values.values())[:1]
            exprs = [*keep, *(p for link in node.rest for p in link.predicates)]
            for rel, names in _fields_on(exprs, node.tables).items():
                need[rel] |= names
        elif isinstance(node, (ops.Filter, ops.Sort, ops.Limit)):
            exprs = list(getattr(node, "predicates", ())) + [k for k in getattr(node, "keys", ())]
            need[node.parent] |= want | _fields_on(exprs, [node.parent])[node.parent]
        elif isinstance(node, (ops.SelfReference, ops.JoinReference)):
            need[node.parent] |= want
        else:
            for child in node.__children__:
                if isinstance(child, ops.Relation):
                    everything(child)
    return need


def prune_columns(expr):
    """`expr` with every `NarrowedTable` cut to the columns its query reaches.

    Returns `expr` itself whenever nothing can be pruned or the rewrite cannot be shown
    to leave the output schema untouched.
    """
    try:
        root = expr.op()
        if not isinstance(root, ops.Relation) or not root.find(NarrowedTable):
            return expr
        need = _demand(root)

        def rewrite(node, kwargs):
            args = kwargs if kwargs else None
            want = need.get(node)
            if isinstance(node, ops.Field) and args and args["name"] not in args["rel"].schema:
                # Read only by a projection value that is about to be dropped.
                return node
            if isinstance(node, NarrowedTable) and want is not None:
                names = [c for c in node.schema.names if c in want] or node.schema.names[:1]
                if len(names) < len(node.schema):
                    from ibis import schema

                    return NarrowedTable(
                        name=node.name,
                        schema=schema({c: node.schema[c] for c in names}),
                        source=node.source,
                        namespace=node.namespace,
                    )
                return node
            if want is not None and isinstance(node, (ops.Project, ops.JoinChain)):
                values = (args or {}).get("values", node.values)
                keep = {k: v for k, v in values.items() if k in want} or dict(list(values.items())[:1])
                if len(keep) < len(values):
                    args = {**(args or {a: getattr(node, a) for a in node.__argnames__}), "values": keep}
            return node.__recreate__(args) if args else node

        pruned = root.replace(rewrite)
        if pruned is root or list(pruned.schema.items()) != list(root.schema.items()):
            return expr
        return pruned.to_expr()
    except Exception:
        return expr
