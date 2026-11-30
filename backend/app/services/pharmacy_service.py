import sqlite3
from datetime import date
from typing import Dict, List, Optional

from fastapi import HTTPException


def deduct_batch_stock_fefo(
    conn: sqlite3.Connection,
    pharmacy_id: int,
    drug_id: int,
    required_qty: int,
    unit_price: float,
    related_order_no: str,
    operator_id: int,
    preferred_batch_id: Optional[int] = None,
) -> List[Dict]:
    """
    药品批次库存扣减（第14条批次管理 + 第12条效期拦截 + 第6课库存不足400拦截）：
    - 已过期批次（expiry_date < today）禁止发药
    - 按近效期先出（FEFO）扣减，或优先扣减指定批次
    - 任一药品库存不足直接抛出 HTTP 400，触发外层事务全部回滚
    """
    if required_qty <= 0:
        raise HTTPException(status_code=400, detail="扣减数量必须大于 0")

    today_str = date.today().isoformat()
    drug = conn.execute("SELECT generic_name FROM drugs WHERE id = ?;", (drug_id,)).fetchone()
    drug_name = drug["generic_name"] if drug else f"ID={drug_id}"

    if preferred_batch_id is not None:
        batches = conn.execute(
            """
            SELECT id, batch_no, expiry_date, quantity
            FROM drug_batches
            WHERE pharmacy_id = ? AND drug_id = ? AND quantity > 0 AND expiry_date >= ?
            ORDER BY CASE WHEN id = ? THEN 0 ELSE 1 END, expiry_date ASC, id ASC;
            """,
            (pharmacy_id, drug_id, today_str, preferred_batch_id),
        ).fetchall()
    else:
        batches = conn.execute(
            """
            SELECT id, batch_no, expiry_date, quantity
            FROM drug_batches
            WHERE pharmacy_id = ? AND drug_id = ? AND quantity > 0 AND expiry_date >= ?
            ORDER BY expiry_date ASC, id ASC;
            """,
            (pharmacy_id, drug_id, today_str),
        ).fetchall()

    total_available = sum(b["quantity"] for b in batches)
    if total_available < required_qty:
        raise HTTPException(
            status_code=400,
            detail=f"药品【{drug_name}】可用有效批次库存不足（需 {required_qty}，当前可用 {total_available}），已拦截发药",
        )

    remaining = required_qty
    deducted_batches: List[Dict] = []

    for b in batches:
        if remaining <= 0:
            break
        take = min(b["quantity"], remaining)
        new_qty = b["quantity"] - take
        conn.execute("UPDATE drug_batches SET quantity = ? WHERE id = ?;", (new_qty, b["id"]))

        total_after = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS qty FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ?;",
            (pharmacy_id, drug_id),
        ).fetchone()["qty"]

        conn.execute(
            """
            INSERT INTO stock_transactions (
                pharmacy_id, drug_id, batch_id, tx_type, quantity_delta,
                balance_after, unit_price, amount, related_order_no, operator_id, remark
            ) VALUES (?, ?, ?, '发药出库', ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                pharmacy_id,
                drug_id,
                b["id"],
                -take,
                total_after,
                unit_price,
                round(take * unit_price, 2),
                related_order_no,
                operator_id,
                f"批次 {b['batch_no']} 发药扣减",
            ),
        )
        deducted_batches.append({"batch_no": b["batch_no"], "qty": take, "expiry_date": b["expiry_date"]})
        remaining -= take

    return deducted_batches
