import json
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from app.config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL, LLM_TIMEOUT_SECONDS

DISCLAIMER_TEXT = "本建议由 AI 生成，仅供参考，请以医生诊断为准"
PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "prescription_review.txt"


def _load_system_prompt() -> str:
    if PROMPT_PATH.exists():
        return PROMPT_PATH.read_text(encoding="utf-8")
    return "你是临床药学辅助审查助手，请输出 JSON 格式的 risk_level、warnings、suggestions。"


def _rule_based_fallback(diagnosis_name: str, drug_names: List[str], patient_age: Optional[int]) -> Dict:
    """降级兜底策略（第11课）：LLM 超时、无 Key 或失败时自动降级为本地规则引擎，确保系统不崩溃。"""
    warnings: List[str] = []
    suggestions: List[str] = []
    risk_level = "低风险"

    joined = " ".join(drug_names)
    if len(drug_names) != len(set(drug_names)):
        risk_level = "中风险"
        warnings.append("检测到处方中存在相同通用名药品重复开具，请核对是否重复用药。")
        suggestions.append("建议合并同通用名药品条目或确认给药频次。")

    if "地西泮" in joined or "可待因" in joined:
        risk_level = "高风险"
        warnings.append("处方包含精神/麻醉控制药品，需严格执行双人核对与专用处方登记。")
        suggestions.append("请核验领药人身份及二级审方签章。")

    if "布洛芬" in joined and "阿莫西林" in joined:
        if risk_level == "低风险":
            risk_level = "中风险"
        warnings.append("布洛芬等非甾体抗炎药可能引起胃肠道刺激，建议餐后服用。")
        suggestions.append("可向患者交代胃肠道不良反应注意事项。")

    if patient_age is not None and (patient_age >= 65 or patient_age <= 12):
        warnings.append(f"患者年龄为 {patient_age} 岁，属于特殊用药人群，请复核单次剂量与肝肾功能。")
        suggestions.append("建议药师发药时重点核对儿童/老年患者用法用量。")

    if not warnings:
        warnings.append("未发现明显配伍禁忌或重复用药风险。")
        suggestions.append("请结合患者过敏史及临床诊断进行常规审方核对。")

    return {
        "risk_level": risk_level,
        "warnings": warnings,
        "suggestions": suggestions,
        "source": "fallback_rules",
        "disclaimer": DISCLAIMER_TEXT,
    }


def review_prescription_ai(
    diagnosis_name: str,
    icd10_code: str,
    drug_names: List[str],
    patient_age: Optional[int] = None,
) -> Dict:
    if not LLM_API_KEY:
        return _rule_based_fallback(diagnosis_name, drug_names, patient_age)

    system_prompt = _load_system_prompt()
    user_content = (
        f"诊断：{diagnosis_name}（ICD-10: {icd10_code or '未填'}）\n"
        f"患者年龄：{patient_age if patient_age is not None else '未知'}\n"
        f"药品列表：{', '.join(drug_names)}"
    )

    try:
        with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(
                f"{LLM_API_BASE.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            risk_level = parsed.get("risk_level", "中风险")
            if risk_level not in ("低风险", "中风险", "高风险"):
                risk_level = "中风险"
            return {
                "risk_level": risk_level,
                "warnings": list(parsed.get("warnings", [])) or ["请结合临床实际复核。"],
                "suggestions": list(parsed.get("suggestions", [])) or ["请药师常规核对用法用量。"],
                "source": "llm",
                "disclaimer": DISCLAIMER_TEXT,
            }
    except Exception:
        return _rule_based_fallback(diagnosis_name, drug_names, patient_age)
