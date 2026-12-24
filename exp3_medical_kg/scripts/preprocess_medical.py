"""Preprocess real Chinese Medical Dialogue Dataset (IM_5000_33000.csv) into a clean 200-QA corpus."""
import re
from pathlib import Path
import pandas as pd

RAW_CSV = Path(__file__).resolve().parent.parent / "data" / "raw" / "IM_5000_33000.csv"
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET_DEPTS = ["心血管科", "神经科", "消化科", "肝病科"]

# Keywords that ensure selected clinical QAs actually discuss diseases, symptoms, drugs, or exams
MEDICAL_SIGNALS = [
    "高血压", "冠心病", "心律失常", "心肌炎", "心力衰竭", "心绞痛",
    "癫痫", "脑梗", "偏头痛", "神经衰弱", "失眠", "面瘫", "脑出血",
    "胃炎", "胃溃疡", "十二指肠溃疡", "反流性食管炎", "胃食管反流", "肠炎", "消化不良",
    "乙肝", "脂肪肝", "肝硬化", "丙肝", "胆囊炎", "甲肝",
]


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"感谢您的.*?咨询[，。！]*", "", text)
    return text.strip()


def main():
    df = pd.read_csv(RAW_CSV, encoding="gb18030", on_bad_lines="skip")
    raw_total = len(df)
    print(f"Loaded raw CSV: {raw_total:,} rows, columns={list(df.columns)}")
    print("Department distribution (top 8):")
    print(df["department"].value_counts().head(8))

    df = df.dropna(subset=["department", "title", "ask", "answer"]).copy()
    for col in ["department", "title", "ask", "answer"]:
        df[col] = df[col].astype(str).map(clean_text)

    df = df[df["department"].isin(TARGET_DEPTS)]
    df = df[(df["ask"].str.len() >= 15) & (df["answer"].str.len() >= 40) & (df["answer"].str.len() <= 450)]
    df = df.drop_duplicates(subset=["title"]).reset_index(drop=True)

    # Prefer rich QAs containing target medical entities
    pattern = "|".join(MEDICAL_SIGNALS)
    rich_mask = (df["title"] + " " + df["ask"] + " " + df["answer"]).str.contains(pattern, regex=True)
    rich_df = df[rich_mask].copy()

    selected_parts = []
    for dept in TARGET_DEPTS:
        sub = rich_df[rich_df["department"] == dept].head(50)
        if len(sub) < 50:
            extra = df[(df["department"] == dept) & (~df.index.isin(sub.index))].head(50 - len(sub))
            sub = pd.concat([sub, extra])
        selected_parts.append(sub)

    # Interleave so Q001..Q040 has exactly 10 from each of the 4 departments
    rows = []
    for i in range(50):
        for part in selected_parts:
            if i < len(part):
                rows.append(part.iloc[i].to_dict())

    out_df = pd.DataFrame(rows)
    out_df.insert(0, "qa_id", [f"Q{idx:03d}" for idx in range(1, len(out_df) + 1)])
    out_df["full_text"] = out_df["title"] + " " + out_df["ask"] + " " + out_df["answer"]

    out_path = OUT_DIR / "medical_qa_200.csv"
    out_df.to_csv(out_path, index=False, encoding="utf-8-sig")
    out_df.head(40).to_csv(OUT_DIR / "medical_qa_40_eval.csv", index=False, encoding="utf-8-sig")

    print(f"\nSaved {len(out_df)} cleaned QAs to {out_path}")
    print("Department counts in 200-QA corpus:")
    print(out_df["department"].value_counts())
    print("\nDepartment counts in 40-QA eval subset:")
    print(out_df.head(40)["department"].value_counts())
    print("\nSample Q001-Q004:")
    for _, r in out_df.head(4).iterrows():
        print(f"  {r['qa_id']} [{r['department']}] {r['title']} -> {r['answer'][:70]}...")


if __name__ == "__main__":
    main()
