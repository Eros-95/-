from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import ALLOWED_ORIGINS
from app.models import init_db, seed_demo_data
from app.routers import auth, clinic, pharmacy, reports

app = FastAPI(
    title="医院信息系统（HIS）— 药品管理分系统（门诊药房管理）",
    version="1.0.0",
    description="基于《医院信息系统基本功能规范》实现的门诊闭环与门诊药房管理子系统",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    seed_demo_data()


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "his-outpatient-pharmacy"}


app.include_router(auth.router)
app.include_router(clinic.router)
app.include_router(pharmacy.router)
app.include_router(reports.router)

from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    def serve_frontend_root():
        return FileResponse(str(FRONTEND_DIST / "index.html"))

    # SPA fallback:dist 根目录的资源(图片等)按文件返回,其余路径回退到 index.html
    @app.get("/{full_path:path}")
    def serve_frontend_spa(full_path: str):
        if full_path:
            candidate = FRONTEND_DIST / full_path
            if candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
