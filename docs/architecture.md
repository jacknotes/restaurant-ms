# 架构设计 — 餐饮管理系统（restaurant-ms）

> 版本：v0.2　日期：2026-11-30　状态：待评审
> 变更记录：
> - v0.1：初始架构设计。
> - v0.2：评审确认——对外依赖策略固化为"Provider 接口先行，全部 Mock 验收"（新增 §10）；分支策略修正（文档提交位于 develop）。
> 上游文档：[requirements.md](./requirements.md) v0.4（需求条目编号 FR-x/NFR-x 在本文中直接引用）
> 接口契约：[api-spec.yaml](./api-spec.yaml)

## 1. 技术选型

| 层 | 技术 | 版本基线 | 理由 |
|---|---|---|---|
| 前端 | React 18 + TypeScript + Vite | 沿用现有 | 生态最大，类型安全 |
| 前端路由/状态 | react-router-dom + @tanstack/react-query | v6 / v5 | 多角色工作台需要路由分区；服务端状态（桌台/订单/KDS 轮询）交给 Query 的缓存与自动重取 |
| 后端 | Python 3.12 + FastAPI | 沿用现有 | 自动生成 OpenAPI，pydantic 契约校验 |
| ORM/迁移 | SQLAlchemy 2.0 + Alembic | 2.x / 1.x | 声明式模型 + 可版本化迁移；金额/状态机约束下沉数据库 |
| 数据库 | PostgreSQL 16 | 16.x | 事务 + `SELECT ... FOR UPDATE` 行锁支撑 FR-3-8 并发裁决与 NFR-13 库存扣减；JSONB 存外卖原始报文 |
| 缓存/队列 | **不引入 Redis** | — | 当前规模（单店 ≤20 并发）用 PG 行锁 + 轮询即可满足 NFR-1/2；外卖回传重试用 `delivery_outbox` 表 + 后台任务，少一个运维组件 |
| 实时性 | HTTP 轮询（3s） | — | 满足 NFR-2（≤5s）；保留升级到 SSE 的接口形态（列表接口天然兼容） |
| 认证 | JWT（HS256）+ bcrypt | — | FR-7-1/2；密码哈希 bcrypt，token 短时效（2h）+ 停用即时校验（查库比对 enabled） |
| 打印 | 浏览器打印（window.print + 小票模板 CSS） | — | FR-7-6 P2，免硬件驱动；专用硬件走 PoC 不承诺 |
| 测试 | pytest / Vitest + Playwright | 沿用现有 | 五入口门禁契约不变 |
| 部署 | Docker Compose + Nginx | 沿用现有 | 隔离红线不变；新增 postgres 服务见 §8 |

**明确不引入**（与需求 §4.12 对齐）：消息队列、微服务拆分、独立会员/储值模块、HR 模块。

## 2. 系统架构图

```mermaid
graph TB
    subgraph Client
        W[店长/服务员/收银工作台] 
        K[KDS 厨房显示]
        C[顾客扫码 H5 点餐]
    end
    subgraph Edge
        N[Nginx :80]
    end
    subgraph Backend[FastAPI :8000]
        API[API 路由层 /api/v1]
        CB[回调入口 /callbacks/*]
        SVC[服务层：订单/支付/库存/对账]
        OUT[Outbox 重试任务]
        P[Provider 适配器：Mock 支付 / Mock 外卖]
    end
    DB[(PostgreSQL 16)]
    EXT[外部平台（沙箱/Mock）]

    W --> N; K --> N; C --> N
    N -->|/api/*| API
    N -->|/callbacks/*| CB
    EXT -->|webhook 回调| CB
    API --> SVC; CB --> SVC
    SVC --> DB
    OUT -->|重试回传| P --> EXT
    SVC --> P
```

要点：
- **顾客 H5 与员工工作台同一 Nginx 入口**，按路由区分（`/m/*` 顾客端，`/*` 员工端），接口层用不同鉴权方式（员工 JWT vs 扫码会话 token）。
- **外部回调独立路径 `/callbacks/*`**：不走员工鉴权，走验签 + 幂等（NFR-10），与业务 API 隔离便于安全审计。

