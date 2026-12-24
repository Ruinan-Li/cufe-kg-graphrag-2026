# 中央财经大学信息学院 · 2026年秋《专业综合实践》

本仓库包含《专业综合实践》**实验 3（医疗知识图谱对话系统）**与**实验 4（面向网络安全漏洞应急响应的高可信本地 GraphRAG 智能应用系统 SecGraphRAG）**的完整可运行源代码、数据处理与知识图谱构建脚本、TuGraph 4.5.2 Schema 与查询语句、评测测试集、系统实机截图及**两份可直接交付的 PDF 完整实验报告**。

## 交付 PDF 报告

- **实验 3 交付报告**：[`deliverables/专业综合实践-实验3-医疗知识图谱对话系统-实验报告.pdf`](deliverables/专业综合实践-实验3-医疗知识图谱对话系统-实验报告.pdf)
- **实验 4 交付报告**：[`deliverables/专业综合实践-实验4-基于安全漏洞知识图谱的GraphRAG智能应用系统-综合实践报告.pdf`](deliverables/专业综合实践-实验4-基于安全漏洞知识图谱的GraphRAG智能应用系统-综合实践报告.pdf)

---

## 实验 3：医疗知识图谱对话系统（`exp3_medical_kg/`）

- **真实数据源**：Chinese Medical Dialogue Dataset（`Toyhom/Chinese-medical-dialogue-data/IM_内科/内科5000-33000.csv`，原始 220,606 条，清洗采样心血管科/神经科/消化科/肝病科共 200 条问答与 40 条评测集）。
- **TuGraph 图谱**：
  - 课堂演示图 `medical_course_2026`（5 类点 / 4 类边 / 8 节点 / 6 边 + FastAPI Swagger 实测）。
  - 医疗问答知识图谱 `medical_kg_2026`（5 类点 / 4 类边 / **101 节点 / 148 证据边**，六维综合质量得分 **Q = 92.61 / 100**）。
- **核心实验成果**：
  - 4 种实体抽取方法对比评测（`Rule-Naive` F1=50.63% → `LLM-NER` F1=54.87% → `Rule-Improved` F1=94.81% → `Hybrid` F1=100.00%）。
  - 原生 Schema 感知 Text2Cypher + 30 题四组消融对比（综合准确率 `3.33% → 20.00% → 83.33% → 90.00%`，越界拒答率 **100%**）。

### 快速运行（实验 3）
```bash
cd exp3_medical_kg
python3 scripts/test_connection.py
python3 scripts/init_schema.py && python3 scripts/import_demo.py && python3 scripts/verify_graph.py
python3 scripts/extract_and_build_kg.py
python3 cli_qa.py --demo
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

---

## 实验 4：SecGraphRAG 网络安全漏洞智能分析与问答系统（`exp4_sec_graphrag/`）

- **真实公开数据源（零模拟数据）**：
  - **CISA Known Exploited Vulnerabilities (KEV) Catalog**（`v2026.12.23`，1,867 条在野积极利用漏洞）
  - **NIST NVD Official CVE-2024 / CVE-2025 JSON Feeds**（跨源匹配 367 条并精选 650 条 2025 高危 CVE，总计 **2,517 条真实安全漏洞记录**）
- **TuGraph 规模（9/9 指标超越“鼓励达到”标准）**：
  - 图项目 `sec_vuln_kg_2026`：**6 类实体节点（4,597 个）**、**6 类语义关系边（13,310 条）**、**88 处跨源知识冲突**、**12 类典型 Cypher（含 6 类多跳查询）**、**50 题三方基线评测集**。
- **四项业务场景约束全落地**：
  - **场景 A（内部知识与数据安全·核心）**：100% 本地 Ollama (`qwen2.5:1.5b`) 零外传推理 + 7 类敏感信息实时脱敏 + JWT 多角色 RBAC 鉴权 + Cypher 只读注入拦截 + 本地审计日志。
  - **场景 C（对话式智能工作台）**：三栏式 Web 工作台，支持多轮上下文、历史会话、交互式 SVG 子图可视化与四步检索追踪。
  - **场景 E（高可信知识问答）**：逐条证据溯源、NVD vs CISA KEV 跨源冲突告警、无依据越界拒答与一致性评分。
  - **场景 F（复杂关联分析与辅助决策）**：跨厂商最短风险路径（Shortest Path）、PageRank/介数中心性、Louvain 社区发现（Modularity=0.7733）与本地大模型安全加固研判。

### 快速运行（实验 4）
```bash
cd exp4_sec_graphrag
python3 scripts/build_sec_kg.py
python3 -m uvicorn backend.app:app --host 127.0.0.1 --port 8001
# 浏览器打开 http://127.0.0.1:8001
```

## 原始大文件获取说明
因原始全量语料 `exp3_medical_kg/data/raw/IM_5000_33000.csv`（100 MB）及 NVD 压缩包超过 GitHub 单文件体积限制，仓库内保留完整清洗后的处理数据、图谱节点/边 CSV、评测集与来源获取命令：
- 医疗语料：`https://raw.githubusercontent.com/Toyhom/Chinese-medical-dialogue-data/master/Data_数据/IM_内科/内科5000-33000.csv`
- CISA KEV：`https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json`
- NIST NVD Feeds：`https://github.com/fkie-cad/nvd-json-data-feeds/releases`
