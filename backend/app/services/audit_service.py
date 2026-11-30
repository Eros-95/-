import sqlite3
from typing import Optional


def write_audit_log(
    conn: sqlite3.Connection,
    user_id: Optional[int],
    username: str,
    role: str,
    action: str,
    target_type: str = "",
    target_id: str = "",
    detail: str = "",
    ip_address: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (user_id, username, role, action, target_type, target_id, detail, ip_address)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (user_id, username, role, action, target_type, str(target_id), detail, ip_address),
    )