## 3. 后端模块划分

```
backend/app/
├── main.py                 # 应用入口、中间件、路由注册、startup 后台任务
├── core/
│   ├── config.py           # pydantic-settings：DB URL、JWT 密钥、Mock 开关
│   ├── security.py         # bcrypt 哈希、JWT 签发/校验
│   ├── deps.py             # 鉴权依赖、门店上下文注入（RBAC + store_id 强制过滤的唯一入口）
│   ├── errors.py           # 统一错误码与 HTTP 异常映射（400/401/403/404/409/422）
│   └── audit.py            # 审计装饰器/依赖（FR-7-4 敏感操作统一入口）
├── db/
│   ├── base.py             # DeclarativeBase + 公共 Mixin（id/created_at/store_id/软删除）
│   └── session.py
├── models/                 # SQLAlchemy 模型，按域分文件
│   ├── store.py  user.py  table.py  queue.py  menu.py  order.py
│   ├── payment.py  shift.py  inventory.py  purchase.py
│   ├── delivery.py  finance.py  audit.py  setup.py
├── schemas/                # pydantic 请求/响应模型（与 api-spec.yaml 对应）
├── services/               # 业务逻辑（路由层只做参数校验与调用，禁止直接写库）
│   ├── order_service.py    # 点餐/加菜/退菜/状态机/幂等/超时取消（FR-3-*）
│   ├── payment_service.py  # 结账/组合支付/掉单补偿/退款（FR-4-1/3/6）
│   ├── table_service.py    # 桌台状态机/并台转台（FR-1-*）
│   ├── menu_service.py     # 菜品/规格/套餐/BOM（FR-2-*）
│   ├── stock_service.py    # BOM 扣减/盘点流水（FR-5-2/3，NFR-13 并发扣减在此实现）
│   ├── shift_service.py    # 交接班/日结/锁账（FR-4-4）
│   ├── report_service.py   # 日报/排行/周转率（FR-6-*）
│   ├── delivery_service.py # 外卖建单/映射/回传/退款（FR-8-*）
│   └── finance_service.py  # 对账单/导出/发票登记（FR-10-*）
├── routers/                # /api/v1 路由，按资源分文件
├── providers/              # 外部依赖适配器（接口 + Mock 实现）
│   ├── payment_base.py     # PaymentProvider 接口：prepay/query/refund/close
│   ├── payment_mock.py     # Mock 实现（沙箱行为：可注入成功/超时/重复回调）
│   ├── delivery_base.py    # DeliveryPlatform 接口：ack_order/confirm_ready/cancel
│   └── delivery_mock.py    # Mock 外卖平台（含模拟回调发射器）
└── tasks/
    └── retry_worker.py     # asyncio 后台任务：扫 delivery_outbox 重试回传（3 次退避）
```

前端模块划分：

```
frontend/src/
├── api/            # 按域的 API client + 类型（从 api-spec.yaml 对齐手写）
├── pages/
│   ├── staff/      # 员工端：Login / Tables(桌台图) / Order(点餐) / Cashier(收银) 
│   │               #        / Kds / MenuAdmin / Inventory / Reports / Settings / Delivery
│   └── mobile/     # 顾客 H5：ScanMenu(扫码点餐) / OrderStatus / PayResult
├── components/     # 通用组件（金额展示、状态标签、打.badge）
└── hooks/          # useAuth、useKdsPolling(3s)、useIdempotencyKey
```

## 4. 关键设计决策（供评审挑战）

