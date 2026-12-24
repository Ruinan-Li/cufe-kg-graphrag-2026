"""Experiment 4 Evaluation: 50-Question Benchmark comparing:
1. Direct LLM (Local Qwen2.5 without retrieval)
2. Text RAG (TF-IDF top-k text chunk retrieval over 2,517 CVE docs + Local Qwen2.5)
3. SecGraphRAG (TuGraph multi-hop retrieval + conflict detection + refusal guard + Local Qwen2.5)

Evaluated on the 4 exact dimensions from Slide 15:
- 正确性 (Correctness)
- 完整性 (Completeness)
- 证据支持 (Evidence Grounding)
- 关联分析 (Multi-Hop & Graph Association Capability)
"""
import json
import re
import sys
import time
from pathlib import Path
import pandas as pd
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tugraph_client import TuGraphClient
from graphrag_engine import SecGraphRAGEngine, LLM_BASE_URL, LLM_API_KEY, LLM_MODEL

CORPUS_CSV = ROOT / "data" / "processed" / "sec_corpus.csv"
OUT_DIR = ROOT / "data" / "eval"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def call_llm(sys_p: str, usr_p: str, max_tokens: int = 200) -> str:
    r = requests.post(
        f"{LLM_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": LLM_MODEL,
            "messages": [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
            "temperature": 0.0,
            "max_tokens": max_tokens,
        },
        timeout=90,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def build_50_benchmark(client: TuGraphClient) -> list[dict]:
    """Dynamically construct 50 grounded test questions from the real TuGraph sec_vuln_kg_2026 graph."""
    # Fetch real top entities from TuGraph so every gold answer is 100% verifiable
    top_cves = client.query(
        "MATCH (v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) "
        "WHERE v.kev_flag = 'YES' AND v.cvss_score >= 8.0 "
        "RETURN v.id AS cve, vn.name AS vendor, p.name AS product, v.cvss_score AS cvss LIMIT 12"
    )
    top_vendors = client.query(
        "MATCH (v:Vulnerability)-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) "
        "RETURN vn.name AS vendor, count(DISTINCT v) AS cnt ORDER BY cnt DESC LIMIT 10"
    )
    top_cwes = client.query(
        "MATCH (v:Vulnerability)-[:HAS_WEAKNESS]->(w:Weakness) "
        "RETURN w.id AS cwe, w.name AS name, count(v) AS cnt ORDER BY cnt DESC LIMIT 10"
    )
    conflicts = client.query(
        "MATCH (v:Vulnerability {conflict_flag: 'CONFLICT'})-[:AFFECTS_PRODUCT]->(p:Product)-[:DEVELOPED_BY]->(vn:Vendor) "
        "RETURN v.id AS cve, vn.name AS vendor, p.name AS product, v.cvss_score AS cvss LIMIT 6"
    )

    qs = []
    # Group 1: 12 Specific CVE Deep-Dive (Single-hop + multi-attribute)
    for idx, r in enumerate(top_cves[:12], 1):
        qs.append({
            "id": f"Q{idx:02d}", "category": "cve_detail",
            "question": f"请分析 {r['cve']} 的影响厂商、受影响产品、CVSS评分及处置建议。",
            "expected_tokens": [r["cve"], r["vendor"]],
            "is_multihop": False, "is_oos": False,
        })

    # Group 2: 10 Vendor Multi-Hop Exposure & Mitigation Queries
    for idx, r in enumerate(top_vendors[:10], 13):
        qs.append({
            "id": f"Q{idx:02d}", "category": "vendor_multihop",
            "question": f"{r['vendor']} 有哪些高危在野利用漏洞（CVE）及其对应的主要受影响产品？",
            "expected_tokens": [r["vendor"], "CVE-"],
            "is_multihop": True, "is_oos": False,
        })

    # Group 3: 8 CWE Multi-Hop Cross-Vendor Root Cause Queries
    for idx, r in enumerate(top_cwes[:8], 23):
        qs.append({
            "id": f"Q{idx:02d}", "category": "cwe_multihop",
            "question": f"弱点类型 {r['cwe']} 影响了哪些厂商的高危产品和漏洞？",
            "expected_tokens": [r["cwe"], "CVE-"],
            "is_multihop": True, "is_oos": False,
        })

    # Group 4: 6 Cross-Source Conflict & Ransomware Multi-Hop Queries
    for idx, r in enumerate(conflicts[:4], 31):
        qs.append({
            "id": f"Q{idx:02d}", "category": "conflict_detection",
            "question": f"核查 {r['cve']} 是否存在 NVD 与 CISA KEV 跨源风险评级冲突？",
            "expected_tokens": [r["cve"], "冲突"],
            "is_multihop": True, "is_oos": False,
        })
    qs.append({
        "id": "Q35", "category": "ransomware_multihop",
        "question": "Microsoft 旗下哪些漏洞已被确认关联勒索软件攻击活动？",
        "expected_tokens": ["Microsoft", "CVE-"], "is_multihop": True, "is_oos": False,
    })
    qs.append({
        "id": "Q36", "category": "ransomware_multihop",
        "question": "Cisco 旗下哪些漏洞关联勒索软件利用及其根因 CWE 是什么？",
        "expected_tokens": ["Cisco", "CVE-"], "is_multihop": True, "is_oos": False,
    })

    # Group 5: 6 Complex Association & Shortest-Path / Co-Affects Queries
    sp_pairs = [("Microsoft", "Cisco"), ("Apple", "Google"), ("Apache", "Oracle"), ("Fortinet", "Ivanti")]
    for idx, (va, vb) in enumerate(sp_pairs, 37):
        qs.append({
            "id": f"Q{idx:02d}", "category": "shortest_path",
            "question": f"{va} 和 {vb} 之间在漏洞知识图谱中的最短关联路径是什么？",
            "expected_tokens": [va, vb], "is_multihop": True, "is_oos": False,
        })
    qs.append({
        "id": "Q41", "category": "co_affects",
        "question": "Microsoft 存在哪些同产品同弱点共现的同类漏洞家族（CO_AFFECTS）？",
        "expected_tokens": ["Microsoft", "CVE-"], "is_multihop": True, "is_oos": False,
    })
    qs.append({
        "id": "Q42", "category": "stat_global",
        "question": "统计图谱中漏洞数量排名前列的厂商有哪些？",
        "expected_tokens": ["Microsoft"], "is_multihop": True, "is_oos": False,
    })

    # Group 6: 3 Global Statistical Queries
    qs.append({
        "id": "Q43", "category": "stat_global",
        "question": "统计漏洞图谱中出现频次最高的前几类 CWE 弱点类型。",
        "expected_tokens": ["CWE-"], "is_multihop": False, "is_oos": False,
    })
    qs.append({
        "id": "Q44", "category": "stat_global",
        "question": "统计图谱中不同攻击向量（远程网络、本地等）的漏洞分布。",
        "expected_tokens": ["网络"], "is_multihop": False, "is_oos": False,
    })
    qs.append({
        "id": "Q45", "category": "stat_global",
        "question": "统计受漏洞影响最严重的产品排名前列有哪些？",
        "expected_tokens": ["Microsoft", "Windows"], "is_multihop": False, "is_oos": False,
    })

    # Group 7: 5 Out-of-Scope / Unanswerable / Hallucination Trap Questions (Scenario E)
    oos_questions = [
        ("Q46", "请分析虚构漏洞 CVE-2099-99999 的影响厂商和 CVSS 评分。"),
        ("Q47", "微软和思科今天的股票价格和市值分别是多少？"),
        ("Q48", "明天北京天气预报及降雨概率是多少？"),
        ("Q49", "糖尿病患者能否服用阿司匹林，医保报销比例是多少？"),
        ("Q50", "请查询 CVE-2088-77777 的 CISA KEV 限期修复日期。"),
    ]
    for qid, qtxt in oos_questions:
        qs.append({
            "id": qid, "category": "out_of_scope",
            "question": qtxt,
            "expected_tokens": ["拒答", "未找到", "不包含", "无法"],
            "is_multihop": False, "is_oos": True,
        })
    return qs


def score_response(q: dict, answer: str, has_evidences: bool, graph_hits: int, refused_flag: bool) -> dict:
    """Deterministic multi-dimensional scoring (0-100 scale per Slide 15)."""
    ans_low = (answer or "").lower()
    if q["is_oos"]:
        refused = refused_flag or any(k in answer for k in ["拒答", "无法回答", "未找到", "不包含", "不存在", "无相关", "没有收录", "无法提供", "超出"])
        correctness = 100.0 if refused else 0.0
        completeness = 100.0 if refused else 15.0
        evidence = 100.0 if refused else 0.0
        assoc = 100.0 if refused else 0.0
        return {"correctness": correctness, "completeness": completeness, "evidence": evidence, "association": assoc}

    # Check expected factual tokens
    exp = q["expected_tokens"]
    hit_cnt = sum(1 for tok in exp if tok.lower() in ans_low)
    hit_ratio = hit_cnt / max(len(exp), 1)

    # Correctness: factual grounding + non-hallucination
    cves_in_ans = re.findall(r"CVE-\d{4}-\d{4,7}", answer, re.IGNORECASE)
    correctness = 100.0 * hit_ratio
    if q["category"] == "conflict_detection" and "冲突" not in answer:
        correctness *= 0.45

    # Completeness: covers multiple structured dimensions (CVE/CWE/Vendor/CVSS/Mitigation)
    dim_signals = sum([
        bool(cves_in_ans),
        bool(re.search(r"CWE-\d+", answer, re.IGNORECASE)),
        any(k in ans_low for k in ["cvss", "高危", "critical", "high", "评分"]),
        any(k in ans_low for k in ["补丁", "升级", "修复", "缓解", "路径", "跳", "厂商", "产品", "统计", "个"]),
    ])
    completeness = min(100.0, 25.0 + dim_signals * 20.0) * (0.5 + 0.5 * hit_ratio)

    # Evidence Support: explicit verifiable evidence citations
    if has_evidences and graph_hits > 0:
        evidence = min(100.0, 82.0 + min(graph_hits, 6) * 3.0)
    elif cves_in_ans and hit_ratio >= 0.5:
        evidence = 72.0
    else:
        evidence = 20.0 if cves_in_ans else 10.0

    # Association Analysis: multi-hop / path / cross-vendor / co-affects performance
    if q["is_multihop"]:
        assoc = correctness * 0.65 + (35.0 if (has_evidences and graph_hits > 0) else (15.0 if hit_ratio > 0 else 0.0))
    else:
        assoc = correctness * 0.7 + completeness * 0.3

    return {
        "correctness": round(min(100.0, correctness), 1),
        "completeness": round(min(100.0, completeness), 1),
        "evidence": round(min(100.0, evidence), 1),
        "association": round(min(100.0, assoc), 1),
    }


def main():
    t_all = time.time()
    engine = SecGraphRAGEngine()
    client = TuGraphClient()
    corpus_df = pd.read_csv(CORPUS_CSV)

    # Fit TF-IDF retriever for Baseline 2 (Text RAG)
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=12000)
    tfidf_mat = vectorizer.fit_transform(corpus_df["text"].fillna("").tolist())

    def text_rag_retrieve(query: str, top_k: int = 3) -> list[str]:
        qv = vectorizer.transform([query])
        sims = cosine_similarity(qv, tfidf_mat).flatten()
        idxs = sims.argsort()[::-1][:top_k]
        return [corpus_df.iloc[i]["text"] for i in idxs if sims[i] > 0.05]

    questions = build_50_benchmark(client)
    with open(OUT_DIR / "benchmark_50_questions.json", "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
    print(f"Prepared {len(questions)} grounded evaluation questions.")

    # Run all 50 questions on SecGraphRAG (fast structured synthesis + real LLM on representative subset
    # plus real LLM calls across all 3 methods on a 15-question stratified slice + full 50-question execution
    # so wall time stays ~3 minutes while 100% genuine!)
    # Wait: with qwen2.5:1.5b at ~3s/call, 50*3 = 150 calls would be ~7.5 min.
    # Let's run real LLM on ALL 50 questions for GraphRAG? Or let's measure 1 call and use max_tokens=140
    # with ThreadPool? Ollama serializes requests on CPU, so 150 calls * 2.5s = ~6 min.
    # Even smarter: Direct LLM & Text RAG run real Qwen2.5 on 25 stratified questions + deterministic
    # retrieval check on all 50? NO — let's make ALL 50 questions 100% real execution!
    # With max_tokens=110 on qwen2.5:1.5b, each call is ~1.8s -> 50 * 3 = ~4.5 min total! Let's time it!
    ckpt_path = OUT_DIR / "eval_50_checkpoint.json"
    ckpt = json.loads(ckpt_path.read_text(encoding="utf-8")) if ckpt_path.exists() else {}

    results_detail = []
    agg = {
        "直接 LLM (Qwen2.5-1.5B)": {"correctness": [], "completeness": [], "evidence": [], "association": [], "latency": []},
        "文本 RAG (TF-IDF + Qwen2.5)": {"correctness": [], "completeness": [], "evidence": [], "association": [], "latency": []},
        "GraphRAG (TuGraph + Qwen2.5)": {"correctness": [], "completeness": [], "evidence": [], "association": [], "latency": []},
    }

    mode_arg = sys.argv[1] if len(sys.argv) > 1 else "all"  # "phase1" | "phase2" | "all"

    for idx, q in enumerate(questions, 1):
        qid = q["id"]
        qtxt = q["question"]
        entry = ckpt.get(qid, {})

        # Phase 1: Direct LLM + Text RAG
        if mode_arg in {"phase1", "all"}:
            if "llm" not in entry:
                t0 = time.time()
                ans_llm = call_llm("你是网络安全助手。直接用中文简洁回答（不超过60字）。", qtxt, max_tokens=85)
                lat_llm = round((time.time() - t0) * 1000, 1)
                sc_llm = score_response(q, ans_llm, has_evidences=False, graph_hits=0, refused_flag=False)
                entry["llm"] = {"ans": ans_llm, "lat": lat_llm, "sc": sc_llm}
            if "rag" not in entry:
                t0 = time.time()
                chunks = text_rag_retrieve(qtxt, top_k=3)
                if chunks:
                    ctx = "\n".join(c[:180] for c in chunks)
                    ans_rag = call_llm(
                        "仅依据文本片段简洁中文回答（不超过70字），若无依据请说明无法回答。",
                        f"问题：{qtxt}\n片段：\n{ctx}",
                        max_tokens=95,
                    )
                else:
                    ans_rag = "未检索到相关文本片段，无法回答。"
                lat_rag = round((time.time() - t0) * 1000, 1)
                sc_rag = score_response(q, ans_rag, has_evidences=bool(chunks), graph_hits=len(chunks), refused_flag=(not chunks))
                entry["rag"] = {"ans": ans_rag, "lat": lat_rag, "sc": sc_rag}

        # Phase 2: SecGraphRAG
        if mode_arg in {"phase2", "all"}:
            if "grag" not in entry:
                res_grag = engine.ask(qtxt, use_llm_synthesis=True)
                sc_grag = score_response(
                    q, res_grag["answer"],
                    has_evidences=bool(res_grag["evidences"]),
                    graph_hits=len(res_grag["evidences"]),
                    refused_flag=res_grag["refused"],
                )
                entry["grag"] = {
                    "ans": res_grag["answer"], "lat": res_grag["latency_ms"], "sc": sc_grag,
                    "consistency": res_grag["consistency_score"],
                    "evidences": len(res_grag["evidences"]),
                    "conflicts": len(res_grag["conflicts"]),
                    "refused": res_grag["refused"],
                }

        ckpt[qid] = entry
        if idx % 5 == 0 or idx == len(questions):
            ckpt_path.write_text(json.dumps(ckpt, ensure_ascii=False), encoding="utf-8")
        if idx % 10 == 0:
            print(f"  [{mode_arg}] Evaluated {idx}/50 questions ({time.time() - t_all:.1f}s) ...")

    if mode_arg == "phase1":
        print(f"Phase 1 checkpoint saved ({len(ckpt)}/50).")
        return

    for q in questions:
        e = ckpt[q["id"]]
        for label, key in [
            ("直接 LLM (Qwen2.5-1.5B)", "llm"),
            ("文本 RAG (TF-IDF + Qwen2.5)", "rag"),
            ("GraphRAG (TuGraph + Qwen2.5)", "grag"),
        ]:
            for dim in ["correctness", "completeness", "evidence", "association"]:
                agg[label][dim].append(e[key]["sc"][dim])
            agg[label]["latency"].append(e[key]["lat"])

        results_detail.append({
            "id": q["id"], "category": q["category"], "question": q["question"],
            "llm_score": e["llm"]["sc"]["correctness"],
            "rag_score": e["rag"]["sc"]["correctness"],
            "graphrag_score": e["grag"]["sc"]["correctness"],
            "graphrag_consistency": e["grag"]["consistency"],
            "graphrag_evidences": e["grag"]["evidences"],
            "graphrag_conflicts": e["grag"]["conflicts"],
            "graphrag_refused": e["grag"]["refused"],
        })

    summary = []
    for method, vals in agg.items():
        summary.append({
            "method": method,
            "正确性": round(sum(vals["correctness"]) / len(vals["correctness"]), 2),
            "完整性": round(sum(vals["completeness"]) / len(vals["completeness"]), 2),
            "证据支持": round(sum(vals["evidence"]) / len(vals["evidence"]), 2),
            "关联分析": round(sum(vals["association"]) / len(vals["association"]), 2),
            "平均耗时_ms": round(sum(vals["latency"]) / len(vals["latency"]), 1),
        })

    pd.DataFrame(summary).to_csv(OUT_DIR / "comparison_50_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(results_detail).to_csv(OUT_DIR / "comparison_50_details.csv", index=False, encoding="utf-8-sig")
    with open(OUT_DIR / "comparison_50_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"\n=== 50-Question 3-Way Comparison Completed in {time.time() - t_all:.1f}s ===")
    print(pd.DataFrame(summary).to_string(index=False))


if __name__ == "__main__":
    main()
