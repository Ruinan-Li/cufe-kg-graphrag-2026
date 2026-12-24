"""Scenario F: Complex Association Analysis, 12 Typical Cypher Queries (6 Multi-Hop),
and Graph Algorithms (Shortest Path, Centrality, Louvain Community Detection) + LLM Decision Briefing.
"""
import os
import sys
from pathlib import Path
import networkx as nx
from networkx.algorithms.community import louvain_communities
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from tugraph_client import TuGraphClient

GRAPH = os.getenv("TUGRAPH_SEC_GRAPH", "sec_vuln_kg_2026")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama-local")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:1.5b")

# 12 Typical Cypher Queries executed live on TuGraph (6 single-hop/agg + 6 multi-hop!)
TYPICAL_CYPHER_QUERIES = [
    {
        "id": "Q01", "name": "高危在野利用漏洞 Top 10", "hops": 1, "category": "单跳检索",
        "cypher": "MATCH (v:Vulnerability) WHERE v.kev_flag = 'YES' AND v.cvss_score >= 9.0 RETURN v.id AS cve, v.name AS title, v.cvss_score AS cvss, v.ransomware_use AS ransomware ORDER BY v.cvss_score DESC LIMIT 10",
    },
    {
        "id": "Q02", "name": "跨源知识冲突漏洞清单（NVD vs CISA KEV）", "hops": 1, "category": "高可信校验",
        "cypher": "MATCH (v:Vulnerability) WHERE v.conflict_flag = 'CONFLICT' RETURN v.id AS cve, v.cvss_score AS cvss, v.severity AS severity, v.conflict_note AS conflict LIMIT 10",
    },
    {
        "id": "Q03", "name": "高频根因弱点类型 CWE Top 10", "hops": 1, "category": "统计聚合",
        "cypher": "MATCH (v:Vulnerability)-[:HAS_WEAKNESS]->(w:Weakness) RETURN w.id AS cwe, w.name AS name, count(v) AS vuln_count ORDER BY vuln_count DESC LIMIT 10",
    },
    {
        "id": "Q04", "name": "各攻击向量漏洞分布统计", "hops": 1, "category": "统计聚合",
        "cypher": "MATCH (v:Vulnerability)-[:EXPLOITED_VIA]->(a:AttackVector) RETURN a.name AS attack_vector, count(v) AS vuln_count ORDER BY vuln_count DESC",
    },
    {
        "id": "Q05", "name": "各修复处置策略覆盖统计", "hops": 1, "category": "统计聚合",
        "cypher": "MATCH (v:Vulnerability)-[:MITIGATED_BY]->(m:Mitigation) RETURN m.name AS mitigation, m.action_type AS action_type, count(v) AS vuln_count ORDER BY vuln_count DESC",
    },
    {
        "id": "Q06", "name": "受漏洞影响最严重的产品 Top 10", "hops": 1, "category": "单跳聚合",
        "cypher": "MATCH (v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product) RETURN p.name AS product, p.vendor_name AS vendor, count(v) AS vuln_count ORDER BY vuln_count DESC LIMIT 10",
    },
    # --- 6 Multi-Hop Association Queries ---
    {
        "id": "Q07", "name": "[2跳] 厂商-产品-漏洞总体暴露面排名 Top 10", "hops": 2, "category": "多跳关联",
        "cypher": "MATCH (v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) RETURN vn.name AS vendor, count(DISTINCT p) AS products, count(DISTINCT v) AS vulns ORDER BY vulns DESC LIMIT 10",
    },
    {
        "id": "Q08", "name": "[3跳] 勒索软件利用链：厂商 ← 产品 ← 勒索漏洞 → 根因弱点", "hops": 3, "category": "多跳关联",
        "cypher": "MATCH (w:Weakness)<-[:HAS_WEAKNESS]-(v:Vulnerability {ransomware_use: 'Known'})-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) RETURN vn.name AS vendor, p.name AS product, v.id AS cve, w.id AS cwe, v.cvss_score AS cvss ORDER BY v.cvss_score DESC LIMIT 12",
    },
    {
        "id": "Q09", "name": "[3跳] Microsoft 生态高危远程利用漏洞与弱点关联", "hops": 3, "category": "多跳关联",
        "cypher": "MATCH (av:AttackVector {id: 'AV_NETWORK'})<-[:EXPLOITED_VIA]-(v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor {name: 'Microsoft'}) WHERE v.cvss_score >= 8.5 RETURN v.id AS cve, p.name AS product, v.cvss_score AS cvss, v.kev_flag AS kev ORDER BY v.cvss_score DESC LIMIT 10",
    },
    {
        "id": "Q10", "name": "[3跳] 同产品同根因共现漏洞家族分析（CO_AFFECTS 链路）", "hops": 3, "category": "多跳关联",
        "cypher": "MATCH (v1:Vulnerability)-[c:CO_AFFECTS]->(v2:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) RETURN vn.name AS vendor, c.shared_product AS product, c.shared_cwe AS cwe, v1.id AS cve1, v2.id AS cve2 LIMIT 12",
    },
    {
        "id": "Q11", "name": "[3跳] 跨厂商共享高危弱点（CWE-78 命令注入）暴露清单", "hops": 3, "category": "多跳关联",
        "cypher": "MATCH (w:Weakness {id: 'CWE-78'})<-[:HAS_WEAKNESS]-(v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) RETURN vn.name AS vendor, count(DISTINCT v) AS cmd_inj_vulns, count(DISTINCT p) AS affected_products ORDER BY cmd_inj_vulns DESC LIMIT 10",
    },
    {
        "id": "Q12", "name": "[4跳] 跨厂商风险传导：与 Cisco 共享相同弱点类型的关联厂商 Top 10", "hops": 4, "category": "多跳关联",
        "cypher": "MATCH (vn1:Vendor {name: 'Cisco'})<-[:DEVELOPED_BY]-(:Product)<-[:AFFECTS_PRODUCT]-(:Vulnerability)-[:HAS_WEAKNESS]->(w:Weakness)<-[:HAS_WEAKNESS]-(:Vulnerability)-[:AFFECTS_PRODUCT]->(:Product)-[:DEVELOPED_BY]->(vn2:Vendor) WHERE vn2.name <> 'Cisco' RETURN vn2.name AS related_vendor, count(DISTINCT w) AS shared_cwe_types ORDER BY shared_cwe_types DESC LIMIT 10",
    },
]


