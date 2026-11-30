# restaurant-ms — 餐饮管理系统

> 中小型餐饮门店的一体化管理系统：覆盖「桌台与排队 → 点餐 → 厨房制作（KDS）→ 结账收银 → 库存进销 → 经营报表」全链路。

## 项目简介

restaurant-ms 是一套**前后端分离**的餐饮管理系统，面向中小型餐饮门店（堂食正餐、茶饮/快餐双业态）：

- **双业态支持**：同一系统通过门店级配置支持「堂食正餐模式」（桌台 + 排队取号）与「茶饮/快餐模式」（无桌台、自取号、先付后做），订单-支付-出品核心链路共用。
- **多渠道**：堂食 + 扫码点餐 + 外卖平台对接 + 多门店总部管理 + 财务对接。
- **业务主线**：桌台/排队 → 点餐 → KDS 厨房显示（制作中/已出品）→ 多方式支付结账（现金/微信/支付宝）→ 按 BOM 自动扣减库存 → 经营报表。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 18 + TypeScript + Vite |
| 后端 | Python 3.12 + FastAPI + SQLAlchemy + Alembic |
| 数据库 | PostgreSQL |
| 部署 | Docker Compose（隔离环境，所有服务绑定 127.0.0.1） |
| 流水线 | AI 多智能体协同开发框架（五道门禁：lint / build / test / health / e2e） |

## 目录结构

```
restaurant-ms/
├── docs/                 # 需求、架构、API 契约、流水线状态
│   ├── requirements.md   # 需求文档（每条需求附可测验收标准）
│   ├── architecture.md   # 技术选型与架构设计
│   └── api-spec.yaml     # 接口契约
├── frontend/             # React 18 + TypeScript + Vite（店员端/收银/KDS）
├── backend/              # Python 3.12 + FastAPI（routers/models/services/migrations）
├── tests/                # 集成 / e2e / 性能 / 安全用例（独立于业务代码）
├── deploy/               # Docker Compose 隔离环境 IaC
├── scripts/              # 五入口门禁脚本（lint/build/test/health/e2e）
└── pipeline/             # AI 流水线编排配置
```

## 快速开始

### 一键隔离环境（推荐）

```bash
cd deploy
docker compose up -d --build
# 后端 http://127.0.0.1:8000/health
# 前端 http://127.0.0.1
```

### 本机开发模式

**后端（终端 1）：**

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate     # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head                                # 数据库迁移
uvicorn app.main:app --reload --port 8000
```

**前端（终端 2）：**

```bash
cd frontend
npm install
npm run dev        # http://localhost:3000
```

## 门禁脚本

统一入口是根目录 `scripts/` 五道门禁，任何 CI 与 AI 智能体只认真实退出码：

```bash
bash scripts/lint.sh   # 静态检查 / 格式
bash scripts/build.sh  # 构建产物
bash scripts/test.sh   # 单元测试 + 覆盖率
bash scripts/health.sh # 部署后健康检查
bash scripts/e2e.sh    # 集成 / UI 测试
```

## 提交规范

Conventional Commits：

```
<type>(<scope>): <subject>
type: feat | fix | docs | test | refactor | chore | perf | security
scope: frontend | backend | docs | deploy | scripts | ci
```

分支模型：`main`（受保护）← `develop` ← `feature/*`

## 文档

- [需求文档](docs/requirements.md) — 每条功能需求附可执行/可观测的验收标准
- [架构设计](docs/architecture.md) — 技术选型、架构图、接口契约
- [API 契约](docs/api-spec.yaml) — OpenAPI 接口规范
- [项目约定](docs/00-项目约定.md) — 环境操作细节、端口表、分步命令

## License

未定 —— 如需开源请补充 LICENSE 文件。
