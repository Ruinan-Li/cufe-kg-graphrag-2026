"""Native Text2Cypher engine for Medical Knowledge Graph (TuGraph + Local Qwen2.5).

Supports 4 ablation modes:
- no_schema:          Zero-shot prompt without TuGraph schema (Baseline 1)
- basic:              Static schema prompt, zero-shot (Step 3 minimal closed-loop)
- schema_fewshot:     Live TuGraph schema introspection + few-shot examples
- full_schema_aware:  Live schema + canonical entity hints + few-shot + read-only guard + self-repair
"""
import os
import re
import time
from pathlib import Path
import requests
from dotenv import load_dotenv

from tugraph_rest import TuGraphREST

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama-local")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")
GRAPH = os.getenv("TUGRAPH_KG_GRAPH", "medical_kg_2026")

FORBIDDEN_WRITE_KEYWORDS = re.compile(
    r"\b(CREATE|DELETE|DETACH|MERGE|SET|REMOVE|DROP|ALTER|TRUNCATE|CALL\s+db\.create|CALL\s+db\.drop)\b",
    re.IGNORECASE,
)

STATIC_SCHEMA = """
节点标签（Vertex Labels）及属性：
- Disease(id, name, aliases, mention_count, description)
- Symptom(id, name, aliases, mention_count, description)
- Drug(id, name, aliases, mention_count, description)
- Department(id, name, aliases, mention_count, description)
- Examination(id, name, aliases, mention_count, description)

关系类型（Edge Labels）及方向与属性：
- (Disease)-[r:HAS_SYMPTOM]->(Symptom)          属性: r.qa_id, r.evidence, r.scope, r.review_status
- (Disease)-[r:USES_DRUG]->(Drug)               属性: r.qa_id, r.evidence, r.scope, r.review_status
- (Disease)-[r:RECOMMENDS_EXAM]->(Examination)  属性: r.qa_id, r.evidence, r.scope, r.review_status
- (Disease)-[r:BELONGS_TO]->(Department)        属性: r.qa_id, r.evidence, r.scope, r.review_status
""".strip()

FEWSHOT_EXAMPLES = """
示例1：
问题：癫痫可以做哪些检查？
Cypher：
MATCH (d:Disease {name: '癫痫'})-[r:RECOMMENDS_EXAM]->(e:Examination) RETURN e.name AS target, r.qa_id AS source, r.evidence AS evidence, r.review_status AS status LIMIT 10

示例2：
问题：高血压有哪些常见症状？
Cypher：
MATCH (d:Disease {name: '高血压'})-[r:HAS_SYMPTOM]->(s:Symptom) RETURN s.name AS target, r.qa_id AS source, r.evidence AS evidence, r.review_status AS status LIMIT 10

示例3：
问题：胃炎常用什么药物治疗？
Cypher：
MATCH (d:Disease {name: '胃炎'})-[r:USES_DRUG]->(dr:Drug) RETURN dr.name AS target, r.qa_id AS source, r.evidence AS evidence, r.review_status AS status LIMIT 10

示例4：
问题：哪些疾病会出现头晕症状？
Cypher：
MATCH (d:Disease)-[r:HAS_SYMPTOM]->(s:Symptom {name: '头晕'}) RETURN d.name AS target, r.qa_id AS source, r.evidence AS evidence, r.review_status AS status LIMIT 10

示例5：
问题：奥美拉唑可以用于治疗哪些疾病？
Cypher：
MATCH (d:Disease)-[r:USES_DRUG]->(dr:Drug {name: '奥美拉唑'}) RETURN d.name AS target, r.qa_id AS source, r.evidence AS evidence, r.review_status AS status LIMIT 10

示例6：
问题：消化科包含哪些疾病？
Cypher：
MATCH (d:Disease)-[r:BELONGS_TO]->(dep:Department {name: '消化科'}) RETURN d.name AS target, r.qa_id AS source, r.evidence AS evidence, r.review_status AS status LIMIT 15

示例7：
问题：高血压和胃炎分别属于哪个科室？或者统计各科室疾病数量？
Cypher：
MATCH (d:Disease)-[:BELONGS_TO]->(dep:Department) RETURN dep.name AS target, count(d) AS count ORDER BY count DESC

示例8：
问题：哪些疾病既需要做胃镜检查又使用奥美拉唑治疗？
Cypher：
MATCH (d:Disease)-[:RECOMMENDS_EXAM]->(e:Examination {name: '胃镜'}), (d)-[r:USES_DRUG]->(dr:Drug {name: '奥美拉唑'}) RETURN d.name AS target, r.qa_id AS source, r.evidence AS evidence LIMIT 10

示例9：
问题：治疗高血压需要多少钱？（图谱中无费用/医保/医院地址/医生姓名等信息）
Cypher：
UNSUPPORTED: 当前医疗知识图谱不包含费用、医保、医院或医生信息，无法回答。
""".strip()

