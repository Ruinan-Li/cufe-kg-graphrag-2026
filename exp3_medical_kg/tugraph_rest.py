"""TuGraph REST API client wrapper (aligned with TuGraph 4.x RESTful Cypher & DB endpoints)."""
import os
import requests
from dotenv import load_dotenv

load_dotenv()


class TuGraphREST:
    """Lightweight Python client for TuGraph HTTP REST & Cypher APIs."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        user: str | None = None,
        password: str | None = None,
        graph: str = "default",
    ):
        self.host = host or os.getenv("TUGRAPH_HOST", "127.0.0.1")
        self.port = int(port or os.getenv("TUGRAPH_PORT", "7070"))
        self.user = user or os.getenv("TUGRAPH_USER", "admin")
        self.password = password or os.getenv("TUGRAPH_PASSWORD", "73@TuGraph")
        self.graph = graph
        self.base_url = f"http://{self.host}:{self.port}"
        self.token: str | None = None
        self.session = requests.Session()
        self.login()

    def login(self) -> str:
        resp = self.session.post(
            f"{self.base_url}/login",
            json={"user": self.user, "password": self.password},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        self.token = data["jwt"]
        self.session.headers.update({"Authorization": f"Bearer {self.token}"})
        return self.token

    def get_info(self) -> dict:
        resp = self.session.get(f"{self.base_url}/info", timeout=15)
        resp.raise_for_status()
        return resp.json()

    def list_graphs(self) -> dict:
        resp = self.session.get(f"{self.base_url}/db", timeout=15)
        resp.raise_for_status()
        return resp.json()

    def create_graph(self, graph_name: str, description: str = "", max_size_gb: int = 16) -> dict:
        graphs = self.list_graphs()
        if graph_name in graphs:
            return {"status": "exists", "graph": graph_name}
        resp = self.session.post(
            f"{self.base_url}/db",
            json={"name": graph_name, "config": {"description": description, "max_size_GB": max_size_gb}},
            timeout=30,
        )
        resp.raise_for_status()
        return {"status": "created", "graph": graph_name}

    def delete_graph(self, graph_name: str) -> dict:
        graphs = self.list_graphs()
        if graph_name not in graphs:
            return {"status": "not_found", "graph": graph_name}
        resp = self.session.delete(f"{self.base_url}/db/{graph_name}", timeout=30)
        resp.raise_for_status()
        return {"status": "deleted", "graph": graph_name}

    def recreate_graph(self, graph_name: str, description: str = "") -> dict:
        self.delete_graph(graph_name)
        return self.create_graph(graph_name, description=description)

    def run_cypher(self, script: str, graph: str | None = None, timeout: int = 60) -> dict:
        target_graph = graph or self.graph
        resp = self.session.post(
            f"{self.base_url}/cypher",
            json={"graph": target_graph, "script": script},
            timeout=timeout,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TuGraph Cypher error ({resp.status_code}): {resp.text}")
        return resp.json()

    def query_records(self, script: str, graph: str | None = None) -> list[dict]:
        """Execute a Cypher query and convert header+result rows into list of dicts."""
        raw = self.run_cypher(script, graph=graph)
        headers = [h["name"] for h in raw.get("header", [])]
        rows = raw.get("result", [])
        return [dict(zip(headers, row)) for row in rows]
