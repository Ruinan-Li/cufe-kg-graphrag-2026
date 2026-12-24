"""Verify medical_course_2026 demo graph: node count=8, edge count=6, Diabetes symptoms."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tugraph_rest import TuGraphREST

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
GRAPH = os.getenv("TUGRAPH_DEMO_GRAPH", "medical_course_2026")


def main():
    client = TuGraphREST(graph=GRAPH)
    n_cnt = client.query_records("MATCH (n) RETURN count(n) AS node_count", graph=GRAPH)[0]["node_count"]
    e_cnt = client.query_records("MATCH ()-[r]->() RETURN count(r) AS edge_count", graph=GRAPH)[0]["edge_count"]
    symptoms = client.query_records(
        "MATCH (d:Disease {name: '糖尿病'})-[r:HAS_SYMPTOM]->(s:Symptom) "
        "RETURN d.name AS disease, s.name AS symptom, r.evidence AS evidence",
        graph=GRAPH,
    )
    print(f"Graph: {GRAPH}")
    print(f"  Total nodes: {n_cnt} (expected: 8)")
    print(f"  Total edges: {e_cnt} (expected: 6)")
    print("  Query '糖尿病' symptoms:")
    for row in symptoms:
        print(f"    - {row['disease']} -[HAS_SYMPTOM]-> {row['symptom']} | 证据: {row['evidence']}")
    assert n_cnt == 8, f"Expected 8 nodes, got {n_cnt}"
    assert e_cnt == 6, f"Expected 6 edges, got {e_cnt}"
    assert {r["symptom"] for r in symptoms} == {"多饮", "多尿"}
    print("\nDemo graph verification PASSED!")


if __name__ == "__main__":
    main()
