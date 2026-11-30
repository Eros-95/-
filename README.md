# 医院信息系统（HIS）—— 药品管理分系统（门诊药房管理功能）

本项目严格遵循《医院信息系统基本功能规范》（卫办发〔2002〕116号）及课程第 4–12 课工程规范，采用 **路线 A（门诊闭环）** 架构，实现 **登录 → 挂号 → 医生开方 → 门诊收费 → 门诊药房审方发药扣库存 → 统计报表与对账** 的完整闭环，并完整落地《门诊药房管理功能》14 项核心功能（含第 14 条药品批次管理）。

## 技术栈
- **后端**：Python 3.11 + FastAPI + SQLite + Pydantic
- **前端**：React 18 + Vite + TypeScript
- **部署与 CI**：Docker + docker-compose + GitHub Actions

## 快速启动

### 方式一：本地开发启动
1. 启动后端（8000 端口）：
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
2. 启动前端（5173 端口）：
```bash
cd frontend
npm install
npm run dev
```

### 方式二：Docker Compose 一键启动
```bash
cp .env.example .env
docker compose up --build
```

## 运行自动化测试
```bash
cd backend
python3 -m unittest discover -s tests -v
# 或使用 pytest（含覆盖率）：
pytest -v --cov=app --cov-report=term-missing
```

## 演示账号（4 种 RBAC 角色）
| 角色 | 用户名 | 密码 | 权限范围 |
| :--- | :--- | :--- | :--- |
| 系统管理员 (`admin`) | `admin` | `Admin@123` | 全系统管理、药品改价、用户管理、审计日志 |
| 门诊医生 (`doctor`) | `doctor1` | `Doctor@123` | 接诊、开具处方与 ICD-10 诊断、AI 审查（不可看收费流水） |
| 门诊收费员 (`cashier`) | `cashier1` | `Cashier@123` | 挂号、患者建档、门诊收费与流水查询（不可开药） |
| 门诊药师 (`pharmacist`) | `pharmacist1` | `Pharma@123` | 审方发药、批次/效期管理、入库确认、对账与日/月/年结（不可改药价） |

## 交付文档索引
- `AGENTS.md`：工程目录规范、核心事务与安全红线
- `docs/01_功能点清单与项目范围说明书.md`：门诊药房 15 条功能逐条实现标注、ER 关系与非功能要求
- `docs/02_安全审查与AI_Code_Review报告.md`：安全审查表、敏感信息自查、AI Code Review 实录、AI 合规自查表及区域平台思考题
