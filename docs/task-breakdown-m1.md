# 任务拆解 — M1（P0 堂食开业闭环）

> 版本：v0.1　日期：2026-11-30　状态：待评审
> 上游：[requirements.md](./requirements.md) v0.4 · [architecture.md](./architecture.md) v0.2
> 拆解原则：架构决策 D-4（幂等）/D-5（行锁）/D-6（掉单补偿）作为**基础设施任务先行**，不混入业务任务（R-1）。

## T-0 里程碑验收口径

M1 完成标志（全部可自动化验证）：

1. `scripts/lint.sh` / `build.sh` / `test.sh` 在 develop 上全绿。
2. e2e 主链路通过：登录 → 开台 → 点餐 → KDS 出品 → 结账 → 桌台待清理（`tests/e2e/m1_main_flow.spec.ts`）。
3. 反向用例通过：越权 403（FR-7-2）、非法状态流转 409（FR-3-4）、幂等重放只建一单（FR-3-8）、kill 进程后补单（FR-4-6/NFR-12）。
4. 隔离环境 `docker compose up` 含 postgres 服务且 `health.sh` exit 0。

## T-1 任务列表

依赖关系：`T-1.0 → T-1.1 → T-1.2 →（T-1.3 ~ T-1.6 可并行）→ T-1.7 → T-1.8`

### 基础设施（串行，先行）

| ID | 任务 | 产出 | 覆盖需求 | 依赖 | 预估 |
|---|---|---|---|---|---|
| T-1.0 | 部署底座：compose 增 postgres 16 服务（internal 网络、healthcheck、命名卷、`test_only_password` 凭证）；backend entrypoint 前置 `alembic upgrade head`；`health.sh` 增加 PG 检查 | deploy/ 三文件改动 | NFR-8, C-3 | — | 0.5d |
| T-1.1 | 后端骨架：SQLAlchemy 2.0 + Alembic 初始化；`core/`（config/security/deps/errors/audit）；公共 Mixin（id/created_at/store_id）；金额整数分约束 | backend 依赖与目录骨架 | D-1/D-2, FR-7-5 | T-1.0 | 1d |
| T-1.2 | 认证与 RBAC：users/stores 表迁移；JWT 签发校验；`ROLE_PERMISSIONS` 集中矩阵；登录/登出/员工 CRUD 接口 | auth 域完成 | FR-7-1/2/3, FR-9-2(模型), NFR-3 | T-1.1 | 1d |

### 并行编码（T-1.2 后，前后端各自流水线）

| ID | 任务 | 产出 | 覆盖需求 | 依赖 | 预估 |
|---|---|---|---|---|---|
| T-1.3a | 桌台域（后端）：tables 表 + 状态机转移表（D-3）；开台/清理/列表接口；快餐模式 409 分支（D-10） | tables 域完成 | FR-1-1/2/4 | T-1.2 | 1d |
| T-1.3b | 桌台图（前端）：桌台网格页、状态色、开台/清理操作、登录页 | staff 端可登录看桌台 | FR-1-1/2 | T-1.2, T-1.3a | 1.5d |
| T-1.4a | 菜单域（后端）：categories/menu_items/variants 迁移 + CRUD + 售罄状态接口 | menu 域完成 | FR-2-1/2 | T-1.2 | 1d |
| T-1.4b | 菜品管理页（前端）：菜品列表/新建/售罄切换 | 菜单可维护 | FR-2-1/2 | T-1.4a | 1d |
| T-1.5a | 订单域（后端）：orders/order_items 迁移；点餐/加菜/状态机接口；幂等表 + Idempotency-Key 中间件（D-4）；行锁结账前置（D-5）；超时取消定时任务（D-7） | orders 域完成 | FR-3-1/3-4/3-7/3-8 | T-1.3a, T-1.4a | 2d |
| T-1.5b | 点餐工作台（前端）：选桌点餐、加菜、备注、金额实时刷新；useIdempotencyKey hook | 服务员可完整点餐 | FR-3-1 | T-1.5a, T-1.3b | 2d |
| T-1.6a | KDS（后端）：kds 列表（3s 轮询兼容）+ 菜品状态更新接口 | kds 域完成 | FR-3-5 | T-1.5a | 0.5d |
| T-1.6b | KDS 屏幕（前端）：轮询列表、制作中/已出品操作、提示音（P2 预留接口） | 厨房可用 | FR-3-5 | T-1.6a | 1d |
| T-1.7 | 支付域（后端）：payments/refunds 迁移；结账（组合支付校验、行锁 D-5）；退款（店长权限、24h）；`/callbacks/payment` 验签+幂等；掉单补偿任务（D-6）；payment_mock provider（P-2 四场景） | payments 域完成 | FR-4-1/2/3/6, NFR-10/12 | T-1.5a | 2d |
| T-1.8 | M1 收口：收银页前端（结账/折扣入口）；`tests/` 下 M1 用例集（正向主链路 + 4 组反向用例）；e2e 主链路 spec；pipeline-status 更新 | M1 交付 | T-0 全部 | T-1.5b/1.6b/1.7 | 2d |

### M1 明确不做（防止范围爬升）

- 排队取号、扫码点餐 H5、并台转台、套餐、BOM/库存、日结/交接班、报表、外卖、多门店界面 → 全部 M2/M3。
- 快餐模式只保留"接口 409 分支"（D-10 一致性），取餐号流程在 M2。

## T-2 测试映射（供测试智能体）

| 需求 | 用例位置 | 类型 |
|---|---|---|
| FR-7-1/2 | tests/integration/test_auth.py | 集成 |
| FR-1-1/2/4 | tests/integration/test_tables.py（含快餐 409） | 集成 |
| FR-2-1/2 | tests/integration/test_menu.py | 集成 |
| FR-3-1/4/7/8 | tests/integration/test_orders.py（含幂等重放、超时取消） | 集成 |
| FR-4-1/2/3/6 | tests/integration/test_payments.py（含 kill 补单、重复回调） | 集成 |
| NFR-12 | tests/integration/test_crash_recovery.py | 集成 |
| 主链路 | tests/e2e/m1_main_flow.spec.ts | e2e |

## T-3 风险预案

- R-1 已内化：D-4/5/6 分别落在 T-1.5a/T-1.7 独立可测，不与业务混合提交。
- 若 T-1.5a 幂等中间件超 1d，砍法：先保证订单幂等（唯一索引兜底），支付幂等在 T-1.7 内做（回调幂等本就必须）。
- 行锁并发测试需要真 PG（SQLite 不支持 FOR UPDATE），T-1.0 是硬前置，不可跳过。
