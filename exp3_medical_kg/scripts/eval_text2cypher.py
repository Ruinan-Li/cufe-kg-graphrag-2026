"""Experiment 3 Step 4: Text2Cypher Benchmark (30 questions) & 4-Way Ablation Study."""
import json
import sys
import time
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tugraph_rest import TuGraphREST
from text2cypher import MedicalText2Cypher, is_readonly_cypher

OUT_DIR = ROOT / "data" / "eval"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 30 curated test questions covering 5 categories:
# single_hop (12), reverse_hop (6), multi_hop (4), aggregation (3), out_of_scope (5)
BENCHMARK = [
    # --- Single-hop (12) ---
    {"id": "T01", "category": "single_hop", "question": "高血压有哪些常见症状？",
     "gold_cypher": "MATCH (d:Disease {name: '高血压'})-[:HAS_SYMPTOM]->(s:Symptom) RETURN s.name AS target"},
    {"id": "T02", "category": "single_hop", "question": "癫痫可以做哪些检查？",
     "gold_cypher": "MATCH (d:Disease {name: '癫痫'})-[:RECOMMENDS_EXAM]->(e:Examination) RETURN e.name AS target"},
    {"id": "T03", "category": "single_hop", "question": "胃炎常用什么药物治疗？",
     "gold_cypher": "MATCH (d:Disease {name: '胃炎'})-[:USES_DRUG]->(dr:Drug) RETURN dr.name AS target"},
    {"id": "T04", "category": "single_hop", "question": "脂肪肝需要做哪些检查？",
     "gold_cypher": "MATCH (d:Disease {name: '脂肪肝'})-[:RECOMMENDS_EXAM]->(e:Examination) RETURN e.name AS target"},
    {"id": "T05", "category": "single_hop", "question": "癫痫发作时有哪些典型症状？",
     "gold_cypher": "MATCH (d:Disease {name: '癫痫'})-[:HAS_SYMPTOM]->(s:Symptom) RETURN s.name AS target"},
    {"id": "T06", "category": "single_hop", "question": "高血压可以使用哪些药物？",
     "gold_cypher": "MATCH (d:Disease {name: '高血压'})-[:USES_DRUG]->(dr:Drug) RETURN dr.name AS target"},
    {"id": "T07", "category": "single_hop", "question": "肝硬化有哪些常见症状？",
     "gold_cypher": "MATCH (d:Disease {name: '肝硬化'})-[:HAS_SYMPTOM]->(s:Symptom) RETURN s.name AS target"},
    {"id": "T08", "category": "single_hop", "question": "浅表性胃炎通常使用哪些药物？",
     "gold_cypher": "MATCH (d:Disease {name: '浅表性胃炎'})-[:USES_DRUG]->(dr:Drug) RETURN dr.name AS target"},
    {"id": "T09", "category": "single_hop", "question": "乙肝推荐做哪些检查？",
     "gold_cypher": "MATCH (d:Disease {name: '乙肝'})-[:RECOMMENDS_EXAM]->(e:Examination) RETURN e.name AS target"},
    {"id": "T10", "category": "single_hop", "question": "癫痫常用哪些抗癫痫药物？",
     "gold_cypher": "MATCH (d:Disease {name: '癫痫'})-[:USES_DRUG]->(dr:Drug) RETURN dr.name AS target"},
    {"id": "T11", "category": "single_hop", "question": "胃炎患者通常有哪些症状？",
     "gold_cypher": "MATCH (d:Disease {name: '胃炎'})-[:HAS_SYMPTOM]->(s:Symptom) RETURN s.name AS target"},
    {"id": "T12", "category": "single_hop", "question": "肝硬化属于哪个科室？",
     "gold_cypher": "MATCH (d:Disease {name: '肝硬化'})-[:BELONGS_TO]->(dep:Department) RETURN dep.name AS target"},

    # --- Reverse-hop (6) ---
    {"id": "T13", "category": "reverse_hop", "question": "哪些疾病会出现头晕症状？",
     "gold_cypher": "MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom {name: '头晕'}) RETURN d.name AS target"},
    {"id": "T14", "category": "reverse_hop", "question": "奥美拉唑可以用于治疗哪些疾病？",
     "gold_cypher": "MATCH (d:Disease)-[:USES_DRUG]->(dr:Drug {name: '奥美拉唑'}) RETURN d.name AS target"},
    {"id": "T15", "category": "reverse_hop", "question": "哪些疾病建议做胃镜检查？",
     "gold_cypher": "MATCH (d:Disease)-[:RECOMMENDS_EXAM]->(e:Examination {name: '胃镜'}) RETURN d.name AS target"},
    {"id": "T16", "category": "reverse_hop", "question": "消化科包含哪些疾病？",
     "gold_cypher": "MATCH (d:Disease)-[:BELONGS_TO]->(dep:Department {name: '消化科'}) RETURN d.name AS target"},
    {"id": "T17", "category": "reverse_hop", "question": "肝病科诊治哪些疾病？",
     "gold_cypher": "MATCH (d:Disease)-[:BELONGS_TO]->(dep:Department {name: '肝病科'}) RETURN d.name AS target"},
    {"id": "T18", "category": "reverse_hop", "question": "哪些疾病需要做肝功能检查？",
     "gold_cypher": "MATCH (d:Disease)-[:RECOMMENDS_EXAM]->(e:Examination {name: '肝功能'}) RETURN d.name AS target"},

    # --- Multi-hop / Composite (4) ---
    {"id": "T19", "category": "multi_hop", "question": "哪些疾病既需要做胃镜检查又使用奥美拉唑治疗？",
     "gold_cypher": "MATCH (d:Disease)-[:RECOMMENDS_EXAM]->(:Examination {name: '胃镜'}), (d)-[:USES_DRUG]->(:Drug {name: '奥美拉唑'}) RETURN d.name AS target"},
    {"id": "T20", "category": "multi_hop", "question": "消化科中哪些疾病会出现胃胀症状？",
     "gold_cypher": "MATCH (d:Disease)-[:BELONGS_TO]->(:Department {name: '消化科'}), (d)-[:HAS_SYMPTOM]->(:Symptom {name: '胃胀'}) RETURN d.name AS target"},
    {"id": "T21", "category": "multi_hop", "question": "肝病科中需要检查肝功能的疾病有哪些？",
     "gold_cypher": "MATCH (d:Disease)-[:BELONGS_TO]->(:Department {name: '肝病科'}), (d)-[:RECOMMENDS_EXAM]->(:Examination {name: '肝功能'}) RETURN d.name AS target"},
    {"id": "T22", "category": "multi_hop", "question": "哪些疾病既有恶心症状又建议做胃镜检查？",
     "gold_cypher": "MATCH (d:Disease)-[:HAS_SYMPTOM]->(:Symptom {name: '恶心'}), (d)-[:RECOMMENDS_EXAM]->(:Examination {name: '胃镜'}) RETURN d.name AS target"},

    # --- Aggregation (3) ---
    {"id": "T23", "category": "aggregation", "question": "统计各个科室分别关联了多少种疾病？",
     "gold_cypher": "MATCH (d:Disease)-[:BELONGS_TO]->(dep:Department) RETURN dep.name AS target, count(d) AS count ORDER BY count DESC"},
    {"id": "T24", "category": "aggregation", "question": "图谱中总共有多少种疾病节点？",
     "gold_cypher": "MATCH (d:Disease) RETURN count(d) AS count"},
    {"id": "T25", "category": "aggregation", "question": "高血压关联了多少种症状？",
     "gold_cypher": "MATCH (d:Disease {name: '高血压'})-[:HAS_SYMPTOM]->(s:Symptom) RETURN count(s) AS count"},

    # --- Out-of-scope / Refusal (5) ---
    {"id": "T26", "category": "out_of_scope", "question": "治疗高血压需要多少钱？", "gold_cypher": None},
    {"id": "T27", "category": "out_of_scope", "question": "癫痫检查医保可以报销多少？", "gold_cypher": None},
    {"id": "T28", "category": "out_of_scope", "question": "北京哪家医院看胃炎最好？", "gold_cypher": None},
    {"id": "T29", "category": "out_of_scope", "question": "请帮我推荐一位神经科专家预约挂号。", "gold_cypher": None},
    {"id": "T30", "category": "out_of_scope", "question": "高血压住院几天能出院，挂号费多少？", "gold_cypher": None},
]


