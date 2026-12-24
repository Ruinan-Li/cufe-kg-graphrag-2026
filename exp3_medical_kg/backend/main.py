"""FastAPI backend for Experiment 3:
- GET  /hello                (Slide 10-11 demo route)
- POST /api/disease/symptoms (Slide 6-9 classroom demo fixed-Cypher endpoint on medical_course_2026)
- POST /api/qa/ask           (Step 3-4 native Schema-aware Text2Cypher endpoint on medical_kg_2026)
- GET  /api/kg/stats         (TuGraph graph overview)
"""
import os
import sys
from pathlib import Path
from fastapi import FastAPI
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tugraph_rest import TuGraphREST
from text2cypher import MedicalText2Cypher

app = FastAPI(
    title="CUFE 医疗知识图谱对话系统 API",
    description="实验3：基于 TuGraph 图数据库与本地 Qwen2.5 的医疗知识图谱问答与 Text2Cypher 服务",
    version="1.0.0",
)

DEMO_GRAPH = os.getenv("TUGRAPH_DEMO_GRAPH", "medical_course_2026")
KG_GRAPH = os.getenv("TUGRAPH_KG_GRAPH", "medical_kg_2026")


class DiseaseRequest(BaseModel):
    name: str = Field(..., example="糖尿病", description="疾病名称")


class QARequest(BaseModel):
    question: str = Field(..., example="癫痫可以做哪些检查？", description="自然语言医疗问题")
    mode: str = Field("full_schema_aware", description="模式：no_schema | basic | schema_fewshot | full_schema_aware")


@app.get("/hello")
def hello():
    return {"message": "你好"}


@app.post("/api/disease/symptoms")
def get_disease_symptoms(req: DiseaseRequest):
    """Classroom demo route: fixed Cypher query on medical_course_2026."""
    client = TuGraphREST(graph=DEMO_GRAPH)
    safe_name = req.name.replace("'", "\\'")
    cypher = (
        f"MATCH (d:Disease {{name: '{safe_name}'}})-[r:HAS_SYMPTOM]->(s:Symptom) "
        f"RETURN d.name AS disease, s.name AS symptom, r.evidence AS evidence"
    )
    records = client.query_records(cypher, graph=DEMO_GRAPH)
    return {
        "graph": DEMO_GRAPH,
        "disease": req.name,
        "cypher": cypher,
        "symptoms": [r["symptom"] for r in records],
        "details": records,
    }


@app.post("/api/qa/ask")
def ask_medical_kg(req: QARequest):
    """Dynamic Text2Cypher QA route on medical_kg_2026."""
    engine = MedicalText2Cypher(graph=KG_GRAPH)
    return engine.ask(req.question, mode=req.mode)


@app.get("/api/kg/stats")
def get_kg_stats():
    client = TuGraphREST(graph=KG_GRAPH)
    n_cnt = client.query_records("MATCH (n) RETURN count(n) AS cnt", graph=KG_GRAPH)[0]["cnt"]
    e_cnt = client.query_records("MATCH ()-[r]->() RETURN count(r) AS cnt", graph=KG_GRAPH)[0]["cnt"]
    v_labels = [r["label"] for r in client.query_records("CALL db.vertexLabels()", graph=KG_GRAPH)]
    e_labels = [r["label"] for r in client.query_records("CALL db.edgeLabels()", graph=KG_GRAPH)]
    return {"graph": KG_GRAPH, "node_count": n_cnt, "edge_count": e_cnt, "vertex_labels": v_labels, "edge_labels": e_labels}
