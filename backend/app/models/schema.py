import sqlite3
from typing import Optional

from app.database import get_connection

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS pharmacies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    require_two_level_audit INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'doctor', 'cashier', 'pharmacist')),
    pharmacy_id INTEGER REFERENCES pharmacies(id),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    location TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '主治医师',
    department_id INTEGER NOT NULL REFERENCES departments(id),
    specialty TEXT NOT NULL DEFAULT '',
    user_id INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    gender TEXT NOT NULL CHECK(gender IN ('男', '女', '未知')),
    birth_date TEXT NOT NULL,
    id_card_masked TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    schedule_date TEXT NOT NULL,
    period TEXT NOT NULL CHECK(period IN ('上午', '下午', '急诊')),
    total_slots INTEGER NOT NULL CHECK(total_slots >= 0),
    remaining_slots INTEGER NOT NULL CHECK(remaining_slots >= 0),
    UNIQUE(doctor_id, schedule_date, period)
);

CREATE TABLE IF NOT EXISTS reg_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reg_no TEXT NOT NULL UNIQUE,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    schedule_id INTEGER NOT NULL REFERENCES schedules(id),
    status TEXT NOT NULL CHECK(status IN ('候诊', '就诊', '完成', '取消')),
    queue_no INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS drugs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    generic_name TEXT NOT NULL,
    trade_name TEXT NOT NULL DEFAULT '',
    alias_name TEXT NOT NULL DEFAULT '',
    specification TEXT NOT NULL,
    dosage_form TEXT NOT NULL,
    insurance_type TEXT NOT NULL CHECK(insurance_type IN ('甲类', '乙类', '自费')),
    insurance_code TEXT NOT NULL DEFAULT '',
    manufacturer TEXT NOT NULL DEFAULT '',
    drug_source TEXT NOT NULL DEFAULT '集中采购',
    drug_attribute TEXT NOT NULL DEFAULT '普通药品',
    drug_category TEXT NOT NULL DEFAULT '西药',
    pack_size INTEGER NOT NULL DEFAULT 1 CHECK(pack_size >= 1),
    unit_price REAL NOT NULL CHECK(unit_price >= 0),
    min_stock_alert INTEGER NOT NULL DEFAULT 20 CHECK(min_stock_alert >= 0),
    is_controlled INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(generic_name, specification, manufacturer)
);

CREATE TABLE IF NOT EXISTS drug_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    drug_id INTEGER NOT NULL REFERENCES drugs(id),
    batch_no TEXT NOT NULL,
    expiry_date TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity >= 0),
    cost_price REAL NOT NULL DEFAULT 0 CHECK(cost_price >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE(pharmacy_id, drug_id, batch_no)
);

CREATE TABLE IF NOT EXISTS prescriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rx_no TEXT NOT NULL UNIQUE,
    reg_order_id INTEGER NOT NULL REFERENCES reg_orders(id),
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    diagnosis_name TEXT NOT NULL,
    icd10_code TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK(status IN ('待收费', '已收费', '一审通过', '已发药', '已退药', '已作废')),
    total_amount REAL NOT NULL DEFAULT 0 CHECK(total_amount >= 0),
    receiver_name TEXT NOT NULL DEFAULT '',
    reviewer_id INTEGER REFERENCES users(id),
    dispenser_id INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    paid_at TEXT,
    reviewed_at TEXT,
    dispensed_at TEXT
);

CREATE TABLE IF NOT EXISTS prescription_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL REFERENCES prescriptions(id) ON DELETE CASCADE,
    drug_id INTEGER NOT NULL REFERENCES drugs(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL CHECK(unit_price >= 0),
    subtotal REAL NOT NULL CHECK(subtotal >= 0),
    dosage_note TEXT NOT NULL DEFAULT '遵医嘱'
);

