"""Step 1: Verify TuGraph connectivity via REST API, raw requests, and Bolt protocol."""
import os
import sys
from pathlib import Path
import requests
from neo4j import GraphDatabase
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tugraph_rest import TuGraphREST

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def test_raw_rest():
    print("[1/3] Testing raw requests POST /login & GET /info ...")
    base = f"http://{os.getenv('TUGRAPH_HOST', '127.0.0.1')}:{os.getenv('TUGRAPH_PORT', '7070')}"
    r = requests.post(
        f"{base}/login",
        json={"user": os.getenv("TUGRAPH_USER", "admin"), "password": os.getenv("TUGRAPH_PASSWORD", "73@TuGraph")},
        timeout=10,
    )
    r.raise_for_status()
    jwt_token = r.json()["jwt"]
    info = requests.get(f"{base}/info", headers={"Authorization": f"Bearer {jwt_token}"}, timeout=10).json()
    print(f"  -> OK! TuGraph version={info.get('lgraph_version')}, uptime={info.get('up_time')}s")


def test_tugraph_rest_client():
    print("[2/3] Testing TuGraphREST wrapper & Cypher execution ...")
    client = TuGraphREST(graph="default")
    graphs = client.list_graphs()
    print(f"  -> OK! Available graphs: {list(graphs.keys())}")
    res = client.query_records("CALL db.vertexLabels()", graph="default")
    print(f"  -> Cypher CALL db.vertexLabels() succeeded, count={len(res)}")


def test_bolt_connection():
    print("[3/3] Testing TuGraph Bolt client (neo4j driver on port 7687) ...")
    uri = f"bolt://{os.getenv('TUGRAPH_HOST', '127.0.0.1')}:{os.getenv('TUGRAPH_BOLT_PORT', '7687')}"
    driver = GraphDatabase.driver(
        uri,
        auth=(os.getenv("TUGRAPH_USER", "admin"), os.getenv("TUGRAPH_PASSWORD", "73@TuGraph")),
    )
    with driver.session(database="default") as session:
        records = list(session.run("CALL dbms.graph.listGraphs()"))
        graph_names = [rec["graph_name"] for rec in records]
        print(f"  -> OK! Bolt connected successfully. Graphs={graph_names}")
    driver.close()


if __name__ == "__main__":
    test_raw_rest()
    test_tugraph_rest_client()
    test_bolt_connection()
    print("\nALL TuGraph connection checks PASSED!")
