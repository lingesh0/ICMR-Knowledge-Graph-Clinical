"""Graph storage behind one interface.

* LocalGraphStore - networkx MultiDiGraph persisted as gzipped JSON. Zero infrastructure:
  used for tests, CI, laptops and the interview demo.
* Neo4jGraphStore - production backend (graph/neo4j_store.py). Same write API, plus Cypher.

Every node carries: id, labels (list), and flat properties (Neo4j-compatible primitives).
"""
from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Protocol

import networkx as nx


class GraphStore(Protocol):
    def upsert_nodes(self, nodes: Iterable[dict]) -> None: ...
    def upsert_edges(self, edges: Iterable[tuple[str, str, str, dict]]) -> None: ...
    def stats(self) -> dict: ...
    def node(self, nid: str) -> dict | None: ...
    def neighbors(self, nid: str, rel: str | None = None, direction: str = "out") -> list[tuple[str, dict]]: ...
    def nodes_by_label(self, label: str) -> list[dict]: ...
    def save(self) -> None: ...


class LocalGraphStore:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.g = nx.MultiDiGraph()
        self._by_label: dict[str, set[str]] = defaultdict(set)

    # ---------------------------------------------------------------- writes
    def upsert_nodes(self, nodes: Iterable[dict]) -> None:
        for n in nodes:
            nid = n["id"]
            if nid in self.g:
                cur = self.g.nodes[nid]
                cur["labels"] = sorted(set(cur["labels"]) | set(n.get("labels", [])))
                for k, v in n.items():
                    if k not in ("id", "labels") and v not in (None, "", []):
                        cur[k] = v
            else:
                self.g.add_node(nid, **{k: v for k, v in n.items() if k != "id"})
            for lb in n.get("labels", []):
                self._by_label[lb].add(nid)

    def upsert_edges(self, edges: Iterable[tuple[str, str, str, dict]]) -> None:
        for src, rel, dst, props in edges:
            if self.g.has_edge(src, dst, key=rel):
                d = self.g.edges[src, dst, rel]
                d["weight"] = d.get("weight", 1) + props.get("weight", 1)
                ev = d.get("evidence", [])
                for e in props.get("evidence", []):
                    if e not in ev and len(ev) < 25:
                        ev.append(e)
                d["evidence"] = ev
            else:
                self.g.add_edge(src, dst, key=rel, rel=rel, **{"weight": 1, **props})

    # ---------------------------------------------------------------- reads
    def node(self, nid: str) -> dict | None:
        return {"id": nid, **self.g.nodes[nid]} if nid in self.g else None

    def nodes_by_label(self, label: str) -> list[dict]:
        return [{"id": i, **self.g.nodes[i]} for i in sorted(self._by_label.get(label, ()))]

    def neighbors(self, nid: str, rel: str | None = None, direction: str = "out") -> list[tuple[str, dict]]:
        if nid not in self.g:
            return []
        it = self.g.out_edges(nid, keys=True, data=True) if direction == "out" else self.g.in_edges(nid, keys=True, data=True)
        res = []
        for s, d, k, data in it:
            if rel is None or k == rel:
                res.append((d if direction == "out" else s, data))
        return res

    def stats(self) -> dict:
        labels = Counter()
        for _, d in self.g.nodes(data=True):
            labels[d["labels"][0] if d.get("labels") else "?"] += 1
        stacked = Counter(lb for _, d in self.g.nodes(data=True) for lb in d.get("labels", [])[1:])
        rels = Counter(k for _, _, k in self.g.edges(keys=True))
        return {"nodes": self.g.number_of_nodes(), "relationships": self.g.number_of_edges(),
                "nodes_by_label": dict(labels.most_common()), "statement_sublabels": dict(stacked.most_common()),
                "relationships_by_type": dict(rels.most_common())}

    # ---------------------------------------------------------------- persistence
    def save(self, path: Path | None = None) -> None:
        path = path or self.path
        path.parent.mkdir(parents=True, exist_ok=True)
        data = nx.node_link_data(self.g, edges="links")
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump(data, f)

    @classmethod
    def load(cls, path: Path) -> "LocalGraphStore":
        st = cls(path)
        with gzip.open(path, "rt", encoding="utf-8") as f:
            st.g = nx.node_link_graph(json.load(f), directed=True, multigraph=True, edges="links")
        for nid, d in st.g.nodes(data=True):
            for lb in d.get("labels", []):
                st._by_label[lb].add(nid)
        return st