| # | 决策 | 对应需求 | 说明 |
|---|---|---|---|
| D-1 | **金额全程用整数"分"**，pydantic 层 `conint(ge=0)`，DB 层 BIGINT，禁止 float | §6 关键约束 | 导出时唯一一次除以 100 转"元"（FR-10-3） |
| D-2 | **所有业务表建表即带 `store_id` + 复合索引**，门店上下文由 `deps.py` 统一注入 WHERE | FR-9-2 | 越权防护是框架级（漏写 WHERE 不可能：service 层查询必须经过 context 对象），另有跨店访问测试用例兜底 |
| D-3 | **订单状态机用 DB CHECK + service 白名单转移表**双重约束 | FR-3-4 | 非法转移 409；每次转移写 `order_status_log`（操作人/时间/前后值） |
| D-4 | **幂等**：POST 下单/支付/回调均要求 `Idempotency-Key`，落 `idempotency_keys` 表唯一约束，重复请求返回首次结果 | FR-3-8, NFR-10 | 回调幂等额外用平台单号唯一索引兜底 |
| D-5 | **并发裁决用 PG 行锁**：结账 `SELECT FOR UPDATE` 订单行；库存扣减用条件 UPDATE（`stock = stock - n WHERE stock >= n`），0 行受影响即超卖失败 | FR-3-8, NFR-13 | 不用应用层计数器 |
| D-6 | **掉单补偿**：支付回调先落 `payments`（含渠道流水号唯一索引）再推进订单，两步事务；启动时 + 定时任务比对"有支付无订单终态"自动补齐 | FR-4-6, NFR-12 | 补齐动作写审计日志 |
| D-7 | **超时取消**：DB 定时任务（asyncio 每 60s）扫 `orders WHERE status='待支付' AND created_at < now()-15min` | FR-3-7 | 取消原因落日志；已支付单被唯一约束+状态机保护 |
| D-8 | **外卖对接走 Provider 适配器接口**，业务代码只见接口；Mock 与真实平台同接口 | FR-8, C-1 | 真实平台实现只改 provider 文件，不碰 service |
| D-9 | **日结锁账**：`shift_reports.locked_at` 非空后，该门店该日所有敏感写接口（补录/冲正）拒绝并要求走"反日结" | FR-4-4 | 反日结生成反向单不留痕删除 |
| D-10 | **双业态共用核心**：`dine_type` 只影响"桌台/取餐号"两个适配点（service 层分支 + 前端路由守卫），订单/支付/KDS 完全复用 | §3 业务流程 | 快餐模式开台接口由 deps 层直接 409，不进 service |
| D-11 | **顾客端匿名会话**：扫码生成一次性 `table_session_token`（绑定桌台，结账即失效），不接微信授权 | §7 待确认 | 若后续要 unionid，只需在 token 签发处加授权步骤 |

## 5. 数据模型（核心表）

> 完整字段在 Alembic 迁移中定义；此处列**有架构含义**的字段。

| 表 | 关键字段 | 约束/索引 |
|---|---|---|
| `stores` | `dine_type`(dining|fastfood)、`fee_config`(JSONB) | — |
| `users` | `store_id`、`role`、`password_hash`、`enabled` | (store_id, username) 唯一 |
| `tables` | `store_id`、`name`、`status`(idle|occupied|cleaning) | (store_id, name) 唯一 |
| `menu_items` | `store_id`、`price_cents`、`status`(on|soldout|off) | (store_id, category_id, name) 唯一 |
| `menu_variants` | `price_delta_cents`、`is_required` | — |
| `combos` / `combo_items` | 套餐主子；子行 `is_main_choice` | FR-2-5 |
| `orders` | `store_id`、`source`(dine|scan|fastfood|delivery)、`status`、`idempotency_key`、`table_id`、`pickup_no`、`total_cents` | `idempotency_key` 唯一；(store_id, pickup_no) 唯一 |
| `order_items` | `name_snapshot`、`price_cents_snapshot`、`parent_item_id`（套餐子行） | — |
| `order_status_log` | `from_status`/`to_status`/`operator_id` | 只追加不更新 |
| `payments` | `channel`、`channel_txn_no`、`amount_cents` | `channel_txn_no` 唯一（掉单补偿锚点） |
| `refunds` | `order_id`、`reason`、`approver_id` | — |
| `shift_reports` | `shift_date`、`totals`(JSONB)、`locked_at` | (store_id, shift_date, shift_no) 唯一 |
| `materials` / `stock_movements` | 流水含 `reason`(sale|purchase|stocktake|adjust|refund) | 只追加 |
| `recipe_lines` | `material_id`、`qty_per_serving`（单位整数化，如克） | — |
| `delivery_orders` | `platform`、`platform_order_no`、`status`、`raw_payload`(JSONB) | (platform, platform_order_no) 唯一 |
| `delivery_outbox` | `event_type`、`retry_count`、`next_retry_at` | 重试任务扫描 |
| `idempotency_keys` | `key`、`response_snapshot`(JSONB) | `key` 唯一 |
| `audit_logs` | `action`、`actor_id`、`before/after`(JSONB) | 只追加 |
| `credit_accounts` / `promotion_rules` / `reservations` | P2 预留模型 | 只建表不接路由（X-3/4/5） |

