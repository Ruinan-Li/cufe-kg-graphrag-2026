"""Capture live interactive conversational screenshots of SecGraphRAG Workbench (http://127.0.0.1:8001)."""
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

SHOTS4 = Path("/home/antigravity/cufe-kg-practice/exp4_sec_graphrag/screenshots")
SHOTS4.mkdir(parents=True, exist_ok=True)


def run_chat_and_capture(page, prompt_text: str, out_file: Path, reset: bool = True):
    if reset:
        page.locator(".btn-new").click()
        time.sleep(0.5)
    page.locator("#chatInput").fill(prompt_text)
    page.locator(".btn-send").click()
    # Wait until the loading indicator disappears and real answer renders
    page.wait_for_function(
        "() => !document.body.innerText.includes('正在执行：本地脱敏')",
        timeout=90000,
    )
    time.sleep(1.2)
    # Scroll chat to bottom to show latest subgraph & badges cleanly
    page.evaluate("const el = document.getElementById('chatMessages'); if(el) el.scrollTop = el.scrollHeight;")
    time.sleep(0.5)
    page.screenshot(path=str(out_file))
    print(f"Captured {out_file.name}!")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
        page = ctx.new_page()
        page.goto("http://127.0.0.1:8001", wait_until="networkidle", timeout=30000)
        time.sleep(1.2)

        # Shot 1: Sensitive internal IP/Host/AssetID desensitization + Multi-hop Ransomware Query + SVG Subgraph
        run_chat_and_capture(
            page,
            "请排查内网主机 10.24.88.15 (db-core.corp.internal, ASSET-FIN-2026) 上 Microsoft 存在哪些勒索软件利用漏洞及 CWE 弱点？",
            SHOTS4 / "07_sec_chat_desens_multihop.png",
            reset=True,
        )

        # Shot 2: Cross-source knowledge conflict detection (NVD CVSS vs CISA KEV)
        run_chat_and_capture(
            page,
            "查询系统中存在 NVD 与 CISA KEV 跨源风险评级冲突的漏洞有哪些？",
            SHOTS4 / "08_sec_chat_conflict_alert.png",
            reset=True,
        )

        # Shot 3: Out-of-scope high-trust refusal
        run_chat_and_capture(
            page,
            "明天北京天气如何，微软股票价格是多少？",
            SHOTS4 / "09_sec_chat_oos_refusal.png",
            reset=True,
        )

        # Also click "生成本地大模型研判" on Analytics page and capture full analytics + LLM briefing!
        page.locator("#nav-analytics").click()
        page.wait_for_selector("#centralityTable table tbody tr", timeout=30000)
        page.wait_for_selector("#spGraph svg", timeout=30000)
        page.locator("button:has-text('生成本地大模型研判')").click()
        page.wait_for_function(
            "() => !document.getElementById('llmBriefing').innerText.includes('正在调用') && !document.getElementById('llmBriefing').innerText.includes('点击按钮')",
            timeout=90000,
        )
        time.sleep(0.8)
        page.evaluate("const v = document.getElementById('view-analytics'); if(v) v.scrollTop = v.scrollHeight;")
        time.sleep(0.4)
        page.screenshot(path=str(SHOTS4 / "10_sec_analytics_llm_briefing.png"))
        print("Captured 10_sec_analytics_llm_briefing.png!")

        browser.close()
    print("All Experiment 4 live chat & LLM briefing screenshots captured!")


if __name__ == "__main__":
    main()
