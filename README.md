# heikes — 赴面（FuMian MVP v5）

> 从 2026 首届南京人才周黑客松 Demo（赴面 · 南京）演进而来的 **「经验 / 政策 — 社交 — 攻略」精准路由与可信到访决策 MVP**。

专为异地前往陌生园区/城市参加**面试、考试、参赛、参会**的青年打造：用 **Stage 0 话语归属切分 + 四类一级任务路由 + 三层证据体系**，在零幻觉红线下完成「**网帖真伪核验 → 官方政策边界判定 → 现场实况/群聊 1 秒求证 → 可即时重算的个人行动方案**」闭环。

---

## 核心架构（MVP v5）

```mermaid
flowchart TD
    IN["用户输入（主框 / 独立原帖粘贴 / 模式胶囊）"] --> S0["Stage 0 话语归属切分（引用 / 本人 / 诉求 / 假设 / 控制）"]
    S0 --> S1["Stage 1 四类任务路由 + 5维能力覆盖矩阵"]
    S1 -->|"缺信息 / 超边界"| CTRL["CLARIFY 单步澄清 / UNSUPPORTED 诚实边界"]
    S1 --> R1["POLICY 官方政策与时效（Fast Path）"]
    S1 --> R2["EXPERIENCE L1规则核验 + L3公开经验"]
    S1 --> R3["SOCIAL L2场点实况脉搏 + 隐私隔离群聊求证卡"]
    S1 --> R4["GUIDE 行动攻略 + 零LLM局部重算（UPDATE）"]
    R1 & R2 & R3 & R4 --> S3["统一三层证据裁定 + 决策权威矩阵"]
    S3 -->|"MemoryPort 窄接口"| MEM["可插拔记忆层（默认 SQLite / 内置嵌入式 Mem0 / Null）"]
```

### 五项不可破坏的工程与产品不变量

1. **引用与本人条件物理隔离（Stage 0）**：先切分 `attributed_claim / user_fact / user_goal / hypothetical / control`，中英文单双引号块整体锁定为第三方引用；问「小红书说宁青驿站可以随便连住 60 天，是真的吗？」绝不会把 60 天算成本人住宿或落库草稿；`别保存` / 假设模拟 / 代朋友查询严格零落盘、零记忆学习。
2. **四类一级路由 + 能力覆盖矩阵**：不再把所有提问强行塞进单一南京云密城行程，按 `POLICY / EXPERIENCE / SOCIAL / GUIDE` 按需执行，按 `policy / transit / venue_ops / social_pulse / public_experience` 五项能力独立声明 `available | partial | stale | unsupported`，严格区分南京云密城、南京其他片区（如江宁开发区）、已知外地城市与未收录城市。
3. **确定性白名单核验（零误绿灯底线）**：LLM 无权输出裁定灯色或政策 URL；精确上限冲突（如“单次最多/仅限3天”）、外地政策隔离（如“苏州/赣州青年驿站”）、周末/节假日肯定与双重否定（“周末不停运”）、未公布发车间隔或精确到分时刻（“每隔5分钟”“8:03有一趟”）均由纯函数确定性拦截。
4. **低频冷启动可活的社交闭环（隐私隔离）**：
   - **Venue Pulse（场点实况脉搏）**：纯枚举 1 秒打卡，采用 6 态观察机（`reported → corroborated → disputed → confirmed → stale → revoked`）、分类型时效窗（排队 60min、接驳 90min、临时封门 4h、门禁 48h、食堂 7d）、同桶防重去重；管理员正式确认结论带独立 `confirmed_at`，严禁被普通用户多数票或同值重投翻转。
   - **外部群聊求证卡（`ShareRequest`）**：字段全白名单枚举化，物理不含姓名、公司、岗位或个人行程；生成 `/?share=<id>` 短链丢进面试/考点群，群友免登录 1 秒点答即时回流。
5. **可插拔记忆端口（`MemoryPort`）与嵌入式 Mem0**：业务路由、偏好管理、跨月复盘与对话助手全部通过 `backend/app/memory/port.py` 解耦——默认 `SqliteMemoryAdapter`（零额外依赖、读路径零写锁），内置自托管 **`Mem0MemoryAdapter`**（采用「SQLite 单一事实源 + 本地持久化 Qdrant `on_disk=True` 语义索引」架构，彻底杜绝故障恢复状态分裂与 `get_all` 100 条截断；全链路出站 PII/第三方实名/引流闸门 + 应用层 TTL/衰减过滤 + 自动降级），无状态与测试场景支持 `NullMemoryAdapter`。偏好与历史记忆仅允许调整排序和展示 `DecisionDiff`，严禁改写政策资格与基准预算。

---

## 核心 API 速览（`/api/v1`）

