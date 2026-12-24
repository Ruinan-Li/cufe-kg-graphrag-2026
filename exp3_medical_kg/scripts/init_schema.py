"""Initialize demo graph schema (medical_course_2026) with 5 vertex labels & 4 edge labels."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tugraph_rest import TuGraphREST

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
GRAPH = os.getenv("TUGRAPH_DEMO_GRAPH", "medical_course_2026")

VERTEX_LABELS = ["Disease", "Symptom", "Drug", "Department", "Examination"]
EDGE_LABELS = [
    ("HAS_SYMPTOM", '[["Disease","Symptom"]]'),
    ("USES_DRUG", '[["Disease","Drug"]]'),
    ("BELONGS_TO", '[["Disease","Department"]]'),
    ("REQUIRES_EXAM", '[["Disease","Examination"]]'),
]


def main():
    client = TuGraphREST(graph="default")
    print(f"Recreating demo graph '{GRAPH}' ...")
    client.recreate_graph(GRAPH, description="CUFE 2026 Medical KG Classroom Demo")

    for label in VERTEX_LABELS:
        cypher = (
            f"CALL db.createVertexLabel('{label}', 'id', "
            f"'id', 'STRING', false, "
            f"'name', 'STRING', false, "
            f"'description', 'STRING', true)"
        )
        client.run_cypher(cypher, graph=GRAPH)
        print(f"  Created vertex label: {label}")

    for edge_label, constraint in EDGE_LABELS:
        cypher = (
            f"CALL db.createEdgeLabel('{edge_label}', '{constraint}', "
            f"'evidence', 'STRING', true)"
        )
        client.run_cypher(cypher, graph=GRAPH)
        print(f"  Created edge label:   {edge_label} {constraint}")

    v_labels = client.query_records("CALL db.vertexLabels()", graph=GRAPH)
    e_labels = client.query_records("CALL db.edgeLabels()", graph=GRAPH)
    print(f"\nSchema initialized! Vertex labels={len(v_labels)}, Edge labels={len(e_labels)}")


if __name__ == "__main__":
    main()
