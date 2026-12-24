"""Import classroom demo CSV data (8 nodes, 6 edges) into medical_course_2026 and verify."""
import csv
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tugraph_rest import TuGraphREST

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
GRAPH = os.getenv("TUGRAPH_DEMO_GRAPH", "medical_course_2026")
DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"

DEMO_NODES = [
    ("Disease", "D001", "糖尿病", "以高血糖为主要特征的慢性代谢性疾病"),
    ("Disease", "D002", "高血压", "以体循环动脉血压升高为主要特征的心血管疾病"),
    ("Symptom", "S001", "多饮", "口渴、饮水量明显增多"),
    ("Symptom", "S002", "多尿", "排尿次数及尿量明显增加"),
    ("Symptom", "S003", "头晕", "头部昏沉或眩晕感"),
    ("Drug", "DR001", "二甲双胍", "2型糖尿病一线口服降糖药物"),
    ("Department", "DEP001", "内分泌科", "诊治内分泌及代谢性疾病的临床科室"),
    ("Examination", "EX001", "空腹血糖检测", "评估空腹状态下血糖水平的基础检验"),
]

DEMO_EDGES = [
    ("Disease", "D001", "HAS_SYMPTOM", "Symptom", "S001", "糖尿病典型临床表现之一为多饮"),
    ("Disease", "D001", "HAS_SYMPTOM", "Symptom", "S002", "糖尿病典型临床表现之一为多尿"),
    ("Disease", "D001", "USES_DRUG", "Drug", "DR001", "2型糖尿病常用一线药物为二甲双胍"),
    ("Disease", "D001", "BELONGS_TO", "Department", "DEP001", "糖尿病就诊科室为内分泌科"),
    ("Disease", "D001", "REQUIRES_EXAM", "Examination", "EX001", "糖尿病筛查与诊断需行空腹血糖检测"),
    ("Disease", "D002", "HAS_SYMPTOM", "Symptom", "S003", "高血压患者常见头晕症状"),
]


def write_demo_csvs():
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    with open(DEMO_DIR / "demo_nodes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["label", "id", "name", "description"])
        w.writerows(DEMO_NODES)
    with open(DEMO_DIR / "demo_edges.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["src_label", "src_id", "rel_type", "dst_label", "dst_id", "evidence"])
        w.writerows(DEMO_EDGES)


def main():
    write_demo_csvs()
    client = TuGraphREST(graph=GRAPH)

    with open(DEMO_DIR / "demo_nodes.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cypher = (
                f"CREATE (n:{row['label']} {{id: '{row['id']}', name: '{row['name']}', "
                f"description: '{row['description']}'}})"
            )
            client.run_cypher(cypher, graph=GRAPH)

    with open(DEMO_DIR / "demo_edges.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cypher = (
                f"MATCH (a:{row['src_label']} {{id: '{row['src_id']}'}}), "
                f"(b:{row['dst_label']} {{id: '{row['dst_id']}'}}) "
                f"CREATE (a)-[:{row['rel_type']} {{evidence: '{row['evidence']}'}}]->(b)"
            )
            client.run_cypher(cypher, graph=GRAPH)

    print(f"Imported {len(DEMO_NODES)} nodes and {len(DEMO_EDGES)} edges into '{GRAPH}'.")


if __name__ == "__main__":
    main()
