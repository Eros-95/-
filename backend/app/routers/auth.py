import sqlite3
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.database import db_transaction, get_db
from app.schemas.his import LoginRequest
from app.security import create_access_token, get_current_user, require_roles, verify_password
from app.services.audit_service import write_audit_log

router = APIRouter(prefix="/api", tags=["认证与权限"])


@router.post("/auth/login")
def login(body: LoginRequest, request: Request):
    with db_transaction() as conn:
        user = conn.execute(
            "SELECT id, username, password_hash, full_name, role, pharmacy_id, is_active FROM users WHERE username = ?;",
            (body.username,),
        ).fetchone()
        if not user or not user["is_active"] or not verify_password(body.password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="用户名或密码错误",
            )

        token = create_access_token(
            {
                "sub": str(user["id"]),
                "user_id": user["id"],
                "username": user["username"],
                "full_name": user["full_name"],
                "role": user["role"],
                "pharmacy_id": user["pharmacy_id"],
            }
        )
        client_ip = request.client.host if request.client else ""
        write_audit_log(
            conn,
            user_id=user["id"],
            username=user["username"],
            role=user["role"],
            action="登录",
            target_type="user",
            target_id=str(user["id"]),
            detail=f"用户 {user['username']} ({user['role']}) 登录系统",
            ip_address=client_ip,
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": user["id"],
                "username": user["username"],
                "full_name": user["full_name"],
                "role": user["role"],
                "pharmacy_id": user["pharmacy_id"],
            },
        }


@router.get("/auth/me")
def get_me(user: Dict = Depends(get_current_user)):
    return {
        "id": user["user_id"],
        "username": user["username"],
        "full_name": user["full_name"],
        "role": user["role"],
        "pharmacy_id": user.get("pharmacy_id"),
    }


@router.get("/admin/users")
def list_users(
    _: Dict = Depends(require_roles("admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """管理员专属接口（用于第7课越权测试：低权限角色访问必须返回 403）。"""
    rows = conn.execute(
        "SELECT id, username, full_name, role, pharmacy_id, is_active, created_at FROM users ORDER BY id;"
    ).fetchall()
    return [dict(r) for r in rows]