**不建的表**：会员/储值（X-1）、排班考勤（X-2）——见需求 §4.12。

## 6. 接口契约总览

完整契约见 [api-spec.yaml](./api-spec.yaml)。分组：

| Tag | 前缀 | 覆盖需求 |
|---|---|---|
| auth | `/api/v1/auth` | FR-7-1/3 |
| stores | `/api/v1/stores` | FR-1-4, FR-9-1 |
| tables | `/api/v1/tables` | FR-1-1/2/5 |
| queue | `/api/v1/queue` | FR-1-3 |
| menu | `/api/v1/menu` | FR-2-1~5 |
| orders | `/api/v1/orders` | FR-3-1~4/7/8 |
| pickup | `/api/v1/pickup` | FR-3-6 |
| kds | `/api/v1/kds` | FR-3-5 |
| payments | `/api/v1/payments` | FR-4-1/2/3/6 |
| shifts | `/api/v1/shifts` | FR-4-4 |
| inventory | `/api/v1/inventory` | FR-5-1~3 |
| suppliers | `/api/v1/suppliers` + `/purchase` | FR-5-4 |
| reports | `/api/v1/reports` | FR-6-* |
| delivery | `/api/v1/delivery` | FR-8-* |
| finance | `/api/v1/finance` | FR-10-* |
| callbacks | `/callbacks/*` | NFR-10（公开路径，验签+幂等） |
| system | `/health`、`/api/v1/audit`、`/api/v1/setup` | FR-7-4/5/8 |

**统一约定**：
- 鉴权：`Authorization: Bearer <jwt>`；顾客端用 `X-Session-Token`。
- 门店上下文：员工 token 内含 `store_id`；总部角色可传 `X-Store-Id` 覆盖；缺失即 403。
- 错误体：`{"code": "TABLE_NOT_IDLE", "message": "...", "detail": {...}}`，HTTP 状态码按 REST 语义（409=状态冲突，422=参数校验失败）。
- 分页：`?page=&page_size=`，响应含 `total`。
- 写操作幂等：POST 下单/支付/回调要求 `Idempotency-Key` 头。

## 7. 安全设计

| 威胁 | 措施 | 验证 |
|---|---|---|
| 密码泄露 | bcrypt(cost=12)；登录失败不区分"用户不存在/密码错误" | FR-7-1 用例 |
| 水平/垂直越权 | `deps.py` 统一 RBAC 检查 + store_id 强制过滤；权限矩阵集中定义为 `ROLE_PERMISSIONS` 常量 | FR-7-2, FR-9-2, NFR-4 用例 |
| 回调伪造 | 验签（Mock 平台用 HMAC-SHA256）+ 时间戳窗口 5min | NFR-10 用例 |
| 回调重放 | 幂等表 + 平台单号唯一索引 | NFR-10 用例 |
| SQL 注入 | SQLAlchemy 参数绑定全量，无字符串拼接 SQL | lint + 代码评审 |
| 敏感信息 | 手机号脱敏展示（NFR-14）；JWT 不放敏感字段；审计日志不含密码 | 用例 |
| 测试凭证 | 沙箱只用 `test_only_password` 类凭证（隔离红线 §6） | deploy 配置评审 |