| 能力域 | 接口 | 用途 |
|---|---|---|
| **v5 路由调度** | `POST /router/dispatch` | Stage 0 切分 + 4 路由调度 + 三层证据返回（支持 `UPDATE` 零 LLM 继承） |
| **持久化恢复** | `GET /router/decisions/{decision_id}` | 读取当前会话持久化的决策快照（SQLite WAL 重启可恢复） |
| **场点实况脉搏** | `GET /social/pulse` · `POST /social/observations` | 查询 6 态实时聚合 / 提交 1 秒结构化现场实测 |
| **群聊求证卡** | `POST /social/share-cards` · `GET /social/share-cards/{id}` · `POST /social/share-cards/{id}/respond` | 创建脱敏求证卡 / 群友公开查看 / 免登录 1 秒点答回流 |
| **审核与撤销** | `POST /social/observations/{id}/revoke` · `POST /social/observations/{id}/confirm` | 本人撤回或管理员撤销 / 管理员正式确认（需 `FUMIAN_ADMIN_TOKEN` + `X-Admin-Token`） |
| **核验与重算（兼容）** | `POST /plan/verify-and-build` · `POST /plan/recalculate` · `POST /plan/enrich` · `POST /route/plan` | 原文码点高亮核验、零 LLM `<200ms` 重算、异步天气/路线增强与地铁骨架 |
| **记忆与预算** | `GET/POST/DELETE /memory/preferences` · `GET /memory/timeline-summary` · `POST /budget/estimate` | 偏好管理（读路径零写锁）、跨月复盘与赴面预算单 |

---

## 本地快速运行

### 1. 后端（Python 3.11+ / FastAPI / SQLite WAL）

```bash
cd backend
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env（勿提交 .env）
python -m pip install -e ".[test]"
python -m pytest -q    # 504 条测试（含 13 条嵌入式 Mem0 专项、41 条 MVP v5 回归与 40 条严格路由 Golden Eval）
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

可选进程环境变量（仅从系统环境读取）：`FUMIAN_DB`、`FUMIAN_RATE_LIMIT`、`FUMIAN_OFFLINE`、`FUMIAN_ADMIN_TOKEN`（未配置时 `/social/observations/{id}/confirm` 默认关闭并返回 `403 ADMIN_DISABLED`）。详见 [backend/README.md](backend/README.md)。

#### 可选：一键启用嵌入式自托管 Mem0 记忆引擎

无需启动独立 Docker / 向量数据库服务，Mem0 以嵌入式本地 Qdrant 落盘运行；未安装依赖、处于 `FUMIAN_OFFLINE=1` 或运行时异常时会自动透明回退到 SQLite（可通过 `GET /api/v1/health` 的 `memory_backend` 字段查看当前生效后端）：

```bash
cd backend
python -m pip install -e ".[mem0]"
```

在 `backend/.env` 中配置并重启后端即可生效：

```env
FUMIAN_MEMORY_BACKEND=mem0
# 默认复用 LLM_API_BASE / LLM_API_KEY / LLM_MODEL，也可单独配置 MEM0_* 与 MEM0_EMBEDDING_MODEL
MEM0_EMBEDDING_MODEL=text-embedding-3-small
MEM0_EMBEDDING_DIMS=1536
MEM0_TTL_DAYS=90
MEM0_ENABLE_INFER=0
```

### 2. 前端（Vue 3 + TypeScript + Vite + Tailwind CSS v4）

```bash
cd frontend
npm install
npm run dev            # http://127.0.0.1:5173（公开求证卡访问 /?share=<share_id>）
npm run build          # vue-tsc 类型检查 + Vite 生产构建
npm run test:e2e       # 4 条 Playwright 离线 E2E（含默认入口走 v5 与零行程直达求证卡）
```

E2E 优先使用 Playwright 自带 Chromium（`npx playwright install chromium`）；未安装时在 Windows 上自动回退到系统 Edge。

---

## 演进路线图

- **Phase 0（已完成）**：Stage 0 话语切分、4 路由与能力覆盖矩阵、白名单核验加固、Venue Pulse + 隐私隔离群聊求证卡、SQLite WAL 持久化、`MemoryPort` 端口解耦、504 条后端测试 + 4 条前端 E2E + 对抗式审查 GO 签字。
- **Phase 1（进行中）**：已完成自托管嵌入式 **Mem0** 接入 `MemoryPort`（含本地 Qdrant + PII 闸门 + 时效衰减 + SQLite 自动降级）；下一批推进南京 4 类声明式规则模板、按需邮箱 Magic Link 账号认领、Provider 统一熔断观测与最小审核后台。
- **Phase 2（规划）**：用第二城市单项政策验收规则模板可移植性 → 3–5 城政策轻扩张、第二高密度园区/活动试点、按数据密度自动涌现同日同行微看板。

更多架构决策与边界约束见 [docs/MVP-V5-ARCHITECTURE.md](docs/MVP-V5-ARCHITECTURE.md)。
