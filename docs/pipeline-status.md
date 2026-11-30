# 流水线状态

> 由编排器在每个阶段结束后更新。**这是唯一的状态事实源**，不依赖任何智能体的记忆。

## 当前状态

| 项 | 值 |
|---|---|
| 当前阶段 | 2 任务拆解 |
| 更新时间 | 2026-11-30 23:10 (+08:00) |
| 负责角色 | 编排器 |

## 阶段进度

| 阶段 | 负责 | 状态 | 门禁 | 备注 |
|---|---|---|---|---|
| 0 需求澄清 | PM | 通过 | — | requirements.md v0.4（双业态/外卖/多门店/财务纳入，会员储值与 HR 移出） |
| 1 架构设计 | 架构师 | 通过 | — | architecture.md v0.2 + api-spec.yaml v0.2（51 路径）；Provider 接口先行/Mock 验收已确认 |
| 2 任务拆解 | 编排器 | 通过 | — | task-breakdown-m1.md v0.1（M1 堂食闭环，11 任务） |
| 3 并行编码 | 前后端 | 进行中 | lint/build/test | 环境就绪检查通过（见下），基线全绿，可从 T-1.0 开工 |
| 4 代码评审 | 评审 | 待办 | 0 Critical/High | |
| 5 集成测试 | 测试 QA | 待办 | 用例 100% | |
| 6 安全测试 | 安全红队 | 待办 | 0 Critical/High | |
| 7 性能测试 | 测试 QA | 待办 | 指标达标 | M1 范围：NFR-1/2 |
| 8 部署 staging | 运维 | 待办 | health 通过 | |
| 9 验收 | 编排器+人类 | 待办 | 人类审批 | |
| 10 交付 | 编排器 | 待办 | 交付物齐全 | |

> 状态取值：待办 / 进行中 / 通过 / 驳回

## 门禁结果明细

> 基线验证时间：2026-11-30 23:25，在 gates / test-runner 容器内执行（与 CI 同口径）。

| 门禁 | 命令 | 退出码 | 结论 |
|---|---|---|---|
| 编码-静态检查 | `scripts/lint.sh`（gates 容器内） | 0 | 通过（前端 ESLint + 后端 ruff） |
| 编码-构建 | `scripts/build.sh`（gates 容器内） | 0 | 通过（前端 tsc+vite + 后端 compileall） |
| 编码-单元测试 | `scripts/test.sh`（gates 容器内） | 0 | 通过（前端 Vitest 80% + 后端 pytest 3 passed） |
| 验收-e2e | Playwright（test-runner 容器内，目标 http://frontend） | 0 | 通过（4 passed：greeting×2 + health×2） |
| 部署-健康检查 | `scripts/health.sh`（HEALTH_HOST=backend） | 0 | 通过（backend healthy） |

## 环境记录

- 沙箱：`react-python-sandbox`（backend / frontend / gates / test-runner 全部 healthy）
- 网络子网由 172.32.0.0/24 改为 **172.33.0.0/24**：与本机另一项目 ticket-system-sandbox 冲突（invalid pool request）
- e2e 运行方式：`test-runner` 容器内 `npx playwright test`（gates 容器无 Playwright，属预期分工）
- health 在容器网络内需 `HEALTH_HOST=backend`（gates 容器内 localhost 不是后端）

## 失败与退回记录

| 时间 | 阶段 | 原因 | 重试次数 | 处置 |
|---|---|---|---|---|
| — | — | — | — | — |

## 分支策略记录

- 文档提交位于 `develop`（1264730 / f8927fa）；`main` 停在初始化提交 8eabb0f，发版时合入。

## 下一步动作

- [x] 环境就绪检查（2026-11-30 23:25 通过）
- [ ] T-1.0 部署底座：compose 增 postgres 16 服务 + alembic 迁移入口 + health.sh 增加 PG 检查
