# 云部署清单(GitHub + Render + Vercel)

> 本文件由部署准备流程生成。代码已通过:前端 `npm run build` 成功、后端云端同款配置冒烟测试(建库/播种/登录/报表)通过。剩余步骤需要**你自己的账号登录**,按顺序做即可。

## 已验证的代码适配点(不用改)

| 要点 | 位置 | 状态 |
| --- | --- | --- |
| 前端读取后端地址 | `frontend/src/api/client.ts:1` → `import.meta.env.VITE_API_BASE_URL` | ✅ 支持 |
| 后端读取数据库路径 | `backend/app/config.py:8` → `DATABASE_URL` | ✅ 支持 |
| 后端读取跨域白名单 | `backend/app/config.py:14-21` → `ALLOWED_ORIGINS`(逗号分隔) | ✅ 支持 |
| CORS 中间件 | `backend/app/main.py:14-20` | ✅ 已挂载 |
| 首次启动建库+播种账号 | `backend/app/main.py:23-26` → `init_db() + seed_demo_data()` | ✅ 自动 |
| Render 服务声明 | `render.yaml` | ✅ 已提供 |
| 忽略敏感/大文件 | `.gitignore`(node_modules、dist、.env、*.db、backend/data 等) | ✅ 已补齐 |
| 演示账号 | 四种角色见 `README.md`,如 `pharmacist1 / Pharma@123` | ✅ 播种生成 |

## 第 1 步:推送代码到 GitHub(约 3 分钟)

1. 浏览器登录 github.com → 右上 `+` → **New repository**
   - Repository name 建议 `his-outpatient-pharmacy`
   - 保持 **Public**(教程要求)**或 Private**(Render/Vercel 也能读 Private,只需授权)
   - **不要**勾选 "Add a README / .gitignore / license"(避免冲突)
   - 点 **Create repository**
2. 创建后页面会显示几条命令。把仓库已经躺在哪里的问题解决:
   - 本项目目录已在本地 `git init` 并提交过(commit `5271559`,分支 `main`)
   - 复制页面上的仓库地址(形如 `https://github.com/你的用户名/his-outpatient-pharmacy.git`)
   - 在**项目根目录**打开终端,执行:
     ```bash
     git remote add origin https://github.com/你的用户名/his-outpatient-pharmacy.git
     git branch -M main
     git push -u origin main
     ```
   - 第一次推送会弹 GitHub 登录窗(或要求输入用户名 + Personal Access Token)。Token 创建:GitHub 头像 → Settings → Developer settings → Personal access tokens → Generate new token,勾 `repo` 权限。
3. 推送完,仓库里应能看到 `backend/`、`frontend/`、`render.yaml` 等,且**没有** `node_modules`。

## 第 2 步:部署后端(Render,约 5 分钟)

1. 浏览器打开 https://render.com 注册/登录(建议用 GitHub 账号登录,可减少一步授权)
2. 首页 **New +** → **Web Service** → 选你自己的 GitHub 仓库 `his-outpatient-pharmacy`
3. 表单按教程填:
   - **Root Directory**: `backend`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - 实例类型选 **Free**(够用)
4. 环境变量(点 Advanced 或创建后再加):
   - `DATABASE_URL` = `/tmp/his_pharmacy.db`(Render 免费层可写;注意重启会重置数据,演示够用;要持久化需加磁盘盘)
   - `JWT_SECRET` = 任意长随机串(render.yaml 已配自动生成,可保持)
   - `ALLOWED_ORIGINS` = 先填 `http://localhost:5173`,第 4 步部署完前端再回来改成 Vercel 地址
   - `LLM_API_KEY` 可不填(演示账号不影响;AI 审查功能无 Key 时返回兜底提示)
5. **Deploy Web Service**。等构建完成(约 2-4 分钟),顶部出现形如 `https://his-outpatient-pharmacy-api.onrender.com` 的地址。记下来备用。

## 第 3 步:部署前端(Vercel,约 5 分钟)

1. 浏览器打开 https://vercel.com 注册/登录(GitHub 账号登录最顺)
2. **Add New Project** → 导入同一个仓库 `his-outpatient-pharmacy`
3. **Root Directory** 点 **Edit** → 选 `frontend`
4. **Environment Variables** 添加一条:
   - **Name**: `VITE_API_BASE_URL`
   - **Value**: `https://his-outpatient-pharmacy-api.onrender.com`(第 2 步的后端地址,**末尾不要加 /**)
5. **Deploy**。完成后的地址形如 `https://his-outpatient-pharmacy.vercel.app`。

## 第 4 步:放行跨域(最后一步,必做)

回到 Render → 你的 Web Service → **Environment** → 把 `ALLOWED_ORIGINS` 改成:
```
https://his-outpatient-pharmacy.vercel.app,http://localhost:5173
```
(用你第 3 步的真实地址替换) → **Save Changes** 自动重启生效。

保存后等片刻(http://status.render.com 可看构建状态),用下面的探测确认后端活着:
```
curl -X POST https://his-outpatient-pharmacy-api.onrender.com/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"pharmacist1","password":"Pharma@123"}'
```
返回含 `access_token` 即成功。然后浏览器打开 Vercel 地址,用任意演示账号登录即完成部署。

## 常见问题
- **Vercel 页面上后端 404**:`VITE_API_BASE_URL` 填错(多了 `/`、https 漏写、或地址还没部署完)。改环境变量后需 **Redeploy** 才生效。
- **登录提示 CORS 错误**:第 4 步没做或地址不一致(前端是 `https://xxx.vercel.app`,后端白名单必须完全一致,不能带末尾斜杠)。
- **数据重启后没了**:免费层 SQLite 在临时盘,重启重置。属预期;正式使用请给 Render 加 Disk 并把 `DATABASE_URL` 指向该盘。