class SecGraphAnalytics:
    def __init__(self, graph: str = GRAPH):
        self.graph = graph
        self.client = TuGraphClient(graph=graph)
        self._nx_graph: nx.Graph | None = None

    def run_all_typical_queries(self) -> list[dict]:
        """Execute all 12 curated Cypher queries live against TuGraph."""
        results = []
        for q in TYPICAL_CYPHER_QUERIES:
            try:
                rows = self.client.query(q["cypher"], graph=self.graph)
                results.append({**q, "status": "ok", "row_count": len(rows), "rows": rows})
            except Exception as e:
                results.append({**q, "status": "error", "error": str(e), "row_count": 0, "rows": []})
        return results

    def _hydrate_nx_from_tugraph(self) -> nx.Graph:
        """Pull core entity-relationship projection from TuGraph for graph algorithms."""
        if self._nx_graph is not None:
            return self._nx_graph

        G = nx.Graph()
        # Vendor <-> Product <-> Vulnerability <-> Weakness projection pulled live from TuGraph
        rows_vp = self.client.query(
            "MATCH (p:Product)-[:DEVELOPED_BY]->(vn:Vendor) RETURN p.id AS pid, p.name AS pname, vn.id AS vid, vn.name AS vname",
            graph=self.graph,
        )
        for r in rows_vp:
            G.add_node(r["pid"], label="Product", name=r["pname"])
            G.add_node(r["vid"], label="Vendor", name=r["vname"])
            G.add_edge(r["pid"], r["vid"], rel="DEVELOPED_BY")

        rows_ap = self.client.query(
            "MATCH (v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product) RETURN v.id AS cid, v.cvss_score AS cvss, v.kev_flag AS kev, p.id AS pid",
            graph=self.graph,
        )
        for r in rows_ap:
            G.add_node(r["cid"], label="Vulnerability", name=r["cid"], cvss=r["cvss"], kev=r["kev"])
            G.add_edge(r["cid"], r["pid"], rel="AFFECTS_PRODUCT")

        rows_hw = self.client.query(
            "MATCH (v:Vulnerability)-[:HAS_WEAKNESS]->(w:Weakness) RETURN v.id AS cid, w.id AS wid, w.name AS wname, w.category AS wcat",
            graph=self.graph,
        )
        for r in rows_hw:
            G.add_node(r["wid"], label="Weakness", name=r["wname"], category=r["wcat"])
            G.add_edge(r["cid"], r["wid"], rel="HAS_WEAKNESS")

        self._nx_graph = G
        return G

    def _find_node_by_name(self, G: nx.Graph, query_name: str) -> str | None:
        q = query_name.strip().lower()
        # Exact id or name match first
        for nid, data in G.nodes(data=True):
            if nid.lower() == q or str(data.get("name", "")).lower() == q:
                return nid
        # Substring match preferring Vendor -> Product -> Weakness -> Vulnerability
        prio = {"Vendor": 0, "Product": 1, "Weakness": 2, "Vulnerability": 3}
        cands = []
        for nid, data in G.nodes(data=True):
            if q in str(data.get("name", "")).lower() or q in nid.lower():
                cands.append((prio.get(data.get("label", ""), 9), len(str(data.get("name", ""))), nid))
        cands.sort()
        return cands[0][2] if cands else None

    def shortest_path(self, source_name: str, target_name: str) -> dict:
        """Compute shortest association path between any two security entities."""
        G = self._hydrate_nx_from_tugraph()
        src = self._find_node_by_name(G, source_name)
        dst = self._find_node_by_name(G, target_name)
        if not src or not dst:
            return {
                "found": False,
                "message": f"未在图谱中找到实体：{source_name if not src else ''} {target_name if not dst else ''}".strip(),
                "nodes": [], "edges": [], "path_steps": [],
            }
        try:
            path = nx.shortest_path(G, source=src, target=dst)
        except nx.NetworkXNoPath:
            return {"found": False, "message": f"{source_name} 与 {target_name} 之间不存在连通路径", "nodes": [], "edges": [], "path_steps": []}

        nodes_out = []
        edges_out = []
        steps = []
        for i, nid in enumerate(path):
            d = G.nodes[nid]
            nodes_out.append({"id": nid, "label": d.get("label", "Entity"), "name": d.get("name", nid)})
            if i < len(path) - 1:
                nxt = path[i + 1]
                rel = G.edges[nid, nxt].get("rel", "RELATED")
                edges_out.append({"source": nid, "target": nxt, "rel": rel})
                steps.append(f"{d.get('name', nid)} ({d.get('label')}) —[{rel}]— {G.nodes[nxt].get('name', nxt)} ({G.nodes[nxt].get('label')})")

        return {
            "found": True,
            "hops": len(path) - 1,
            "source": G.nodes[src].get("name", src),
            "target": G.nodes[dst].get("name", dst),
            "nodes": nodes_out,
            "edges": edges_out,
            "path_steps": steps,
        }

    def centrality_analysis(self, top_k: int = 8) -> dict:
        """Compute Degree, PageRank, and Betweenness Centrality on the TuGraph projection."""
        G = self._hydrate_nx_from_tugraph()
        pr = nx.pagerank(G, max_iter=50)
        deg = dict(G.degree())
        # Approximate betweenness with k=120 pivots for crisp speed (<0.5s)
        btw = nx.betweenness_centrality(G, k=min(120, len(G)), seed=42)

        def top_by_label(lbl: str):
            items = []
            for nid, d in G.nodes(data=True):
                if d.get("label") == lbl:
                    items.append({
                        "id": nid,
                        "name": d.get("name", nid),
                        "degree": int(deg.get(nid, 0)),
                        "pagerank": round(pr.get(nid, 0.0), 5),
                        "betweenness": round(btw.get(nid, 0.0), 5),
                    })
            items.sort(key=lambda x: x["pagerank"], reverse=True)
            return items[:top_k]

        return {
            "graph_nodes_analyzed": G.number_of_nodes(),
            "graph_edges_analyzed": G.number_of_edges(),
            "top_vendors": top_by_label("Vendor"),
            "top_products": top_by_label("Product"),
            "top_weaknesses": top_by_label("Weakness"),
        }

    def community_detection(self, top_k: int = 6) -> dict:
        """Detect risk communities using Louvain modularity optimization."""
        G = self._hydrate_nx_from_tugraph()
        comms = louvain_communities(G, seed=42, resolution=1.2)
        modularity = round(nx.algorithms.community.modularity(G, comms), 4)
        comms_sorted = sorted(comms, key=len, reverse=True)

        summaries = []
        for idx, cset in enumerate(comms_sorted[:top_k], 1):
            sub = G.subgraph(cset)
            by_lbl = {"Vendor": [], "Product": [], "Weakness": [], "Vulnerability": []}
            for nid in cset:
                lbl = G.nodes[nid].get("label", "")
                if lbl in by_lbl:
                    by_lbl[lbl].append((sub.degree(nid), G.nodes[nid].get("name", nid)))
            for lbl in by_lbl:
                by_lbl[lbl].sort(reverse=True)
            top_v = [x[1] for x in by_lbl["Vendor"][:3]]
            top_p = [x[1] for x in by_lbl["Product"][:3]]
            top_w = [x[1] for x in by_lbl["Weakness"][:3]]
            summaries.append({
                "community_id": f"C{idx:02d}",
                "size": len(cset),
                "vuln_count": len(by_lbl["Vulnerability"]),
                "top_vendors": top_v,
                "top_products": top_p,
                "top_weaknesses": top_w,
                "label": f"{top_v[0] if top_v else '多厂商'} / {top_w[0].split(':')[0] if top_w else '复合弱点'} 风险生态集群",
            })

        return {
            "total_communities": len(comms),
            "modularity": modularity,
            "top_communities": summaries,
        }

    def llm_explain_analytics(self, summary_payload: dict) -> str:
        """Use local Qwen2.5 to interpret graph algorithm results into actionable security advice."""
        prompt = (
            "以下是基于 TuGraph 网络安全漏洞知识图谱运行中心性与社区发现算法得到的真实统计结果，"
            "请以资深安全架构师口吻，用 3-4 条简洁中文要点给出风险研判与应急加固优先级建议（不得编造未给出的数据）：\n"
            f"核心高危厂商 Top3: {summary_payload.get('top_vendors', [])[:3]}\n"
            f"核心高危产品 Top3: {summary_payload.get('top_products', [])[:3]}\n"
            f"高频根因弱点 Top3: {summary_payload.get('top_weaknesses', [])[:3]}\n"
            f"主要风险社区 Top3: {summary_payload.get('top_communities', [])[:3]}"
        )
        try:
            resp = requests.post(
                f"{LLM_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": "你是企业安全应急响应与知识图谱分析专家，仅依据给定图算法指标输出专业、精炼的中文研判建议。"},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 300,
                },
                timeout=60,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception as e:
            return f"本地研判摘要（降级模式）：建议优先针对 PageRank 最高的厂商与产品实施补丁清零，重点治理 Top 3 高频 CWE 根因弱点。（{e}）"