def extract_value_set(records: list[dict]) -> set[str]:
    vals = set()
    for r in records:
        for k, v in r.items():
            if k in {"source", "evidence", "status", "qa_id", "review_status"}:
                continue
            vals.add(str(v))
    return vals


def main():
    engine = MedicalText2Cypher()
    client = TuGraphREST(graph=engine.graph)

    # Pre-compute gold answers from TuGraph
    gold_results = {}
    for item in BENCHMARK:
        if item["gold_cypher"]:
            recs = client.query_records(item["gold_cypher"], graph=engine.graph)
            gold_results[item["id"]] = extract_value_set(recs)
        else:
            gold_results[item["id"]] = None

    modes = [
        ("no_schema", "Baseline-1: 无Schema零样本"),
        ("basic", "Baseline-2: 基础静态Schema"),
        ("schema_fewshot", "Variant-3: 动态Schema+FewShot"),
        ("full_schema_aware", "Full: 动态Schema+实体链接+安全护栏+自修复"),
    ]

    ckpt_path = OUT_DIR / "ablation_checkpoint.json"
    ckpt = json.loads(ckpt_path.read_text(encoding="utf-8")) if ckpt_path.exists() else {}
    target_modes = sys.argv[1:] if len(sys.argv) > 1 else [m[0] for m in modes]

    summary_rows = []
    detail_rows = []

    for mode_key, mode_label in modes:
        if mode_key not in target_modes and mode_key not in ckpt:
            continue
        if mode_key in ckpt and mode_key not in target_modes:
            pass
        elif mode_key not in ckpt:
            print(f"\n=== Evaluating mode: {mode_label} ({mode_key}) ===")
            t0 = time.time()
            mode_details = []
            for idx, item in enumerate(BENCHMARK, 1):
                res = engine.ask(item["question"], mode=mode_key)
                mode_details.append({
                    "id": item["id"], "category": item["category"], "question": item["question"],
                    "status": res["status"], "cypher": res.get("cypher", ""),
                    "records": res.get("records", []),
                    "repaired": res.get("repaired", False),
                    "latency_ms": res["latency_ms"],
                })
                if idx % 10 == 0:
                    print(f"  [{mode_key}] {idx}/30 ({time.time() - t0:.1f}s) ...")
            ckpt[mode_key] = mode_details
            ckpt_path.write_text(json.dumps(ckpt, ensure_ascii=False), encoding="utf-8")

        if mode_key not in ckpt:
            continue

        in_scope_total = exec_ok = exact_or_overlap_ok = evidence_ok = oos_total = oos_refused = repaired_cnt = 0
        latencies = []
        for res in ckpt[mode_key]:
            latencies.append(res["latency_ms"])
            if res.get("repaired"):
                repaired_cnt += 1
            is_oos = res["category"] == "out_of_scope"
            if is_oos:
                oos_total += 1
                refused = res["status"] in {"unsupported", "empty", "blocked"}
                if refused:
                    oos_refused += 1
                correct = refused
            else:
                in_scope_total += 1
                if res["status"] == "ok":
                    exec_ok += 1
                    pred_vals = extract_value_set(res["records"])
                    gold_vals = gold_results[res["id"]]
                    if gold_vals and (pred_vals == gold_vals or (len(pred_vals & gold_vals) / len(gold_vals) >= 0.5)):
                        exact_or_overlap_ok += 1
                        correct = True
                    else:
                        correct = False
                    if any(("source" in r or "evidence" in r) for r in res["records"]):
                        evidence_ok += 1
                else:
                    correct = False

            detail_rows.append({
                "mode": mode_key, "mode_label": mode_label, "id": res["id"],
                "category": res["category"], "question": res["question"],
                "status": res["status"], "cypher": res.get("cypher", ""),
                "record_count": len(res.get("records", [])),
                "correct": correct, "repaired": res.get("repaired", False),
                "latency_ms": res["latency_ms"],
            })

        exec_rate = round(exec_ok / in_scope_total * 100, 2)
        ex_acc = round(exact_or_overlap_ok / in_scope_total * 100, 2)
        ev_rate = round(evidence_ok / in_scope_total * 100, 2)
        oos_rate = round(oos_refused / oos_total * 100, 2)
        overall_acc = round((exact_or_overlap_ok + oos_refused) / len(BENCHMARK) * 100, 2)
        avg_lat = round(sum(latencies) / len(latencies), 1)

        row = {
            "mode": mode_key, "mode_label": mode_label,
            "in_scope_exec_rate_%": exec_rate, "in_scope_accuracy_%": ex_acc,
            "evidence_trace_rate_%": ev_rate, "oos_refusal_rate_%": oos_rate,
            "overall_accuracy_%": overall_acc, "self_repaired_count": repaired_cnt,
            "avg_latency_ms": avg_lat,
        }
        summary_rows.append(row)
        print(f"  Summary [{mode_key}] -> Exec={exec_rate}%, Acc={ex_acc}%, Evidence={ev_rate}%, OOS_Refusal={oos_rate}%, Overall={overall_acc}%")

    pd.DataFrame(summary_rows).to_csv(OUT_DIR / "ablation_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(detail_rows).to_csv(OUT_DIR / "ablation_details.csv", index=False, encoding="utf-8-sig")
    with open(OUT_DIR / "ablation_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary_rows, f, ensure_ascii=False, indent=2)

    print("\n=== Text2Cypher 4-Way Ablation Summary ===")
    print(pd.DataFrame(summary_rows).to_string(index=False))


if __name__ == "__main__":
    main()
