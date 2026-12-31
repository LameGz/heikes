# 赴面 · FuMian（`heikes` MVP v5）

> 面向异地面试、考试、参赛、参会青年的 **「经验 / 政策 — 社交 — 攻略」精准路由与可信到访决策助手**。
>
> 从 2026 首届南京人才周黑客松 Demo 演进而来，现已升级为**零幻觉确定性核验 + 隐私隔离现场求证 + 可插拔嵌入式 Mem0 记忆**的稳定 MVP。

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![Vue 3](https://img.shields.io/badge/Vue-3%20%2B%20TypeScript-4FC08D?logo=vuedotjs&logoColor=white)
![Memory](https://img.shields.io/badge/Memory-SQLite%20%7C%20Embedded%20Mem0-7C3AED)
![Tests](https://img.shields.io/badge/Tests-504%20Backend%20%2B%204%20E2E-16A34A)

---

## 为什么做「赴面」？

异地赶赴陌生园区面试或考试时，信息往往分散在真假混杂的网帖、过期的政策截图和实时变化的现场门禁里。普通对话式 AI 容易把网帖夸大当成个人行程、给错误政策亮绿灯，或把敏感个人信息悄悄写进长期记忆。

| 真实痛点 | 赴面 MVP v5 的工程解法 |
| --- | --- |
| 问「小红书说宁青驿站可以随便连住 60 天，是真的吗？」结果被当成自己要住 60 天、算出一万多预算 | **Stage 0 话语归属切分**：在任何槽位抽取与记忆学习前物理隔离 `第三方引文 / 本人事实 / 本人诉求 / 假设代查 / 控制指令` |
| 模型凭语感判政策真假，对「最多 3 天」「周末不停运」「8:03 发车」「外地驿站」误亮绿灯 | **确定性白名单核验引擎**：LLM 无权输出灯色或官方 URL；上限冲突、双重否定、非官方时刻、外地政策全部由纯函数确定性裁定 |
| 园区东门临时封门、早高峰接驳变动，静态攻略滞后，且冷启动缺活跃社区 | **双轨轻社交闭环**：站内 1 秒枚举打卡（Venue Pulse 6 态实况机）+ **隐私隔离群聊求证卡**（`/?share=<id>` 免登录 1 秒点答回流） |
| 换个城市或改到南京其他片区，系统仍硬套云密城路线和南京预算 | **5 维能力覆盖矩阵**：按 `policy / transit / venue_ops / social_pulse / public_experience` 独立声明覆盖边界，超出即诚实降级 |
| 说了「别保存 / 别记录」仍落库，或外部记忆组件故障导致偏好丢数据/复活 | **可插拔 `MemoryPort` + 嵌入式 Mem0**：SQLite 单一事实源 + 本地 Qdrant（`on_disk=True`）语义索引 + Outbox 可靠清理 + 全链路出站隐私闸门 |

---

## 四类一级路由与典型场景

系统不再把所有输入强行塞进同一套攻略编排，而是按真实意图进入 **4 类一级任务路由** 与 **3 类控制动作**：

| 路由 / 动作 | 典型用户输入 | 执行行为 |
| --- | --- | --- |
| **`POLICY`（政策速查）** | 「南京面试补贴 1000 元现在还能领吗？」 | Fast Path 直出官方政策与停发/整合时效，不误建行程草稿 |
| **`EXPERIENCE`（经验核验）** | 「小红书说宁青驿站一类单次最多 3 天，是真的吗？」 | 仅核验第三方断言，返回 L1 红/黄/绿灯、冲突依据与站外引流风险预警 |
| **`SOCIAL`（现场实况 / 群聊求证）** | 「云密城东门现在能直接进吗？」 | 查询 L2 场点 6 态实况脉搏；缺实况时一键生成脱敏群聊求证卡回流结果 |
| **`GUIDE`（到访攻略）** | 「下周三从南京南站去云密城算法面试，住一晚」 | 汇总行动卡、地铁/接驳骨架、天气穿搭与赴面预算，并支持导出赴面卡与 `.ics` 日历 |
| **`UPDATE`（零 LLM 重算）** | 「改成周五，不住酒店当天往返」 | 继承持久化的原决策槽位并在本地确定性重算，清除失效住宿/片区残留 |
| **`CLARIFY` / `UNSUPPORTED`** | 「你好」 / 「去赣州面试帮我规划路线」 | 信息不足单步澄清；未覆盖城市诚实声明边界，绝不套用南京规则或云密城路线 |

---

## 系统架构

```mermaid
flowchart TD
    IN["用户输入（对话主框 / 独立原帖粘贴 / 模式胶囊）"] --> S0["Stage 0 话语归属切分\n引文锁定 · 禁存优先扫描 · 假设/代查/第三方主语隔离"]
    S0 --> S1["Stage 1 四类任务路由 + 5 维能力覆盖矩阵"]
    S1 -->|"信息不足 / 超出边界"| CTRL["CLARIFY 单步澄清 / UNSUPPORTED 诚实边界"]
    S1 --> R1["POLICY\n官方规则与停发时效"]
    S1 --> R2["EXPERIENCE\nL1 确定性核验 + L3 公开经验"]
    S1 --> R3["SOCIAL\nL2 场点实况脉搏 + 群聊求证卡"]
    S1 --> R4["GUIDE\n行动卡 / 预算 / 零 LLM 局部重算"]
    R1 & R2 & R3 & R4 --> S3["统一三层证据裁定 + 决策权威权限矩阵"]
    S3 -->|"MemoryPort 窄接口"| MEM["可插拔记忆层\nSqliteMemoryAdapter（默认）\nMem0MemoryAdapter（嵌入式本地 Qdrant）\nNullMemoryAdapter（无状态）"]
```

### 证据层级与决策权威矩阵

| 证据层 | 数据来源 | 权限边界 |
| --- | --- | --- |
| **L1 官方硬规则** | 南京官方政策与园区接驳日历快照 | 唯一有权决定政策事实、个人适用性与基准计费规则 |
| **L2 场点实况（Venue Pulse）** | 访客 1 秒结构化枚举打卡 + 群聊求证卡回流 | 6 态生命周期（`reported → corroborated → disputed → confirmed → stale → revoked`），分类型 TTL（排队 60m / 接驳 90m / 临时封门 4h / 门禁 48h / 食堂 7d）；管理员确认带独立 `confirmed_at`，不可被普通反馈翻转 |
| **L3 公开经验** | 脱敏检索的公开面经与园区攻略摘要 | 明确标注非官方来源，仅补充准备要点，不参与官方裁定 |
| **L4 个人记忆（`MemoryPort`）** | 会话偏好与过往到访复盘 | 仅允许调整推荐排序与展示 `DecisionDiff`，**严禁改写政策资格与基准预算** |

### 嵌入式自托管 Mem0 设计（无需独立 Docker）

通过 [port.py](backend/app/memory/port.py) 与 [mem0_adapter.py](backend/app/memory/mem0_adapter.py) 内置自托管 Mem0 适配器，并针对生产稳定性做了四层加固：

1. **单一事实源 + 可重建语义索引**：SQLite 始终持有偏好与行程真相，Mem0 本地持久化 Qdrant（强制 `on_disk=True`，依赖锁定 `mem0ai>=1.0.10,<2`）仅承担语义重排；通过 `mem0_sync_map` 的 `pending_delete` Outbox 队列保证删除失败后自动重试，彻底避免故障恢复后的状态分裂、偏好复活与 SDK `get_all(limit=100)` 截断。
2. **全链路出站隐私闸门**：所有写入 Mem0 或发起 `search` 的文本均经过本地 PII / 第三方实名 / 掩码残留 / 引流广告 / 禁存指令 / 引文与疑问句拦截；语义查询仅通过受控领域白名单词表构造，绝不外发任意自由文本。
3. **应用层时效与衰减过滤**：严格校验 `kind` 与 ISO `expires_at`，结合日衰减因子 `0.97^d`（阈值 `2.0`）过滤过期与低权偏好，且 GET 读路径保持零写锁。
4. **透明降级与锁释放**：未安装 `mem0ai`、缺少 Key 或处于 `FUMIAN_OFFLINE=1` 时自动回退为 `sqlite_fallback`；应用退出时自动调用 `close()` 释放本地 Qdrant 文件锁。

---

## 快速开始

### 1. 后端启动（Python 3.11+ / FastAPI / SQLite WAL）

默认使用零额外依赖的本地 SQLite 记忆模式，开箱即用：

```bash
cd backend
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
python -m pip install -e ".[test]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

启动后可访问 `http://127.0.0.1:8000/docs` 查看完整 OpenAPI 文档，或访问 `http://127.0.0.1:8000/api/v1/health` 检查服务与当前生效的 `memory_backend`。

### 2. 可选：3 步启用嵌入式 Mem0 记忆引擎

```bash
cd backend
python -m pip install -e ".[mem0]"
```

在 `backend/.env` 中追加配置（默认复用 `LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL`，也支持单独指定 `MEM0_*` 与 Embedder）：

```env
FUMIAN_MEMORY_BACKEND=mem0
MEM0_EMBEDDING_MODEL=text-embedding-3-small
MEM0_EMBEDDING_DIMS=1536
MEM0_TTL_DAYS=90
MEM0_ENABLE_INFER=0
```

重启后端后确认 `GET /api/v1/health` 返回 `"memory_backend": "mem0"` 即可。

### 3. 前端启动（Vue 3 + TypeScript + Vite + Tailwind CSS v4）

```bash
cd frontend
npm install
npm run dev                     # 默认访问 http://127.0.0.1:5173
```

> 公开群聊求证卡页面路径为 `http://127.0.0.1:5173/?share=<share_id>`，支持免登录 1 秒点答并实时回流。

---

## 环境变量说明

完整模板见 [backend/.env.example](backend/.env.example)。**切勿提交真实 `.env` 文件。**

| 类别 | 变量名 | 说明 |
| --- | --- | --- |
| **模型与检索（`.env`）** | `LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL` | OpenAI 兼容对话模型配置（如 ModelVerse `qwen3.8-flash`）；未配置时自动走本地确定性模式 |
| **地图与外部源（`.env`）** | `AMAP_API_KEY`、`FUMIAN_OPEN_METEO`、`TINYFISH_API_*`、`*_MCP_URL` | 高德路线、Open-Meteo 天气（默认 `1`）、TinyFish 搜索、小红书/牛客/企业 MCP 端点 |
| **记忆后端（`.env`）** | `FUMIAN_MEMORY_BACKEND`、`MEM0_*` | 可选 `sqlite`（默认）/ `mem0` / `null`；`MEM0_ENABLE_INFER=0` 时仅用本地脱敏规则 + 向量召回 |
| **仅进程环境读取** | `FUMIAN_DB`、`FUMIAN_RATE_LIMIT`、`FUMIAN_OFFLINE`、`FUMIAN_ADMIN_TOKEN` | 仅从系统环境读取，在 `.env` 填写不生效；未设置 `FUMIAN_ADMIN_TOKEN` 时实况确认接口默认返回 `403 ADMIN_DISABLED` |

---

## 核心 API 速览（前缀 `/api/v1`）

| 能力域 | 接口 | 用途 |
| --- | --- | --- |
| **v5 路由与恢复** | `POST /router/dispatch` · `GET /router/decisions/{decision_id}` | Stage 0 切分 + 4 路由调度 + 三层证据返回 / 重启后恢复决策快照 |
| **场点实况脉搏** | `GET /social/pulse` · `POST /social/observations` | 查询 6 态实时聚合 / 提交 1 秒结构化现场实测 |
| **群聊求证卡** | `POST /social/share-cards` · `GET /social/share-cards/{id}` · `POST /social/share-cards/{id}/respond` | 生成隐私隔离求证卡 / 群友查看 / 免登录 1 秒点答回流 |
| **实况治理** | `POST /social/observations/{id}/revoke` · `POST /social/observations/{id}/confirm` | 本人撤回或管理员撤销 / 管理员正式确认（需 `X-Admin-Token`） |
| **核验与攻略（兼容）** | `POST /plan/verify-and-build` · `POST /plan/recalculate` · `POST /plan/enrich` · `POST /route/plan` · `POST /plan/push` | 码点高亮核验、`<200ms` 零 LLM 重算、异步增强、地铁骨架与赴面卡导出 |
| **记忆、预算与运维** | `GET/POST/DELETE /memory/preferences` · `POST /memory/episodes` · `GET /memory/timeline-summary` · `POST /budget/estimate` · `GET /health` | 偏好 CRUD、行程记录、跨月复盘、预算单估算与健康状态（含 `memory_backend`） |

更多接口字段与契约细节见 [backend/README.md](backend/README.md)。

---

## 项目结构

```text
heikes/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI 路由（router_v5 / companion / plan / route / experiences / public）
│   │   ├── engine/         # 确定性核验器、行动卡、预算、路线图谱、综合编排图
│   │   ├── memory/         # MemoryPort 端口、Sqlite / Mem0 / Null 适配器、脱敏偏好与行程记忆
│   │   ├── router/         # Stage 0 话语归属切分、Stage 1 四路由分类与能力矩阵、统一调度器
│   │   ├── repositories/   # SQLite WAL 持久化仓储（决策 / 6 态实况 / 求证卡 / 审核日志）
│   │   ├── privacy/        # 等长码点 PII 掩码与脱敏校验
│   │   ├── providers/      # LLM / 高德 / 天气 / 社区 / TinyFish 适配与离线隔离
│   │   └── mcp/            # 企业情报与只读 MCP 支持
│   ├── migrations/         # SQLite 增量迁移脚本
│   └── tests/              # 504 条后端测试（Golden Eval / MVP v5 回归 / Mem0 对抗回归）
├── frontend/
│   └── src/
│       ├── views/          # Intake / Overview / Verifier / VenueExperience 视图
│       ├── components/     # 群聊求证卡答复页、浮窗助手、路线/行动卡组件
│       └── stores/         # Pinia 状态管理与防竞态请求控制
├── mcp/                    # 本地只读 stdio MCP Server 与 OpenClaw SKILL
└── docs/
    └── MVP-V5-ARCHITECTURE.md
```

---

## 测试与质量验证

```bash
# 后端全量测试（504 条：含 13 条 Mem0 安全/Outbox 回归、41 条 MVP v5 回归与 40 条严格路由 Golden Eval）
cd backend
python -m pytest -q

# 前端类型检查、生产构建与离线 E2E（4 条 Playwright E2E，Windows 自动回退系统 Edge）
cd frontend
npm run build
npm run test:e2e
```

---

## 演进路线图

- **Phase 0（已完成）**：Stage 0 话语归属切分、4 路由与 5 维能力覆盖矩阵、确定性白名单核验加固、Venue Pulse 6 态实况机 + 隐私隔离群聊求证卡、SQLite WAL 持久化与 `MemoryPort` 端口解耦。
- **Phase 1（进行中）**：
  - [x] 自托管嵌入式 **Mem0** 接入 `MemoryPort`（SQLite 事实源 + 本地 Qdrant `on_disk=True` + Outbox 清理 + 全链路隐私闸门）
  - [ ] 南京 4 类声明式规则模板（进一步解耦硬编码政策条件）
  - [ ] 按需邮箱 Magic Link 账号认领、Provider 统一熔断观测与最小审核后台
- **Phase 2（规划）**：通过第二城市单项政策验证模板可移植性 → 3–5 城政策轻扩张、第二高密度园区/活动试点、按数据密度自动涌现同日同行微看板。

更多架构决策与工程边界见 [docs/MVP-V5-ARCHITECTURE.md](docs/MVP-V5-ARCHITECTURE.md)。
