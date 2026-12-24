"""TuGraph 4.x REST API client for SecGraphRAG (Experiment 4)."""
import os
import requests
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parent / ".env")


class TuGraphClient:
    def __init__(self, graph: str | None = None):
        self.host = os.getenv("TUGRAPH_HOST", "127.0.0.1")
        self.port = int(os.getenv("TUGRAPH_PORT", "7070"))
        self.user = os.getenv("TUGRAPH_USER", "admin")
        self.password = os.getenv("TUGRAPH_PASSWORD", "73@TuGraph")
        self.graph = graph or os.getenv("TUGRAPH_SEC_GRAPH", "sec_vuln_kg_2026")
        self.base_url = f"http://{self.host}:{self.port}"
        self.session = requests.Session()
        self.login()

    def login(self) -> str:
        resp = self.session.post(
            f"{self.base_url}/login",
            json={"user": self.user, "password": self.password},
            timeout=15,
        )
        resp.raise_for_status()
        token = resp.json()["jwt"]
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        return token

    def list_graphs(self) -> dict:
        resp = self.session.get(f"{self.base_url}/db", timeout=15)
        resp.raise_for_status()
        return resp.json()

    def recreate_graph(self, graph_name: str, description: str = "", max_size_gb: int = 32):
        graphs = self.list_graphs()
        if graph_name in graphs:
            self.session.delete(f"{self.base_url}/db/{graph_name}", timeout=30).raise_for_status()
        resp = self.session.post(
            f"{self.base_url}/db",
            json={"name": graph_name, "config": {"description": description, "max_size_GB": max_size_gb}},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json() if resp.text else {"status": "created"}

    def run_cypher(self, script: str, graph: str | None = None, timeout: int = 90) -> dict:
        target = graph or self.graph
        resp = self.session.post(
            f"{self.base_url}/cypher",
            json={"graph": target, "script": script},
            timeout=timeout,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TuGraph Cypher error ({resp.status_code}): {resp.text}")
        return resp.json()

    def query(self, script: str, graph: str | None = None) -> list[dict]:
        raw = self.run_cypher(script, graph=graph)
        headers = [h["name"] for h in raw.get("header", [])]
        return [dict(zip(headers, row)) for row in raw.get("result", [])]