CREATE TABLE IF NOT EXISTS charge_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    charge_no TEXT NOT NULL UNIQUE,
    prescription_id INTEGER NOT NULL UNIQUE REFERENCES prescriptions(id),
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    total_amount REAL NOT NULL CHECK(total_amount >= 0),
    payment_method TEXT NOT NULL CHECK(payment_method IN ('医保统筹', '微信', '支付宝', '现金', '银行卡')),
    cashier_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS inpatient_admissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admission_no TEXT NOT NULL UNIQUE,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    ward_bed TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('在院', '已出院')),
    admitted_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS inpatient_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    admission_id INTEGER NOT NULL REFERENCES inpatient_admissions(id),
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    drug_id INTEGER NOT NULL REFERENCES drugs(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL CHECK(unit_price >= 0),
    total_amount REAL NOT NULL CHECK(total_amount >= 0),
    dosage_note TEXT NOT NULL DEFAULT '每日一次，遵医嘱',
    status TEXT NOT NULL CHECK(status IN ('待划价记账', '已记账待发药', '已摆药发药', '已停嘱')),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    billed_at TEXT,
    dispensed_at TEXT,
    dispenser_id INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS inpatient_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admission_id INTEGER NOT NULL REFERENCES inpatient_admissions(id),
    order_id INTEGER NOT NULL REFERENCES inpatient_orders(id),
    amount REAL NOT NULL CHECK(amount >= 0),
    operator_id INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS stock_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    drug_id INTEGER NOT NULL REFERENCES drugs(id),
    batch_id INTEGER REFERENCES drug_batches(id),
    tx_type TEXT NOT NULL CHECK(tx_type IN (
        '入库确认', '发药出库', '退药入库',
        '调拨出库', '调拨入库', '盘点调整',
        '报损出库', '调换出库', '调换入库'
    )),
    quantity_delta INTEGER NOT NULL,
    balance_after INTEGER NOT NULL CHECK(balance_after >= 0),
    unit_price REAL NOT NULL DEFAULT 0,
    amount REAL NOT NULL DEFAULT 0,
    related_order_no TEXT NOT NULL DEFAULT '',
    operator_id INTEGER REFERENCES users(id),
    remark TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS purchase_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_no TEXT NOT NULL UNIQUE,
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    status TEXT NOT NULL CHECK(status IN ('草稿', '已发往药库', '药库已确认')),
    total_estimated_amount REAL NOT NULL DEFAULT 0,
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS purchase_plan_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL REFERENCES purchase_plans(id) ON DELETE CASCADE,
    drug_id INTEGER NOT NULL REFERENCES drugs(id),
    current_stock INTEGER NOT NULL,
    min_stock_alert INTEGER NOT NULL,
    suggested_qty INTEGER NOT NULL CHECK(suggested_qty > 0),
    estimated_amount REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS warehouse_outbound_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outbound_no TEXT NOT NULL UNIQUE,
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    status TEXT NOT NULL CHECK(status IN ('待入库确认', '已入库确认')),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    confirmed_at TEXT,
    confirmed_by INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS warehouse_outbound_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outbound_id INTEGER NOT NULL REFERENCES warehouse_outbound_orders(id) ON DELETE CASCADE,
    drug_id INTEGER NOT NULL REFERENCES drugs(id),
    batch_no TEXT NOT NULL,
    expiry_date TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    cost_price REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS pharmacy_settlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pharmacy_id INTEGER NOT NULL REFERENCES pharmacies(id),
    period_type TEXT NOT NULL CHECK(period_type IN ('日结', '月结', '年结')),
    period_label TEXT NOT NULL,
    opening_qty INTEGER NOT NULL,
    inbound_qty INTEGER NOT NULL,
    outbound_qty INTEGER NOT NULL,
    book_closing_qty INTEGER NOT NULL,
    physical_closing_qty INTEGER NOT NULL,
    is_balanced INTEGER NOT NULL,
    book_amount REAL NOT NULL,
    physical_amount REAL NOT NULL,
    operator_id INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT NOT NULL DEFAULT 'anonymous',
    role TEXT NOT NULL DEFAULT 'guest',
    action TEXT NOT NULL,
    target_type TEXT NOT NULL DEFAULT '',
    target_id TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    ip_address TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table});").fetchall()
    return any(r["name"] == column for r in rows)


def run_migrations(conn: sqlite3.Connection) -> None:
    """增量迁移脚本（第6课规矩二：先检查列存在性再 ALTER TABLE，严禁删库重建）。"""
    migrations = [
        ("drugs", "alias_name", "ALTER TABLE drugs ADD COLUMN alias_name TEXT NOT NULL DEFAULT '';"),
        ("pharmacies", "require_two_level_audit", "ALTER TABLE pharmacies ADD COLUMN require_two_level_audit INTEGER NOT NULL DEFAULT 0;"),
    ]
    for table, col, ddl in migrations:
        if not _column_exists(conn, table, col):
            conn.execute(ddl)


def init_db(db_path: Optional[str] = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        run_migrations(conn)
        conn.commit()
    finally:
        conn.close()
