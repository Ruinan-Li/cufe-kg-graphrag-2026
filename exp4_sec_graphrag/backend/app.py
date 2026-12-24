"""FastAPI full-stack backend for SecGraphRAG (Experiment 4).

Endpoints:
- GET  /                         Interactive SecGraphRAG Workbench (Scenario C)
- POST /api/auth/login           Role-based JWT login (analyst / curator / admin) (Scenario A/D)
- POST /api/chat                 Multi-turn GraphRAG QA with desensitization, subgraph, evidences & conflict alerts
- GET  /api/sessions             Conversation session history list
- POST /api/privacy/desensitize  Standalone interactive desensitization & audit tester (Scenario A)
- GET  /api/privacy/audit        Local security audit trail (admin role protected)
- GET  /api/kg/overview          Live TuGraph graph statistics & Schema
- GET  /api/analytics/cypher12   Run all 12 typical Cypher queries (6 multi-hop) live on TuGraph
- GET  /api/analytics/centrality Run Degree / PageRank / Betweenness centrality + Louvain communities (Scenario F)
- POST /api/analytics/shortest-path  Compute shortest risk path between two entities (Scenario F)
- POST /api/analytics/explain    Local Qwen2.5 decision briefing on graph algorithm results
"""
import json
import sys
import uuid
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from privacy_guard import (
    DEMO_USERS,
    check_permission,
    desensitize_text,
    issue_token,
    read_audit_logs,
    verify_token,
    write_audit_event,
)
from graphrag_engine import SecGraphRAGEngine

app = FastAPI(
    title="SecGraphRAG — 高可信本地网络安全漏洞 GraphRAG 智能应用系统",
    description="实验4：基于 TuGraph + 本地 Qwen2.5 + NVD/CISA KEV 真实漏洞数据的 GraphRAG 工作台与复杂关联分析平台",
    version="1.0.0",
)

engine: Optional[SecGraphRAGEngine] = None
SESSIONS: dict[str, dict] = {}
STATS_PATH = ROOT / "data" / "processed" / "sec_kg_stats.json"
FRONTEND_HTML = ROOT / "frontend" / "index.html"


def get_engine() -> SecGraphRAGEngine:
    global engine
    if engine is None:
        engine = SecGraphRAGEngine()
    return engine


class LoginReq(BaseModel):
    username: str = Field("analyst", description="analyst | curator | admin")


class ChatReq(BaseModel):
    session_id: Optional[str] = None
    question: str = Field(..., min_length=1)
    use_llm: bool = True


class DesensitizeReq(BaseModel):
    text: str


class ShortestPathReq(BaseModel):
    source: str = Field("Microsoft", example="Microsoft")
    target: str = Field("Cisco", example="Cisco")


@app.get("/", response_class=HTMLResponse)
def serve_frontend():
    return HTMLResponse(FRONTEND_HTML.read_text(encoding="utf-8"))


@app.post("/api/auth/login")
def auth_login(req: LoginReq):
    if req.username not in DEMO_USERS:
        raise HTTPException(status_code=400, detail="未知角色，可选: analyst / curator / admin")
    res = issue_token(req.username)
    write_audit_event(res["user"], "auth_login", f"role={req.username}", 0, "ok", "JWT issued locally")
    return res


@app.get("/api/sessions")
def list_sessions():
    return {
        "sessions": [
            {"session_id": sid, "title": s["title"], "turns": len(s["messages"]) // 2}
            for sid, s in reversed(list(SESSIONS.items()))
        ]
    }


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    if session_id not in SESSIONS:
        raise HTTPException(status_code=404, detail="Session not found")
    return SESSIONS[session_id]


@app.post("/api/chat")
def chat_graphrag(req: ChatReq, authorization: Optional[str] = Header(default=None)):
    user = verify_token(authorization)
    if not check_permission(user, "qa:ask"):
        raise HTTPException(status_code=403, detail="当前角色无问答访问权限")

    sid = req.session_id or f"sess_{uuid.uuid4().hex[:8]}"
    if sid not in SESSIONS:
        SESSIONS[sid] = {"session_id": sid, "title": req.question[:22], "messages": []}

    history = SESSIONS[sid]["messages"]
    eng = get_engine()
    res = eng.ask(req.question, user=user, history=history, use_llm_synthesis=req.use_llm)

    # Persist masked query & answer into session memory (Scenario A + C)
    SESSIONS[sid]["messages"].append({"role": "user", "content": res["desensitization"]["masked_text"]})
    SESSIONS[sid]["messages"].append({"role": "assistant", "content": res["answer"], "meta": {
        "cypher": res["cypher"],
        "evidences": res["evidences"],
        "conflicts": res["conflicts"],
        "subgraph": res["subgraph"],
        "steps": res["steps"],
        "consistency_score": res["consistency_score"],
        "latency_ms": res["latency_ms"],
        "redaction_count": res["desensitization"]["redaction_count"],
        "refused": res["refused"],
    }})
    return {"session_id": sid, **res}


@app.post("/api/privacy/desensitize")
def test_desensitize(req: DesensitizeReq, authorization: Optional[str] = Header(default=None)):
    user = verify_token(authorization)
    res = desensitize_text(req.text)
    write_audit_event(user, "privacy_desensitize_test", res["masked_text"], res["redaction_count"], "ok", "Standalone test")
    return res


@app.get("/api/privacy/audit")
def get_audit(limit: int = 30, authorization: Optional[str] = Header(default=None)):
    user = verify_token(authorization)
    if not check_permission(user, "audit:read"):
        raise HTTPException(status_code=403, detail=f"访问受限：当前角色 [{user['display_name']}] 无权查看安全审计日志，请切换为系统管理员 (admin)。")
    return {"user": user, "logs": read_audit_logs(limit=limit)}


@app.get("/api/kg/overview")
def kg_overview():
    eng = get_engine()
    if STATS_PATH.exists():
        stats = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    else:
        stats = {}
    stats["live_nodes"] = eng.client.query("MATCH (n) RETURN count(n) AS cnt")[0]["cnt"]
    stats["live_edges"] = eng.client.query("MATCH ()-[r]->() RETURN count(r) AS cnt")[0]["cnt"]
    return stats


@app.get("/api/analytics/cypher12")
def run_cypher12():
    eng = get_engine()
    return {"queries": eng.analytics.run_all_typical_queries()}


@app.get("/api/analytics/centrality")
def run_centrality_and_communities():
    eng = get_engine()
    cent = eng.analytics.centrality_analysis(top_k=8)
    comm = eng.analytics.community_detection(top_k=6)
    return {"centrality": cent, "communities": comm}


@app.post("/api/analytics/shortest-path")
def run_shortest_path(req: ShortestPathReq):
    eng = get_engine()
    return eng.analytics.shortest_path(req.source, req.target)


@app.post("/api/analytics/explain")
def explain_analytics():
    eng = get_engine()
    cent = eng.analytics.centrality_analysis(top_k=5)
    comm = eng.analytics.community_detection(top_k=4)
    brief = eng.analytics.llm_explain_analytics({
        "top_vendors": cent["top_vendors"],
        "top_products": cent["top_products"],
        "top_weaknesses": cent["top_weaknesses"],
        "top_communities": comm["top_communities"],
    })
    return {"briefing": brief, "centrality": cent, "communities": comm}
