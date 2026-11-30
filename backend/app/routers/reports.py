import csv
import io
import sqlite3
from datetime import date
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.database import get_db
from app.schemas.his import AIReviewRequest, AIReviewResponse
from app.security import get_current_user, require_roles
from app.services.ai_service import review_prescription_ai

router = APIRouter(prefix="/api", tags=["统计报表、审计与AI辅助"])


@router.get("/reports/summary")
def get_summary_report(
    target_date: Optional[str] = Query(default=None),
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第3条 + 第10课：统计今日挂号量、收费金额汇总、日处方量及各类别处方量。"""
    day = target_date or date.today().isoformat()
    reg_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM reg_orders WHERE date(created_at) = ? AND status != '取消';",
        (day,),
    ).fetchone()["cnt"]

    charge_row = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS amt FROM charge_orders WHERE date(created_at) = ?;",
        (day,),
    ).fetchone()

    rx_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM prescriptions WHERE date(created_at) = ?;",
        (day,),
    ).fetchone()["cnt"]

    dispensed_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM prescriptions WHERE status = '已发药' AND date(dispensed_at) = ?;",
        (day,),
    ).fetchone()["cnt"]

    category_rows = conn.execute(
        """
        SELECT d.drug_category, COUNT(DISTINCT pr.id) AS rx_count, COALESCE(SUM(pi.quantity), 0) AS item_qty,
               COALESCE(SUM(pi.subtotal), 0) AS total_amount
        FROM prescription_items pi
        JOIN prescriptions pr ON pi.prescription_id = pr.id
        JOIN drugs d ON pi.drug_id = d.id
        WHERE date(pr.created_at) = ?
        GROUP BY d.drug_category;
        """,
        (day,),
    ).fetchall()

    return {
        "date": day,
        "registration_count": reg_cnt,
        "charge_count": charge_row["cnt"],
        "charge_amount": round(charge_row["amt"], 2),
        "prescription_count": rx_cnt,
        "dispensed_count": dispensed_cnt,
        "category_breakdown": [dict(r) for r in category_rows],
    }


@router.get("/reports/export-csv")
def export_report_csv(
    target_date: Optional[str] = Query(default=None),
    _: Dict = Depends(require_roles("admin", "pharmacist", "cashier")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第10课加分项：导出日处方与发药统计报表 CSV（含 UTF-8 BOM 防止 Excel 乱码）。"""
    day = target_date or date.today().isoformat()
    rows = conn.execute(
        """
        SELECT pr.rx_no, p.name AS patient_name, doc.name AS doctor_name,
               pr.diagnosis_name, pr.icd10_code, pr.status, pr.total_amount,
               pr.created_at, pr.dispensed_at
        FROM prescriptions pr
        JOIN patients p ON pr.patient_id = p.id
        JOIN doctors doc ON pr.doctor_id = doc.id
        WHERE date(pr.created_at) = ?
        ORDER BY pr.id DESC;
        """,
        (day,),
    ).fetchall()

    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(["处方号", "患者姓名", "开方医生", "临床诊断", "ICD-10编码", "状态", "金额(元)", "开方时间", "发药时间"])
    for r in rows:
        writer.writerow([
            r["rx_no"], r["patient_name"], r["doctor_name"], r["diagnosis_name"],
            r["icd10_code"], r["status"], f"{r['total_amount']:.2f}", r["created_at"], r["dispensed_at"] or "",
        ])

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=pharmacy_report_{day}.csv"},
    )


@router.get("/audit-logs")
def list_audit_logs(
    username: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    _: Dict = Depends(require_roles("admin", "pharmacist")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第10课：操作审计日志查询（按用户/动作/时间过滤）。"""
    sql = "SELECT * FROM audit_logs WHERE 1=1"
    params = []
    if username:
        sql += " AND username LIKE ?"
        params.append(f"%{username}%")
    if action:
        sql += " AND action LIKE ?"
        params.append(f"%{action}%")
    if start_date:
        sql += " AND date(created_at) >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date(created_at) <= ?"
        params.append(end_date)
    sql += " ORDER BY id DESC LIMIT 200;"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@router.post("/ai/prescription-review", response_model=AIReviewResponse)
def ai_prescription_review(
    body: AIReviewRequest,
    _: Dict = Depends(get_current_user),
):
    """第11课加分项：AI 处方合理性审查提醒（固定 JSON、10秒超时降级、强制免责声明）。"""
    return review_prescription_ai(
        diagnosis_name=body.diagnosis_name,
        icd10_code=body.icd10_code,
        drug_names=body.drug_names,
        patient_age=body.patient_age,
    )
