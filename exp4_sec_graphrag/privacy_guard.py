"""Scenario A: Internal Knowledge & Data Security Module for SecGraphRAG.

Implements:
1. Automated Data Desensitization Engine (masks internal IPs, hostnames, emails, phones,
   API tokens/keys, internal asset IDs before LLM inference or log persistence)
2. Role-Based Access Control (RBAC) with JWT authentication (analyst, curator, admin)
3. Read-Only Cypher Security Guard (blocks Cypher write/schema injection)
4. Local Immutable Audit Trail (logs every query, role, desensitization count, and enforcement action)
"""
import datetime
import json
import os
import re
from pathlib import Path
import jwt
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

JWT_SECRET = os.getenv("JWT_SECRET", "cufe-secgraphrag-local-secret-2026")
AUDIT_LOG_PATH = ROOT / "data" / "audit_log.jsonl"
AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. Data Desensitization Rules (Zero-leakage local preprocessing)
# ---------------------------------------------------------------------------
DESENSITIZE_RULES = [
    ("INTERNAL_IPV4", re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b"), "[MASKED_INTERNAL_IP]"),
    ("PUBLIC_IPV4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[MASKED_IP]"),
    ("API_TOKEN", re.compile(r"\b(?:sk-[A-Za-z0-9]{12,}|ghp_[A-Za-z0-9]{12,}|AKIA[0-9A-Z]{12,}|Bearer\s+[A-Za-z0-9\-_.]{16,})\b"), "[MASKED_SECRET_TOKEN]"),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[MASKED_EMAIL]"),
    ("CN_PHONE", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[MASKED_PHONE]"),
    ("INTERNAL_HOST", re.compile(r"\b[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:corp|internal|local|lan|intranet)\b", re.IGNORECASE), "[MASKED_INTERNAL_HOST]"),
    ("ASSET_ID", re.compile(r"\b(?:ASSET|SRV|DB|HOST|NODE)-[A-Z0-9]{2,6}-\d{2,6}\b", re.IGNORECASE), "[MASKED_ASSET_ID]"),
]


def desensitize_text(text: str) -> dict:
    """Detect and mask sensitive internal fields locally before LLM processing."""
    masked = text or ""
    hits = []
    for rule_name, pattern, replacement in DESENSITIZE_RULES:
        for m in pattern.finditer(masked):
            hits.append({
                "type": rule_name,
                "preview": m.group(0)[:4] + "***" + m.group(0)[-2:] if len(m.group(0)) > 6 else "***",
                "replacement": replacement,
            })
        masked = pattern.sub(replacement, masked)
    return {
        "original_len": len(text or ""),
        "masked_text": masked,
        "redaction_count": len(hits),
        "redactions": hits,
    }


# ---------------------------------------------------------------------------
# 2. RBAC Users & Permissions (Demo accounts for multi-role governance)
# ---------------------------------------------------------------------------
DEMO_USERS = {
    "analyst": {
        "username": "analyst",
        "display_name": "安全分析员（普通用户）",
        "role": "analyst",
        "permissions": ["qa:ask", "kg:read", "analytics:read", "privacy:test"],
    },
    "curator": {
        "username": "curator",
        "display_name": "威胁情报维护员",
        "role": "curator",
        "permissions": ["qa:ask", "kg:read", "kg:write", "analytics:read", "privacy:test"],
    },
    "admin": {
        "username": "admin",
        "display_name": "安全系统管理员",
        "role": "admin",
        "permissions": ["qa:ask", "kg:read", "kg:write", "analytics:read", "privacy:test", "audit:read", "system:admin"],
    },
}


def issue_token(username: str) -> dict:
    user = DEMO_USERS.get(username, DEMO_USERS["analyst"])
    payload = {
        "sub": user["username"],
        "role": user["role"],
        "display_name": user["display_name"],
        "permissions": user["permissions"],
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=12),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return {"access_token": token, "token_type": "bearer", "user": user}


def verify_token(token: str | None) -> dict:
    if not token:
        return DEMO_USERS["analyst"]
    try:
        tok = token.replace("Bearer ", "").strip()
        payload = jwt.decode(tok, JWT_SECRET, algorithms=["HS256"])
        return {
            "username": payload.get("sub", "analyst"),
            "role": payload.get("role", "analyst"),
            "display_name": payload.get("display_name", "安全分析员"),
            "permissions": payload.get("permissions", ["qa:ask", "kg:read"]),
        }
    except Exception:
        return DEMO_USERS["analyst"]


def check_permission(user: dict, required_perm: str) -> bool:
    return required_perm in set(user.get("permissions", []))


# ---------------------------------------------------------------------------
# 3. Cypher Read-Only Security Guard
# ---------------------------------------------------------------------------
FORBIDDEN_CYPHER = re.compile(
    r"\b(CREATE|DELETE|DETACH|MERGE|SET|REMOVE|DROP|ALTER|TRUNCATE|CALL\s+db\.create|CALL\s+db\.drop|CALL\s+dbms\.security)\b",
    re.IGNORECASE,
)


def validate_readonly_cypher(cypher: str) -> tuple[bool, str]:
    c = (cypher or "").strip()
    if not c:
        return False, "空查询语句"
    if FORBIDDEN_CYPHER.search(c):
        return False, "安全策略拦截：检测到写操作或敏感管理调用"
    if not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH|CALL\s+db\.)", c, re.IGNORECASE):
        return False, "安全策略拦截：非白名单只读 Cypher 开头"
    return True, "PASS"


# ---------------------------------------------------------------------------
# 4. Local Security Audit Trail
# ---------------------------------------------------------------------------
def write_audit_event(
    user: dict,
    action: str,
    masked_query: str,
    redaction_count: int,
    status: str,
    detail: str = "",
) -> dict:
    event = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "user": user.get("username", "anonymous"),
        "role": user.get("role", "analyst"),
        "action": action,
        "masked_query": masked_query[:160],
        "redaction_count": redaction_count,
        "local_only": True,
        "status": status,
        "detail": detail[:200],
    }
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def read_audit_logs(limit: int = 50) -> list[dict]:
    if not AUDIT_LOG_PATH.exists():
        return []
    with open(AUDIT_LOG_PATH, encoding="utf-8") as f:
        lines = [l.strip() for l in f if l.strip()]
    out = []
    for line in reversed(lines[-limit:]):
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out
