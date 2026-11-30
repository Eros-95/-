# 医院信息系统实验项目开发规范（AGENTS.md）

## 1. 项目定位与技术栈
- **系统名称**：医院信息系统（HIS）—— 药品管理分系统（门诊药房管理功能）
- **业务路线**：A 路线（门诊闭环：登录 → 挂号 → 医生就诊开方 → 门诊收费 → 门诊药房审方发药扣库存 → 统计报表与对账）
- **后端技术栈**：Python 3.11 + FastAPI + SQLite + Pydantic
- **前端技术栈**：React 18 + Vite + TypeScript

## 2. 目录结构规范（第6课工程组织规矩一）
```text
his-outpatient-pharmacy/
├── AGENTS.md                     # 工程规范与 AI 协作约定
├── docker-compose.yml            # 一键启动（前后端 + SQLite 持久化卷）
├── .env.example                  # 环境变量模板（真实密钥绝不入库）
├── .github/workflows/ci.yml      # GitHub Actions CI（pytest + 前端构建）
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py               # FastAPI 入口、CORS、审计日志中间件
│   │   ├── config.py             # 配置与环境变量读取
│   │   ├── database.py           # SQLite 连接、事务上下文、迁移脚本执行
│   │   ├── security.py           # 密码哈希（bcrypt/PBKDF2）、JWT 签发与 RBAC 鉴权
│   │   ├── models/               # 数据库表结构与迁移脚本（禁止删库重建）
│   │   ├── schemas/              # Pydantic 请求/响应模型（前后端字段对齐）
│   │   ├── services/             # 核心业务逻辑（划价、事务扣减、对账、AI 审查、CSV导入）
│   │   ├── routers/              # API 路由（auth, clinic, pharmacy, reports, audit, ai）
│   │   └── prompts/              # AI 独立提示词模板（prescription_review.txt）
│   └── tests/                    # 单元测试 + API 测试
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── index.html
│   └── src/
│       ├── types/                # 与后端 Pydantic 对齐的 TypeScript 类型定义
│       ├── api/                  # Axios/Fetch API 客户端与拦截器
│       ├── components/           # 通用组件（布局、角色导航、AI 提示与免责声明）
│       └── pages/                # 业务页面（登录、挂号、开方、收费、门诊药房工作台、报表与审计）
└── docs/                         # 课程交付文档（功能点清单、范围说明书、安全与CR报告、AI合规自查表）
```

## 3. 核心业务与安全铁律
1. **事务原子性**：
   - 挂号扣减排班号源 + 生成挂号单必须在一个数据库事务内完成。
   - 门诊收费（创建收费单 + 标记处方已收费）及发药核对扣减批次库存必须走数据库事务；库存不足返回 HTTP 400 拦截，数据库表层加 `CHECK (quantity >= 0)` 约束。
2. **金额后端计算**：
   - 划价与收费金额必须由后端按药品档案 `unit_price * quantity` 计算，严禁信任前端传入的价格或总金额。
3. **认证与 RBAC 权限**：
   - 4 种角色：`admin`（管理员）、`doctor`（医生）、`cashier`（收费员）、`pharmacist`（药师）。
   - 密码加盐哈希存储；JWT 携带角色信息；越权返回 HTTP 403，未登录返回 HTTP 401。
   - 收费员不能开药，药师不能修改药品单价，医生不能查看收费流水。
4. **患者隐私脱敏**：
   - 患者身份证号在数据库与接口展示中均采用脱敏格式（如 `110101********1234`），列表页仅展示脱敏后四位。
5. **改表不删库**：
   - 新增字段通过 `migrations.py` 先检查列是否存在再 `ALTER TABLE`，禁止删库重建。
6. **AI 增强伦理底线**：
   - 处方合理性审查仅作辅助提醒，界面必须显示免责声明：`"本建议由 AI 生成，仅供参考，请以医生诊断为准"`。
   - LLM 调用必须设置 10 秒超时与本地规则引擎降级兜底。
