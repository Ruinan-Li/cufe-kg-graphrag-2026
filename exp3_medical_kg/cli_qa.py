"""Interactive CLI for Medical Knowledge Graph QA (matches Slide 27 format)."""
import sys
from text2cypher import MedicalText2Cypher


def run_interactive():
    engine = MedicalText2Cypher()
    print("===== 医学知识图谱问答系统（TuGraph + 本地 Qwen2.5）=====")
    print("请输入问题（输入 exit 退出）")
    while True:
        try:
            q = input("\n问题> ").strip()
        except EOFError:
            break
        if not q:
            continue
        if q.lower() in {"exit", "quit", "q"}:
            print("问答结束。")
            break
        res = engine.ask(q, mode="full_schema_aware")
        if res.get("cypher"):
            print(f"[生成 Cypher] {res['cypher']}")
        print(res["answer"])


def run_demo_session():
    """Run a scripted multi-question demo showcasing answered & out-of-scope queries."""
    engine = MedicalText2Cypher()
    demo_questions = [
        "癫痫可以做哪些检查？",
        "高血压有哪些常见症状？",
        "胃炎常用什么药物治疗？",
        "哪些疾病既需要做胃镜检查又使用奥美拉唑治疗？",
        "治疗高血压需要多少钱？",
    ]
    print("===== 医学知识图谱问答系统（TuGraph + 本地 Qwen2.5）=====")
    print("请输入问题（输入 exit 退出）")
    for q in demo_questions:
        print(f"\n问题> {q}")
        res = engine.ask(q, mode="full_schema_aware")
        if res.get("cypher"):
            print(f"[生成 Cypher] {res['cypher']}")
        print(res["answer"])
    print("\n问题> exit")
    print("问答结束。")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        run_demo_session()
    else:
        run_interactive()
