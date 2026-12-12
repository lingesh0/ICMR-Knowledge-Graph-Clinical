"""Neo4j backend (production).

* Every node gets the generic label :Entity with a UNIQUE constraint on Entity.id, so all
  MERGE/MATCH by id use one index; specific labels (:Statement:RedFlag ...) are stacked.
* Writes are batched UNWIND + MERGE (idempotent: re-ingesting an updated STW is an upsert).
* Full-text index on Statement.text / Condition names for keyword fallback in Cypher.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from neo4j import GraphDatabase

from ..config import settings
from ..schema import L

BATCH = 2000


class Neo4jGraphStore:
    def __init__(self, uri=None, user=None, password=None, database=None):
        self.driver = GraphDatabase.driver(uri or settings.neo4j_uri,
                                           auth=(user or settings.neo4j_user, password or settings.neo4j_password))
        self.db = database or settings.neo4j_database
        self._schema()

    def close(self):
        self.driver.close()

    def run(self, cypher: str, **params):
        with self.driver.session(database=self.db) as s:
            return [r.data() for r in s.run(cypher, **params)]

    def _schema(self):
        stmts = ["CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE",
                 "CREATE INDEX guideline_slug IF NOT EXISTS FOR (n:Guideline) ON (n.id)",
                 "CREATE INDEX statement_gid IF NOT EXISTS FOR (n:Statement) ON (n.guideline_id)",
                 "CREATE FULLTEXT INDEX statement_text IF NOT EXISTS FOR (n:Statement) ON EACH [n.text]",
                 "CREATE FULLTEXT INDEX entity_names IF NOT EXISTS FOR (n:Condition|Drug|Investigation|ClinicalFeature|Procedure) ON EACH [n.name]"]
        for c in stmts:
            self.run(c)

    def wipe(self):
        self.run("MATCH (n) CALL { WITH n DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS")

    # ---------------------------------------------------------------- writes
    def upsert_nodes(self, nodes: Iterable[dict]) -> None:
        groups: dict[tuple, list] = defaultdict(list)
        for n in nodes:
            labels = tuple(sorted(set(n.get("labels", [])) | {"Entity"}))
            props = {k: v for k, v in n.items() if k not in ("labels",) and v is not None}
            groups[labels].append(props)
        for labels, rows in groups.items():
            lbl = ":".join(f"`{x}`" for x in labels if x.replace("_", "").isalnum())
            q = f"UNWIND $rows AS r MERGE (n:Entity {{id: r.id}}) SET n += r SET n:{lbl}"
            for i in range(0, len(rows), BATCH):
                self.run(q, rows=rows[i:i + BATCH])

    def upsert_edges(self, edges: Iterable[tuple[str, str, str, dict]]) -> None:
        groups: dict[str, list] = defaultdict(list)
        for s, rel, d, props in edges:
            groups[rel].append({"s": s, "d": d, "p": {k: v for k, v in props.items() if k != "weight"},
                                "w": props.get("weight", 1)})
        for rel, rows in groups.items():
            q = (f"UNWIND $rows AS r MATCH (a:Entity {{id: r.s}}) MATCH (b:Entity {{id: r.d}}) "
                 f"MERGE (a)-[e:`{rel}`]->(b) ON CREATE SET e += r.p, e.weight = r.w "
                 f"ON MATCH SET e.weight = coalesce(e.weight, 0) + r.w")
            for i in range(0, len(rows), BATCH):
                self.run(q, rows=rows[i:i + BATCH])

    def save(self) -> None:  # Neo4j persists on commit
        pass

    # ---------------------------------------------------------------- reads
    def node(self, nid: str) -> dict | None:
        r = self.run("MATCH (n:Entity {id:$id}) RETURN n, labels(n) AS labels", id=nid)
        if not r:
            return None
        return {**r[0]["n"], "labels": [x for x in r[0]["labels"] if x != "Entity"]}

    def nodes_by_label(self, label: str) -> list[dict]:
        rows = self.run(f"MATCH (n:`{label}`) RETURN n, labels(n) AS labels ORDER BY n.id")
        return [{**r["n"], "labels": [x for x in r["labels"] if x != "Entity"]} for r in rows]

    def neighbors(self, nid: str, rel: str | None = None, direction: str = "out"):
        pat = f"[e:`{rel}`]" if rel else "[e]"
        q = (f"MATCH (a:Entity {{id:$id}})-{pat}->(b) RETURN b.id AS id, properties(e) AS p" if direction == "out"
             else f"MATCH (b)-{pat}->(a:Entity {{id:$id}}) RETURN b.id AS id, properties(e) AS p")
        return [(r["id"], r["p"]) for r in self.run(q, id=nid)]

    def stats(self) -> dict:
        n = self.run("MATCH (n) RETURN count(n) AS c")[0]["c"]
        r = self.run("MATCH ()-[e]->() RETURN count(e) AS c")[0]["c"]
        by = self.run("MATCH (n) WITH [l IN labels(n) WHERE l <> 'Entity'][0] AS l RETURN l, count(*) AS c ORDER BY c DESC")
        rels = self.run("MATCH ()-[e]->() RETURN type(e) AS t, count(*) AS c ORDER BY c DESC")
        return {"nodes": n, "relationships": r, "nodes_by_label": {x["l"]: x["c"] for x in by},
                "relationships_by_type": {x["t"]: x["c"] for x in rels}}


# Handy Cypher for reviewers (also used in docs)
EXAMPLE_QUERIES = {
    "first_line_drugs_at_phc": f"""
MATCH (g:Guideline)-[:ABOUT]->(c:Condition {{name:$condition}})
MATCH (g)-[:HAS_SECTION]->(s:Section)-[:AT_CARE_LEVEL]->(:CareLevel {{name:'Primary Health Centre'}})
MATCH (s)-[:HAS_STATEMENT]->(st:Statement)-[:SPECIFIES]->(d:{L.DOSAGE.value})-[:OF_DRUG]->(drug:Drug)
RETURN drug.name, d.dose, d.route, d.frequency, st.text""",
    "red_flags": "MATCH (g:Guideline {id:$gid})-[:HAS_SECTION]->()-[:HAS_STATEMENT]->(r:RedFlag) RETURN r.text",
    "conditions_using_drug": """
MATCH (c:Condition)-[t:TREATED_WITH]->(:Drug {name:$drug}) RETURN c.name, t.weight ORDER BY t.weight DESC""",
    "symptom_to_guidelines": """
MATCH (f:ClinicalFeature)<-[p:PRESENTS_WITH]-(c:Condition)<-[:ABOUT]-(g:Guideline)
WHERE f.name IN $features RETURN g.title, count(f) AS matched, sum(p.weight) AS w ORDER BY matched DESC, w DESC LIMIT 5""",
}