## 8. 部署拓扑（deploy/ 变更预告）

`deploy/docker-compose.yml` 在现有基础上（backend/frontend/gates/test-runner 不动）新增：

```yaml
postgres:
  image: postgres:16-alpine
  environment: [POSTGRES_USER=restaurant, POSTGRES_PASSWORD=test_only_password, POSTGRES_DB=restaurant_ms]
  # internal 网络、healthcheck pg_isready、数据落命名卷
```

- backend 增加 `DATABASE_URL` 环境变量，依赖 `postgres: service_healthy`。
- 迁移策略：backend 启动前执行 `alembic upgrade head`（entrypoint 内），保证"任何人只读仓库就能从零重建环境"（DoD）。
- 端口红线不变：全绑定 127.0.0.1 / internal 网络；`scripts/health.sh` 增加 PG 检查项。
- Mock Provider 开关：`MOCK_EXTERNALS=1`（默认开）时所有外部依赖走 `providers/*_mock.py`，沙箱内不出网。

## 9. 对既有代码的改造影响

| 现有 | 处置 |
|---|---|
| `backend/app/routers/greeting.py` | 保留为连通性自检（P0 之外），不新增依赖 |
| `backend` 无 DB | 新增 SQLAlchemy/Alembic/psycopg/bcrypt/pyjwt 依赖（requirements.txt 区间写法沿用） |
| `frontend` 单页 | 新增路由与角色工作台，`App.tsx` 改为 Router 入口 |
| `deploy/docker-compose.yml` | 新增 postgres 服务（上述） |
| `scripts/*` 五入口 | **契约不变**；`test.sh` 阈值内测覆盖新模块 |

## 10. 对外依赖策略：Provider 接口先行，全部 Mock 验收（已确认）

| # | 策略 | 说明 |
|---|---|---|
| P-1 | **接口先行**：`providers/payment_base.py` / `delivery_base.py` 定义抽象接口（prepay/query/refund/close、ack_order/confirm_ready/cancel），业务层只依赖接口 | FR-8 / FR-4 |
| P-2 | **Mock 验收**：`payment_mock.py` / `delivery_mock.py` 可注入四类场景——正常回调、重复回调、验签失败、回传超时（需求 §8） | 全部 P0/P1 外部依赖用例以 Mock 通过即为门禁绿灯 |
| P-3 | **真实平台延后**：美团/饿了么/微信支付真实实现放 `providers/real/` 独立 optional 依赖组（requirements-real.txt），隔离环境与 CI **不安装**，不做验收承诺 | C-1 / R-4；接入顺序待需求 §7「外卖先接哪家」确认后排期 |
| P-4 | **切换零改动**：真实平台实现必须满足接口契约 + 同一套回调测试用例，切换时只改 `config.py` 的 provider 选择，service 层不动 | D-8 |

## 11. 风险与开放问题（进入拆解前需拍板）

| # | 风险/问题 | 建议 |
|---|---|---|
| R-1 | P0 闭包含掉单补偿/幂等/并发控制，M1 工作量比"纯 CRUD"大 20~25% | 拆解时把 D-4/5/6 作为 M1 独立任务先行落地，勿混入业务任务 |
| R-2 | KDS 轮询 3s 对 PG 的开销（每店每厨 1~2 客户端，可接受） | 若压测超 NFR-1，再升级 SSE，接口形态已兼容 |
| R-3 | 外卖先接哪家平台未定（需求 §7 待确认） | 已定策略（§10）：Provider 接口先行，Mock 验收；真实平台实现放 M3 后半 |
| R-4 | 美团/饿了么真实 SDK 依赖可能在隔离环境难安装 | provider 真实实现放独立 optional 依赖组，Mock 验收不依赖它 |
| R-5 | 双业态 409 语义（桌台接口在快餐模式）需测试断言一致 | e2e 用例集中放 `tests/e2e/mode_switch.spec.ts` |