OUT_OF_SCOPE_PATTERNS = [
    "多少钱", "费用", "价格", "医保", "报销", "挂号费",
    "哪个医院", "哪家医院", "推荐医生", "预约挂号", "住院几天", "医保卡",
]


def is_readonly_cypher(cypher: str) -> tuple[bool, str]:
    """Verify Cypher statement is strictly read-only."""
    c = cypher.strip()
    if not c:
        return False, "空查询语句"
    if FORBIDDEN_WRITE_KEYWORDS.search(c):
        return False, f"检测到禁止的写操作关键词，已拦截：{c[:80]}"
    if not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH|CALL\s+db\.)", c, re.IGNORECASE):
        return False, f"非标准只读 Cypher 开头：{c[:60]}"
    return True, "OK"


def extract_cypher_from_llm(raw: str) -> str:
    """Clean markdown fences and prose from LLM Cypher output."""
    text = raw.strip()
    if text.upper().startswith("UNSUPPORTED"):
        return text
    code_match = re.search(r"```(?:cypher|sql)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if code_match:
        text = code_match.group(1).strip()
    # Grab starting from first MATCH / OPTIONAL MATCH / CALL
    m = re.search(r"((?:OPTIONAL\s+)?MATCH[\s\S]+|CALL\s+db\.[\s\S]+)", text, re.IGNORECASE)
    if m:
        text = m.group(1).strip()
    # Strip trailing explanation lines if any
    lines = []
    for line in text.splitlines():
        ls = line.strip()
        if not ls:
            continue
        if ls.startswith(("说明", "解释", "注意", "结果", "注：")):
            break
        lines.append(ls)
    cypher = " ".join(lines).rstrip(";")
    return cypher


class MedicalText2Cypher:
    def __init__(self, graph: str = GRAPH):
        self.graph = graph
        self.client = TuGraphREST(graph=graph)
        self._schema_cache: str | None = None
        self._entity_catalog: dict[str, list[str]] | None = None

    def introspect_schema(self) -> str:
        """Dynamically inspect TuGraph vertex labels, edge labels, and sample entities."""
        if self._schema_cache is not None:
            return self._schema_cache
        v_labels = [r["label"] for r in self.client.query_records("CALL db.vertexLabels()", graph=self.graph)]
        e_labels = [r["label"] for r in self.client.query_records("CALL db.edgeLabels()", graph=self.graph)]
        catalog: dict[str, list[str]] = {}
        samples_text = []
        for lbl in v_labels:
            rows = self.client.query_records(
                f"MATCH (n:{lbl}) RETURN n.name AS name ORDER BY n.mention_count DESC LIMIT 40",
                graph=self.graph,
            )
            names = [r["name"] for r in rows if r.get("name")]
            catalog[lbl] = names
            samples_text.append(f"  - {lbl} ({len(names)}个示例): {', '.join(names[:12])}")
        self._entity_catalog = catalog
        self._schema_cache = (
            f"{STATIC_SCHEMA}\n\n"
            f"TuGraph 实时元数据（节点标签={v_labels}，关系标签={e_labels}）：\n"
            + "\n".join(samples_text)
        )
        return self._schema_cache

    def link_entities(self, question: str) -> list[tuple[str, str]]:
        """Match canonical graph entities mentioned in the user's question."""
        if self._entity_catalog is None:
            self.introspect_schema()
        found = []
        q_low = question.lower()
        # Sort longest entity name first to avoid substring collisions
        all_ents = []
        for lbl, names in (self._entity_catalog or {}).items():
            for n in names:
                all_ents.append((n, lbl))
        all_ents.sort(key=lambda x: len(x[0]), reverse=True)
        used_spans = []
        for name, lbl in all_ents:
            idx = q_low.find(name.lower())
            if idx != -1:
                span = (idx, idx + len(name))
                if not any(not (span[1] <= s[0] or span[0] >= s[1]) for s in used_spans):
                    used_spans.append(span)
                    found.append((name, lbl))
        # Common alias normalization in user queries
        alias_hints = {
            "胃疼": ("胃痛", "Symptom"),
            "癫痫病": ("癫痫", "Disease"),
            "降血压药": ("降压药", "Drug"),
            "量血压": ("血压测定", "Examination"),
            "测血压": ("血压测定", "Examination"),
            "核磁共振": ("头颅MR", "Examination"),
            "肝功": ("肝功能", "Examination"),
            "两对半": ("乙肝五项", "Examination"),
            "胃酸": ("反酸", "Symptom"),
        }
        existing = {x[0] for x in found}
        for alias, (canon, lbl) in alias_hints.items():
            if alias in question and canon not in existing:
                found.append((canon, lbl))
                existing.add(canon)
        return found

    def _call_llm(self, system_prompt: str, user_prompt: str) -> str:
        resp = requests.post(
            f"{LLM_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
            json={
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.0,
                "max_tokens": 128,
            },
            timeout=90,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()

    def generate_cypher(self, question: str, mode: str = "full_schema_aware") -> dict:
        """Generate a Cypher query according to the selected ablation mode."""
        t0 = time.time()
        # Out-of-scope pre-check in full_schema_aware mode
        if mode == "full_schema_aware":
            for kw in OUT_OF_SCOPE_PATTERNS:
                if kw in question:
                    return {
                        "mode": mode,
                        "cypher": "",
                        "unsupported": True,
                        "reason": f"当前知识图谱不包含“{kw}”相关业务属性，仅支持疾病、症状、药物、检查与科室五类实体及其关系查询。",
                        "linked_entities": [],
                        "latency_ms": round((time.time() - t0) * 1000, 1),
                    }

        linked = self.link_entities(question) if mode in {"schema_fewshot", "full_schema_aware"} else []

        if mode == "no_schema":
            sys_prompt = "你是 Cypher 查询生成助手。将用户的中文医疗问题转换为一条只读 Cypher 查询语句，只输出 Cypher 语句本身。"
            user_prompt = f"问题：{question}"
        elif mode == "basic":
            sys_prompt = (
                "你是 TuGraph 医疗知识图谱的 Text2Cypher 助手。\n"
                f"{STATIC_SCHEMA}\n"
                "请将用户问题转换为一条只读 Cypher 查询语句（使用 MATCH ... RETURN ...），仅输出 Cypher 语句，不要输出其他解释。"
            )
            user_prompt = f"问题：{question}"
        elif mode == "schema_fewshot":
            live_schema = self.introspect_schema()
            sys_prompt = (
                "你是 TuGraph 医疗知识图谱 Text2Cypher 专家。严格遵循以下真实图谱 Schema 和查询示例，输出单条只读 Cypher 语句。\n"
                "注意：TuGraph Cypher 必须使用准确节点标签与关系方向，优先返回 target、source(r.qa_id)、evidence(r.evidence)。"
                "若问题超出图谱范围，输出 UNSUPPORTED: 原因。\n\n"
                f"{live_schema}\n\n{FEWSHOT_EXAMPLES}"
            )
            user_prompt = f"问题：{question}\nCypher："
        else:  # full_schema_aware: crisp schema+fewshot prompt + OOS guard + read-only check + schema-direction repair
            live_schema = self.introspect_schema()
            sys_prompt = (
                "你是 TuGraph 医疗知识图谱 Text2Cypher 专家。严格遵循以下真实图谱 Schema 和查询示例，输出单条只读 Cypher 语句。\n"
                "注意：TuGraph Cypher 必须使用准确节点标签与有向关系（所有关系均从 Disease 指出），优先返回 target、source(r.qa_id)、evidence(r.evidence)、status(r.review_status)。"
                "若问题超出图谱范围，输出 UNSUPPORTED: 原因。\n\n"
                f"{live_schema}\n\n{FEWSHOT_EXAMPLES}"
            )
            user_prompt = f"问题：{question}\nCypher："

        raw = self._call_llm(sys_prompt, user_prompt)
        cypher = extract_cypher_from_llm(raw)
        if cypher.upper().startswith("UNSUPPORTED"):
            return {
                "mode": mode,
                "cypher": "",
                "unsupported": True,
                "reason": cypher.split(":", 1)[-1].strip() or "当前图谱无法回答该问题。",
                "linked_entities": linked,
                "latency_ms": round((time.time() - t0) * 1000, 1),
            }

        return {
            "mode": mode,
            "cypher": cypher,
            "unsupported": False,
            "reason": "",
            "linked_entities": linked,
            "latency_ms": round((time.time() - t0) * 1000, 1),
        }

    @staticmethod
    def _repair_schema_direction(cypher: str) -> str:
        """Deterministically fix reversed edge directions relative to medical_kg_2026 directed schema."""
        fixed = cypher
        # Fix (dep:Department)-[r:BELONGS_TO]->(d:Disease) -> (d:Disease)-[r:BELONGS_TO]->(dep:Department)
        fixed = re.sub(
            r"\(([^()]*:Department[^()]*)\)-\[([^]]*:BELONGS_TO[^]]*)\]->\(([^()]*:Disease[^()]*)\)",
            r"(\3)-[\2]->(\1)",
            fixed,
        )
        # Fix (s:Symptom)-[r:HAS_SYMPTOM]->(d:Disease) -> (d:Disease)-[r:HAS_SYMPTOM]->(s:Symptom)
        fixed = re.sub(
            r"\(([^()]*:Symptom[^()]*)\)-\[([^]]*:HAS_SYMPTOM[^]]*)\]->\(([^()]*:Disease[^()]*)\)",
            r"(\3)-[\2]->(\1)",
            fixed,
        )
        # Fix (dr:Drug)-[r:USES_DRUG]->(d:Disease) -> (d:Disease)-[r:USES_DRUG]->(dr:Drug)
        fixed = re.sub(
            r"\(([^()]*:Drug[^()]*)\)-\[([^]]*:USES_DRUG[^]]*)\]->\(([^()]*:Disease[^()]*)\)",
            r"(\3)-[\2]->(\1)",
            fixed,
        )
        # Fix (e:Examination)-[r:RECOMMENDS_EXAM]->(d:Disease) -> (d:Disease)-[r:RECOMMENDS_EXAM]->(e:Examination)
        fixed = re.sub(
            r"\(([^()]*:Examination[^()]*)\)-\[([^]]*:RECOMMENDS_EXAM[^]]*)\]->\(([^()]*:Disease[^()]*)\)",
            r"(\3)-[\2]->(\1)",
            fixed,
        )
        return fixed

    def ask(self, question: str, mode: str = "full_schema_aware") -> dict:
        """End-to-end Text2Cypher QA pipeline with read-only check and optional self-repair."""
        t_start = time.time()
        gen = self.generate_cypher(question, mode=mode)
        if gen["unsupported"]:
            return {
                "question": question,
                "mode": mode,
                "status": "unsupported",
                "cypher": "",
                "records": [],
                "answer": f"当前图谱无法回答：{gen['reason']}",
                "linked_entities": gen["linked_entities"],
                "repaired": False,
                "latency_ms": round((time.time() - t_start) * 1000, 1),
            }

        cypher = gen["cypher"]
        ok_ro, ro_msg = is_readonly_cypher(cypher)
        if not ok_ro:
            return {
                "question": question,
                "mode": mode,
                "status": "blocked",
                "cypher": cypher,
                "records": [],
                "answer": f"安全策略拦截：{ro_msg}",
                "linked_entities": gen["linked_entities"],
                "repaired": False,
                "latency_ms": round((time.time() - t_start) * 1000, 1),
            }

        repaired = False
        error_msg = ""
        records = []
        if mode == "full_schema_aware":
            sanitized = self._repair_schema_direction(cypher)
            if sanitized != cypher:
                cypher = sanitized
                repaired = True

        try:
            records = self.client.query_records(cypher, graph=self.graph)
        except Exception as e:
            error_msg = str(e)

        # Trigger Schema-Aware LLM Self-Repair on execution error OR 0-row result with linked entities
        need_repair = (mode == "full_schema_aware") and (
            bool(error_msg) or (len(records) == 0 and bool(gen["linked_entities"]))
        )
        if need_repair:
            diag = (
                f"TuGraph 报错：{error_msg[:260]}"
                if error_msg
                else "查询返回 0 条结果，请检查关系方向（所有关系均从 Disease 指出）或实体名称规范化。"
            )
            repair_sys = (
                "你是 TuGraph Cypher 纠错专家。请根据严格有向 Schema 修复下面的 Cypher 为合法只读查询（所有关系均从 Disease 节点指出），仅输出修复后的单条 Cypher 语句。\n"
                f"{STATIC_SCHEMA}\n{FEWSHOT_EXAMPLES}"
            )
            repair_usr = (
                f"用户问题：{question}\n"
                f"已链接图谱实体：{gen['linked_entities']}\n"
                f"原 Cypher：{cypher}\n"
                f"诊断信息：{diag}\n修复后的 Cypher："
            )
            raw_fix = self._call_llm(repair_sys, repair_usr)
            cypher_fix = self._repair_schema_direction(extract_cypher_from_llm(raw_fix))
            ok_fix, _ = is_readonly_cypher(cypher_fix)
            if ok_fix and not cypher_fix.upper().startswith("UNSUPPORTED"):
                try:
                    fix_records = self.client.query_records(cypher_fix, graph=self.graph)
                    if fix_records or error_msg:
                        records = fix_records
                        cypher = cypher_fix
                        repaired = True
                        error_msg = ""
                except Exception as e2:
                    if error_msg:
                        error_msg = str(e2)

        if error_msg:
            return {
                "question": question,
                "mode": mode,
                "status": "exec_error",
                "cypher": cypher,
                "records": [],
                "error": error_msg[:240],
                "answer": f"Cypher 执行失败：{error_msg[:180]}",
                "linked_entities": gen["linked_entities"],
                "repaired": repaired,
                "latency_ms": round((time.time() - t_start) * 1000, 1),
            }

        if not records:
            return {
                "question": question,
                "mode": mode,
                "status": "empty",
                "cypher": cypher,
                "records": [],
                "answer": "当前图谱中未检索到与该问题直接匹配的结构化知识记录。",
                "linked_entities": gen["linked_entities"],
                "repaired": repaired,
                "latency_ms": round((time.time() - t_start) * 1000, 1),
            }

        # Format human-readable evidence-backed response (matching Slide 27)
        lines = [f"查询到 {len(records)} 条记录："]
        for i, rec in enumerate(records[:10], 1):
            # Pick primary display value
            val = rec.get("target") or next((v for k, v in rec.items() if k not in {"source", "evidence", "status"}), str(rec))
            parts = [f"{i}. {val}"]
            if "count" in rec:
                parts.append(f"数量：{rec['count']}")
            if rec.get("source"):
                parts.append(f"来源：{rec['source']}")
            if rec.get("evidence"):
                parts.append(f"证据：{str(rec['evidence'])[:60]}")
            if rec.get("status"):
                parts.append(f"审核状态：{rec['status']}")
            lines.append("   ".join(parts))

        return {
            "question": question,
            "mode": mode,
            "status": "ok",
            "cypher": cypher,
            "records": records[:20],
            "answer": "\n".join(lines),
            "linked_entities": gen["linked_entities"],
            "repaired": repaired,
            "latency_ms": round((time.time() - t_start) * 1000, 1),
        }
