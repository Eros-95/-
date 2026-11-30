# 第 9 课《部署与运维》操作指南

本项目已按第 9 课规范配齐 **Docker 容器化**、**GitHub Actions CI/CD** 与 **Vercel + Render 云部署** 配置。

## 方案一：本地 Docker 一键拉起（Slide 5 & 10）
确保电脑已安装并启动 Docker Desktop，在项目根目录执行：
```bash
cp .env.example .env
docker compose up --build
```
- 前端访问：`http://localhost:5173`
- 后端接口文档：`http://localhost:8000/docs`
- 数据持久化：SQLite 数据库保存在 `sqlite_data` 卷中，重启容器数据不丢失。

---

## 方案二：免费云端部署拿公网 HTTPS 地址（Slide 8 & 12）
> 无需别人装 Python 或 Node.js，任何电脑/手机浏览器打开公网链接即可直接演示。

1. **推送代码到 GitHub**：
   - 将本仓库 push 到 GitHub（`.gitignore` 已屏蔽 `.env` 与 `*.db`，真实密钥绝不入库）。
   - GitHub Actions（`.github/workflows/ci.yml`）会自动运行后端 `pytest` 和前端 `npm run build`。
2. **Render 部署后端**：
   - 登录 [Render](https://render.com) → **New + → Blueprint**（或 Web Service），关联你的 GitHub 仓库（根目录已提供 `render.yaml`）。
   - Root Directory 填 `backend`，Build Command 填 `pip install -r requirements.txt`，Start Command 填 `uvicorn app.main:app --host 0.0.0.0 --port $PORT`。
   - 在 Environment Variables 填入 `JWT_SECRET` 与 `ALLOWED_ORIGINS`（填下一步 Vercel 分配给你的 `https://xxx.vercel.app` 地址）。
   - 部署完成后复制 Render 给你的后端 HTTPS 地址，例如 `https://his-pharmacy-api.onrender.com`。
3. **Vercel 部署前端**：
   - 登录 [Vercel](https://vercel.com) → **Add New Project** → 导入同一个 GitHub 仓库。
   - **Root Directory** 选择 `frontend`。
   - 在 **Environment Variables** 添加：`VITE_API_BASE_URL` = `https://his-pharmacy-api.onrender.com`（上一步的 Render 地址，末尾不要加斜杠）。
   - 点击 **Deploy**，拿到公网 `https://xxx.vercel.app` 地址，手机热点也能直接打开。

## 答辩前必看排坑提示（Slide 12 FAQ）
- **接口 404**：检查 Vercel 的 `VITE_API_BASE_URL` 是否填对后端地址，以及 Render 的 `ALLOWED_ORIGINS` 是否包含 Vercel 域名（修改环境变量后需触发一次 Redeploy）。
- **Render 免费实例休眠**：免费版 15 分钟无访问会休眠，**答辩演示前 10 分钟提前打开一次网址唤醒预热**。
