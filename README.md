<h1 align="center">赴面 · FuMian（heikes）</h1>

<p align="center">
  面向异地面试、考试、参赛、参会青年的本地确定性「经验 / 政策 — 社交 — 攻略」精准路由与可信到访决策引擎：<br>
  <strong>Stage 0 归属物理隔离 → 四类一级任务路由与能力边界 → 零幻觉白名单核验与群聊 1 秒求证 → 可插拔嵌入式 Mem0 记忆</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-v5.0%20MVP-0F172A?style=flat-square" alt="Version v5.0 MVP">
  <img src="https://img.shields.io/badge/Python-3.11%2B-2563EB?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Vue-3%20%2B%20TypeScript-0F766E?style=flat-square" alt="Vue 3 + TypeScript">
  <a href="backend/tests"><img src="https://img.shields.io/badge/tests-504%20backend%20%2B%204%20E2E-0F766E?style=flat-square" alt="504 backend + 4 E2E tests"></a>
  <img src="https://img.shields.io/badge/memory-SQLite%20%7C%20Embedded%20Mem0-0F172A?style=flat-square" alt="SQLite or Embedded Mem0">
</p>

<p align="center">
  <a href="#完整闭环从网帖核验到可信到访决策">完整闭环</a> ·
  <a href="#效果展示真实路由现场求证与行动工作台">效果展示</a> ·
  <a href="#核心能力">核心能力</a> ·
  <a href="#嵌入式自托管-mem0-记忆引擎">嵌入式 Mem0</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#它不适合什么">边界与局限</a> ·
  <a href="#文档">文档</a>
</p>

<p align="center">
  <img src="docs/assets/v5_hero_compare.png" alt="旧版编排与赴面 MVP v5 对比：同一句小红书60天连住谣言，旧版误建行程算出一万八预算，v5 18ms 原地红灯拦截且严格零写入" width="100%">
</p>

<p align="center">
  <sub>左：Phase 0 对抗审计中复现的旧版 v4.2 真实翻车现场（把网帖 60 天写成本人行程草稿，硬算出 ¥18,955 预算）。右：赴面 MVP v5 本机离线全栈实拍（<code>FUMIAN_OFFLINE=1</code>）——Stage 0 将网帖锁定为第三方引文，路由直入 <code>EXPERIENCE</code>，约 18 ms 原地红灯拦截并给出官方额度依据，<code>visit_episode = 0</code>、预算 0 污染。</sub>
</p>

---

异地去陌生园区面试、考试或参赛，用普通 AI 做行前决策常见三种尴尬：**一是把小红书夸大贴当成本人行程，问一句“能连住 60 天吗”就给你算出一万八预算并落库草稿；二是模型凭语感判政策真假，对“单次最多 3 天”“周末不停运”“8:03 准时发车”胡乱亮绿灯；三是说了“别保存”仍偷偷写记忆，或者换到外地和南京其他片区，系统依旧硬套软件谷云密城路线。**

赴面（FuMian / `heikes`）由 2026 首届南京人才周黑客松 Demo（v4.2）演进而来，走了一条**确定性规则优先、话语归属物理隔离、隐私隔离轻社交、记忆后端可插拔**的工程路径：规则引擎在本地守住零误绿灯底线，SQLite WAL 承载决策恢复与 6 态现场实况，脱敏群聊求证卡解决冷启动没人的难题，个人偏好与复盘则通过 `MemoryPort` 窄接口按需切换本地 SQLite 或嵌入式自托管 Mem0。

---

## 完整闭环：从网帖核验到可信到访决策

```text
① Stage 0 话语归属切分（位于所有槽位抽取与记忆学习之前）
   用户输入 / 独立粘贴原帖 ──→ partition_utterance()
   先扫引号外控制指令 ────────→ 物理切分：attributed_claim(引文) / user_fact(本人) / user_goal(诉求)
                                       hypothetical(假设/代查) / control(别保存/别记录/不搜网)
        │
② Stage 1 四类一级路由 + 5 维能力覆盖矩阵
   classify_route() ─────────→ POLICY（政策速查） · EXPERIENCE（经验核验） · SOCIAL（现场/求证） · GUIDE（行动攻略）
                               控制动作：CLARIFY（单步澄清） · UPDATE（零LLM继承重算） · UNSUPPORTED（诚实边界）
                               5 维能力：policy / transit / venue_ops / social_pulse / public_experience
        │
③ 三层证据裁定 + 隐私隔离轻社交闭环
   L1 官方硬规则 ────────────→ 纯函数白名单红/黄/绿灯 + 站外引流广告拦截（LLM 无权出灯色/URL）
   L2 场点实况脉搏 ──────────→ Venue Pulse 6 态聚合（独立确认时间 confirmed_at 不可被普通票翻转）
                               冷启动缺实况 → 一键生成纯枚举群聊求证卡（/?share=<id> 免登录 1 秒点答回流）
   L3 公开经验提纯 ──────────→ 脱敏面经与园区攻略摘要（明确标非官方，不参与官方裁定）
        │
④ 可插拔记忆端口（MemoryPort）+ 决策权威矩阵
   默认 SqliteMemoryAdapter / 可选嵌入式 Mem0MemoryAdapter（SQLite 单一事实源 + Qdrant on_disk + Outbox）
   仅允许调整排序与展示 DecisionDiff ──→ 严禁改写政策资格与基准预算；禁存/引文/第三方主语严格零写入零外发
```

| 核心支柱 | 解决什么问题 | 关键接口 / 机制 |
| --- | --- | --- |
| **① Stage 0 物理隔离 + 4 路由** | 网帖不污染本人行程、纯查政策不建草稿、外地与其他片区不硬套云密城 | `POST /api/v1/router/dispatch` · `partitioner.py` · 5 维能力矩阵 |
| **② 零误绿灯白名单核验** | 上限冲突、外地政策、双重否定、非官方班次时刻全部确定性拦截 | `verify.py` · `POST /api/v1/plan/verify-and-build` · 码点高亮 |
| **③ 隐私隔离双轨轻社交** | 园区东门封门/接驳变动能实时感知，冷启动靠面试/考点群 1 秒求证回流 | `GET/POST /api/v1/social/pulse\|observations\|share-cards` · `/?share=<id>` |
| **④ 可插拔记忆与嵌入式 Mem0** | 跨月复盘与偏好重排不丢不复活、零 100 条截断、PII/实名/禁存绝不出站 | `MemoryPort` · `Mem0MemoryAdapter` · `mem0_sync_map` Outbox |

---

## 效果展示：真实路由、现场求证与行动工作台

### 全链路工作台四屏实拍：核验抽屉、地铁接驳、预算试算与总览

当用户从原帖核验升级进入完整攻略（`GUIDE`）或直接规划南京行程，系统将官方依据抽屉、地铁/接驳图谱、可调价预算单与总览行动卡拆成四个清晰视图（全部由本机离线 FastAPI + Vue 3 实时渲染）：

<p align="center">
  <img src="docs/assets/v5_four_routes_showcase.png" alt="赴面 MVP v5 全链路工作台四屏实拍：01 经验核验与官方依据抽屉、02 地铁骨架与天隆寺免费接驳、03 赴面预算与宁青驿站试算、04 全量排查总览" width="100%">
</p>

- **① 经验核验与官方依据抽屉**：每条断言按 Unicode 码点高亮原文并附官方原链抽屉（宁青驿站额度折算 / 原 1000 元面试补贴停发公告）。
- **② 地铁骨架与天隆寺免费接驳**：南京南站 → 天隆寺 → 云密城逐站里程与换乘提示，按官方工作日历独立判断是否可考虑接驳。
- **③ 赴面预算单与宁青驿站一键试算**：往返交通、食宿、应急项均可调价，一键对比获批宁青驿站省费空间（示例省 ¥480、实付参考 ¥431），绝不预扣未批补贴。
- **④ 全量排查总览与行动卡**：一屏汇聚结论、天气穿搭、住宿政策边界与周边实惠吃住，支持导出 Markdown 赴面卡与 `.ics` 日历。

### 低频冷启动双轨轻社交闭环：1 秒打卡 → 群聊点答 → 实时印证

低频工具做冷启动社区最容易死在“站内没人发帖”。下图为本机真实双会话连续实测（提问者主窗口 + 无 Cookie 匿名群友窗口），展示状态从 `REPORTED` 实时跃迁至 `CORROBORATED` 的完整闭环：

<p align="center">
  <img src="docs/assets/v5_social_loop_triptych.png" alt="双轨轻社交闭环三联实拍：站内1秒打卡并生成脱敏求证卡，匿名群友打开短链1秒点答，提问者端实时聚合跃迁为 CORROBORATED" width="100%">
</p>

<p align="center">
  <sub>本机真实双会话实拍。① 零行程冷启动直达「云密城现场」，1 秒打卡并生成脱敏短链；② 无 Cookie 匿名群友打开 <code>/?share=&lt;id&gt;</code>（物理不含姓名、公司或行程），1 秒点答即时提交；③ 提问者刷新后实时聚合为 <code>CORROBORATED（有效观察 2 条 · 独立来源 2）</code>，若出现相反实测则显式标记 <code>DISPUTED</code>。</sub>
</p>

---

## 核心能力

### 1. Stage 0 话语归属切分与四类一级路由

在进入任何槽位抽取、攻略编排或偏好学习之前，所有输入统一经过 [partitioner.py](backend/app/router/partitioner.py) 做物理切分，并由 [classifier.py](backend/app/router/classifier.py) 按需分发：

| 片段类型 | 涵盖语义 | 允许流向 | 明确禁止 |
| --- | --- | --- | --- |
| `attributed_claim` | 小红书/牛客/同事/博主引述、中英文单双引号块、独立第三方主语（如「作者自己/作者本人/同事喜欢地铁」） | L1 断言抽取与核验 | 禁止写入本人行程、住宿天数、城市或偏好 |
| `user_fact` | 本人明确肯定的日期、出发地、目的地、天数与偏好陈述 | 当前决策上下文与受控偏好学习 | 疑问句（如「我喜欢地铁？」）不作为肯定偏好写入 |
| `user_goal` | 本次诉求、追问与改期/换城指令 | 生成 4 类一级任务或 `UPDATE` | — |
| `hypothetical` | 假如/假设/模拟/试算对比、代朋友/同学查询（已排除「面试算法岗」中的「试算」误伤） | 仅本次只读推演 | 严格零落盘、零记忆学习、零外发搜索 |
| `control` | 引号外优先扫描：别保存、不要再保存、别记录、别记住偏好、不搜网 | 约束 `ExecutionPolicy` 与全入口写权限 | 严禁被「这篇攻略不要再保存：‘…’」等引号前缀吞掉 |

- **四类一级路由 + 三类控制动作**：`POLICY`（纯政策速查不建行程）、`EXPERIENCE`（断言核验 + 公开经验）、`SOCIAL`（现场实况 + 求证卡）、`GUIDE`（完整攻略），配合 `CLARIFY`（信息不足单步澄清）、`UPDATE`（携带 `decision_id` 零 LLM 继承合并槽位，改为“不住酒店当天往返”或切换江宁/外地时自动清空旧住宿和旧云密城场点）与 `UNSUPPORTED`（外地诚实边界）。
- **5 维能力覆盖矩阵**：不再用单一 `city_supported` 布尔值一刀切，对 `policy / transit / venue_ops / social_pulse / public_experience` 分别声明 `available | partial | stale | unsupported`，严格区分南京云密城、南京其他片区（如江宁开发区）、已知外地城市与未收录城市。

> **写入与禁存契约**：`/router/dispatch`、`/plan/chat`、`/intent/orchestrate` 与 `/memory/episodes` 共享同一套 Stage 0 权限判定；凡出现 `no_save`、`no_memory_learn`（含「别记录」）、假设模拟或代人查询，全链路保证 SQLite 行程/偏好零写入、Mem0 零 `add` 且零 `search` 外发；`/memory/episodes` 收到含禁存或第三方引文的经验时直接返回 `422`。

---

### 2. 确定性白名单核验引擎（零误绿灯底线）

```text
原始引文（按 Unicode 码点切片 [start, end)）
  → extract_claims（本地确定性抽取，默认不送外部 LLM）
  → verify_claims（纯函数对照南京官方规则快照与工作日历）
  → 输出：fact(supported/conflict/unverified) · fit(fit/not_fit/needs_check) · ad(引流风险) · light(绿/黄/红灯)
```

宁可把无法证实的说法标成黄灯（`needs_check`），也绝不对错误或未证实说法亮绿灯：

| 典型边界原帖（均已入自动化回归） | 确定性裁定 | 命中机制 |
| --- | :---: | --- |
| 宁青驿站一类我住了 3 天 | 🟢 绿灯 | 经历陈述未超一类单次 5 天上限 |
| 宁青驿站一类单次最多 3 天 / 仅限 3 天 | 🔴 红灯 | 上限声明与官方「一类单次最多 5 天」冲突 |
| 南京出发去苏州驿站 / 赣州市青年驿站一类最多 5 天 | 🟡 黄灯 | 外地政策隔离，拒绝套用南京宁青驿站规则 |
| 天隆寺接驳车周六早上 8 点有 / 周末不停运 | 🔴 红灯 | 仅工作日运营，识别非工作日肯定与双重否定 |
| 天隆寺接驳车工作日每隔 5 分钟发一班 / 8:03 有一趟 | 🟡 黄灯 | 官方未公布精确间隔或单点发车时刻，提示复核 |
| 天隆寺免费接驳车工作日 07:30 到 09:30 运营 | 🟢 绿灯 | 精确匹配官方运营时段白名单 |
| 天隆寺免费接驳车工作日 8:03 到 9:17 运营 | 🟡 黄灯 | 非官方精确子区间，禁止直接放绿灯 |
| 私信加微进群领内推包过资料 | 🔴 红灯 + 预警 | 横向 `ad` 引流扫描拦截 |

> **精确边界提示**：核验引擎只对照仓库内置的南京规则快照（宁青驿站、面试补贴整合公告、天隆寺免费接驳工作日历等）做确定性裁定，不自动联网抓取各地政务网，也不保证床位名额、审批结果或临时调度班次。

---

### 3. 低频冷启动可活的双轨轻社交（Venue Pulse + 群聊求证卡）

- **场点实况脉搏（`field_observation`）**：纯枚举 1 秒打卡，采用 **6 态生命周期**（`reported → corroborated → disputed → confirmed → stale → revoked`）与分类型时效窗（排队 `60 min`、接驳 `90 min`、临时封门 `240 min`、门禁 `2880 min`、食堂 `7 d`），同一会话同一对象同一时间桶由部分唯一索引防刷去重，未来时间戳超过 10 秒返回 `422`。
- **管理员权威防翻转**：`POST /api/v1/social/observations/{id}/confirm` 强制校验进程环境变量 `FUMIAN_ADMIN_TOKEN` 与请求头 `X-Admin-Token`（未配置时默认关闭返回 `403 ADMIN_DISABLED`）；已确认记录带独立 `confirmed_at`，严禁被普通用户多数票或同值重投刷新覆盖。
- **隐私物理隔离群聊求证卡（`share_verify_request`）**：独立于个人决策表，仅允许白名单枚举字段（`question_type / venue_id / spot_id / time_window / answer_options / expires_at`），禁止传入自由文本或个人行程。生成 `/?share=<id>` 短链发到群里，群友免登录点击即写入结构化观察并实时刷新聚合。

---

### 4. 三层证据体系与决策权威权限矩阵

| 信息来源 | 政策事实 | 本人适用性 | 基准预算 | 行动排序 | 现场实况提示 |
| --- | --- | --- | --- | --- | --- |
| **L1 官方硬规则** | 决定 | 提供条件 | 正式计费依据 | 可约束 | 官方公告 |
| **本人确认条件** | 不可改写 | 提供条件 | 决定基准预算 | 可选择 | — |
| **L2 场点实况脉搏** | 不可改写 | 不可替代资格 | 不可直接冲减 | 可提权备选 Plan B | 实时更新 |
| **L3 公开经验摘要** | 不可改写 | 不可替代资格 | 不可改写 | 补充准备清单 | 明确标非官方 |
| **L4 个人记忆（`MemoryPort`）** | 不可改写 | 不可替代资格 | 不可改写（仅示潜在可省） | 可调整并输出 `DecisionDiff` | 仅作历史参考 |

---

## 嵌入式自托管 Mem0 记忆引擎

业务路由、对话助手、偏好管理、跨月复盘与亲历反馈全部通过 [port.py](backend/app/memory/port.py) 的 `MemoryPort` 窄接口解耦，默认零依赖使用 `SqliteMemoryAdapter`，并内置生产加固版 **`Mem0MemoryAdapter`**（[mem0_adapter.py](backend/app/memory/mem0_adapter.py)），**无需单独部署 Docker 或独立向量库服务**：

<p align="center">
  <img src="docs/assets/v5_mem0_architecture.png" alt="嵌入式自托管 Mem0 架构展板：全入口 Stage 0 守卫、全链路出站安全闸门、SQLite 单一事实源 + 本地 Qdrant on_disk=True + Outbox 可靠删除队列" width="100%">
</p>

- **SQLite 单一事实源 + 本地持久化 Qdrant 索引**：SQLite 始终持有偏好与行程真相；Mem0 配置本地 Qdrant 显式开启 `on_disk=True` 并将依赖收紧到 `mem0ai>=1.0.10,<2`（规避旧版 SDK 启动时 `shutil.rmtree(path)` 误删风险），退出时 `lifespan` 自动调用 `close()` 释放 Windows 本地文件锁。
- **Outbox 删除队列与 100 条截断免疫**：通过本地 `mem0_sync_map` 维护 `(owner_session, kind, local_id) -> mem0_id` 与 `pending_delete` 状态——删除失败时保留待删记录、恢复后自动重试清除；既彻底杜绝故障恢复后的双库状态分裂与清空复活，又绕开真实 SDK `get_all(limit=100)` 截断；语义重排先拉取该用户全部活跃偏好再排序截断，不提前丢候选。
- **全链路出站安全闸门与白名单检索**：所有写入 Mem0 的偏好与行程复盘（草稿 `draft` 绝不镜像）先经本地 PII、第三方实名（含「同事王小明」「我和王小明一起去南京」等）、掩码残留（`**`/`＊＊`）、引流广告与 Stage 0 引文/禁存检查；`search` 查询通过受控领域白名单词表 `_SAFE_QUERY_TOKEN_RE` 构造，绝不把未受控自由文本外发；初始化期用 `inspect.signature` 探测 `infer` 参数，绝不因异常回退偷偷开启推理。
- **透明降级与零写锁读路径**：未安装 `mem0ai`、缺少 Key 或处于 `FUMIAN_OFFLINE=1` 时自动回退 `sqlite_fallback`（可通过 `GET /api/v1/health` 的 `memory_backend` 核验）；`GET /memory/preferences` 与 `GET /memory/timeline-summary` 严格只读零写锁，兼容无 `state` 列的旧映射表自动迁移。

```bash
# 3 步开启嵌入式 Mem0（默认 SQLite 模式下可跳过）
cd backend
python -m pip install -e ".[mem0]"
```

在 `backend/.env` 中配置并重启后端（默认复用 `LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL`，也可通过 `MEM0_*` 单独指定）：

```env
FUMIAN_MEMORY_BACKEND=mem0
MEM0_EMBEDDING_MODEL=text-embedding-3-small
MEM0_EMBEDDING_DIMS=1536
MEM0_TTL_DAYS=90
MEM0_ENABLE_INFER=0
```

---

## 快速开始

需要 **Python 3.11+**（SQLite 3.37+，支持 STRICT 表与 JSON 函数）与 **Node.js 20+**。

### 体验方式 1：离线零 Key 启动前后端（默认 SQLite 记忆）

```bash
# 1) 启动后端（Windows PowerShell 用 Copy-Item .env.example .env）
cd backend
cp .env.example .env
python -m pip install -e ".[test]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1

# 2) 新开终端启动前端（访问 http://127.0.0.1:5173，公开求证卡访问 /?share=<id>）
cd frontend
npm install
npm run dev
```

> 离线零外网演示可在启动后端前设置进程环境变量 `FUMIAN_OFFLINE=1`（PowerShell：`$env:FUMIAN_OFFLINE="1"`），所有规则核验、Stage 0 路由、现场脉搏与求证卡均可在本地零 Key 完整运行。

### 体验方式 2：跑通全量测试、Mem0 专项回归与前端离线 E2E

```bash
# 后端 504 项测试（含 13 项 Mem0 安全/Outbox 回归、41 项 MVP v5 回归与 40 项严格路由 Golden Eval）
cd backend
python -m pytest -q

# 前端类型检查、生产构建与 4 项 Playwright 离线 E2E（未装 Chromium 时 Windows 自动回退系统 Edge）
cd frontend
npm run build
npm run test:e2e
```

### 体验方式 3：只读 MCP 工具接入（OpenClaw / Coding Agent）

安装 `.[test]` 或 `.[mcp]` 后，可直接把 `mcp/server.py` 配置为 stdio MCP Server（详见 [mcp/SKILL.md](mcp/SKILL.md)），在宿主机内直接调用本地规则核验与断言抽取，不启动 HTTP 服务、不写数据库、不访问外网。

### 运行模式与关键状态码

| 运行模式 | `memory_backend` | 适用场景 | 外部依赖 |
| --- | --- | --- | --- |
| 默认本地模式 | `sqlite` | 离线演示、单机开发、零额外依赖运行 | 无（可选配置 LLM / 高德 / MCP） |
| 嵌入式 Mem0 模式 | `mem0` | 语义偏好重排与跨月经验语义召回 | `pip install -e ".[mem0]"` + OpenAI 兼容 Key |
| 自动降级模式 | `sqlite_fallback` | 配了 `mem0` 但离线、缺包或无 Key | 自动透明降级，主链路不中断 |
| 无状态压测模式 | `null` | 验证零记忆下路由与核验主链路 100% 独立成立 | 无 |

| HTTP 状态码 | 准确含义 |
| :---: | --- |
| `200` / `201` | 路由调度、实况提交、求证卡创建或偏好写入成功 |
| `403` | 实况确认未配置 `FUMIAN_ADMIN_TOKEN`（`ADMIN_DISABLED`）、凭据错误，或普通会话尝试撤销他人观察 |
| `404` / `410` | 偏好、求证卡或内存中计划会话不存在 / 已过期（超过 30 分钟 TTL） |
| `409` | 计划重算或增强版本冲突（`REVISION_CONFLICT`），需同步最新 `revision` |
| `422` | 参数越界、含 PII/第三方实名/引流、未来观察时间超 10 秒，或 `/memory/episodes` 含禁存/引文冲突 |
| `429` | 触发来源地址每分钟限流（默认 `FUMIAN_RATE_LIMIT=300`） |
| `503` | SQLite 启动不可用、规则快照损坏，或 `NullMemoryAdapter` 下调用显式写行程接口 |

---

## 它不适合什么

- **想要全国任意城市开箱即用的本地政策与精准接驳**：当前确定性 L1 官方规则与场点脉搏深度覆盖**南京（及软件谷云密城）**；外地城市与南京其他片区会明确声明能力边界并只提供通用风险/引流鉴别与面经准备，绝不拿南京规则硬凑。
- **指望系统替你承诺驿站床位、补贴获批或精准到分钟的临时班车**：规则引擎只核对已公布的官方政策边界与常规工作日历，不替代“我的南京/宁企通”官方申请，也不编造未公开的发车时刻。
- **当作高并发多进程集群或开放论坛直接上线**：当前 `PlanStore` 在单进程内存中维护（需 `--workers 1`），社交层聚焦结构化 1 秒打卡与脱敏群聊求证，不做无审核自由发帖广场；正式开放管理员确认前务必配置独立 `FUMIAN_ADMIN_TOKEN`。
- **以为开启 `FUMIAN_MEMORY_BACKEND=mem0` 且 `MEM0_ENABLE_INFER=0` 会自动用大模型总结自由对话**：默认 `MEM0_ENABLE_INFER=0` 只落确定性脱敏偏好标签 + 向量召回（更快、零额外 LLM 费用且零误抽取风险）；仅在明确开启 `MEM0_ENABLE_INFER=1` 且文本通过全量出站安全闸门时才启用 Mem0 LLM 推理。
- **期望离线测试证明真实外部供应商或真实 Qdrant 并发压测**：仓库 504 项后端测试与 4 项前端 E2E 均在离线隔离环境通过（Mem0 专项使用贴近 `mem0ai>=1.0.10` 默认 `limit=100` 的模拟客户端），接入真实供应商与本地 Qdrant 落盘仍需在你自己的 `.env` 下做一次联调冒烟。

---

## 折叠参考与演进记录

<details>
<summary><strong>完整 /api/v1 核心接口速览与端到端 curl 闭环</strong></summary>

| 能力域 | 接口 | 用途 |
| --- | --- | --- |
| **v5 路由调度** | `POST /api/v1/router/dispatch` · `GET /api/v1/router/decisions/{id}` | Stage 0 切分 + 4 路由调度 + 三层证据返回 / 重启后恢复决策快照 |
| **场点实况脉搏** | `GET /api/v1/social/pulse` · `POST /api/v1/social/observations` | 查询 6 态实时聚合 / 提交 1 秒结构化现场实测 |
| **群聊求证卡** | `POST /api/v1/social/share-cards` · `GET /api/v1/social/share-cards/{id}` · `POST /api/v1/social/share-cards/{id}/respond` | 创建脱敏求证卡 / 群友公开查看 / 免登录 1 秒点答回流 |
| **审核与撤销** | `POST /api/v1/social/observations/{id}/revoke` · `POST /api/v1/social/observations/{id}/confirm` | 本人撤回或管理员撤销 / 管理员正式确认（需 `X-Admin-Token`） |
| **核验与攻略（兼容）** | `POST /api/v1/plan/verify-and-build` · `POST /api/v1/plan/recalculate` · `POST /api/v1/plan/enrich` · `POST /api/v1/route/plan` · `POST /api/v1/plan/push` | 原文码点高亮核验、`<200ms` 零 LLM 重算、异步天气/路线增强与赴面卡导出 |
| **记忆、预算与运维** | `GET/POST/DELETE /api/v1/memory/preferences` · `POST /api/v1/memory/episodes` · `GET /api/v1/memory/timeline-summary` · `POST /api/v1/budget/estimate` · `GET /api/v1/health` | 偏好管理（只读零写锁）、行程记录、跨月复盘、预算估算与健康检查 |

```bash
# 1) 检查服务与当前记忆后端
curl -s http://127.0.0.1:8000/api/v1/health

# 2) 经验谣言核验（Stage 0 物理隔离，零误建行程）
curl -s -X POST http://127.0.0.1:8000/api/v1/router/dispatch \
  -H "Content-Type: application/json" \
  -d '{"user_message":"小红书说宁青驿站可以随便连住60天，是真的吗？","use_live_llm":false}'

# 3) 创建脱敏群聊求证卡并由匿名群友 1 秒回流
curl -s -X POST http://127.0.0.1:8000/api/v1/social/share-cards \
  -H "Content-Type: application/json" \
  -d '{"venue_id":"yunmicheng","spot_id":"east_gate","question_type":"gate_access","time_window":"today_morning"}'
```

</details>

<details>
<summary><strong>环境变量全量清单（.env 与仅进程环境边界）</strong></summary>

完整模板见 [backend/.env.example](backend/.env.example)，系统进程环境变量始终优先于 `.env`：

| 作用域 | 变量名 | 说明 |
| --- | --- | --- |
| `.env` / 进程 | `LLM_API_BASE`、`LLM_API_KEY`、`LLM_MODEL` | OpenAI 兼容模型地址（如 ModelVerse `qwen3.8-flash`） |
| `.env` / 进程 | `AMAP_API_KEY`、`FUMIAN_OPEN_METEO` | 高德路线与 Open-Meteo 天气开关（默认 `1`） |
| `.env` / 进程 | `TINYFISH_API_BASE`、`TINYFISH_API_KEY` | 实时公开面经与园区攻略搜索 |
| `.env` / 进程 | `XHS_MCP_URL`、`NOWCODER_MCP_URL`、`COMPANY_MCP_URL` | 小红书、牛客与企业情报 MCP 端点 |
| `.env` / 进程 | `FUMIAN_MEMORY_BACKEND`、`MEM0_QDRANT_PATH`、`MEM0_HISTORY_DB`、`MEM0_COLLECTION` | 记忆后端切换（`sqlite`/`mem0`/`null`）与本地持久化路径 |
| `.env` / 进程 | `MEM0_API_BASE`、`MEM0_API_KEY`、`MEM0_LLM_MODEL`、`MEM0_EMBEDDER_*`、`MEM0_EMBEDDING_MODEL`、`MEM0_EMBEDDING_DIMS`、`MEM0_TTL_DAYS`、`MEM0_ENABLE_INFER` | Mem0 模型/嵌入向量配置、TTL 天数（默认 `90`）与语义推理开关（默认 `0`） |
| **仅进程环境** | `FUMIAN_DB`、`FUMIAN_RATE_LIMIT`、`FUMIAN_OFFLINE`、`FUMIAN_ADMIN_TOKEN` | 在 `.env` 中填写不生效；防止误提交密钥或意外开放管理员确认接口 |

</details>

<details>
<summary><strong>Stage 0、核验器与 Mem0 出站闸门的精确边界</strong></summary>

- **Stage 0 能拦住**：中英文单双引号包裹的多句引文；无引号同句间接引述（「小红书说宁青驿站免费，预算有限」）；独立第三方主语陈述（「作者自己/作者本人/同事喜欢地铁」）；引号外前缀控制指令（「这篇攻略不要再保存：‘…’」「别记录」「请不要再保存」）；假设与代人查询；问号结尾疑问偏好（「我喜欢地铁？」）。
- **Stage 0 已知边界**：基于规则状态机实现，极端绕口或隐含反讽的自然语言仍可能误判为普通事实，因此所有写库操作仍受 `ExecutionPolicy` 与本地 PII/引流扫描二次兜底。
- **Mem0 出站闸门**：`add` 拒绝所有 PII、第三方实名（含角色词、伴随介词和常见姓名后缀）、引流广告、掩码残留（`**`/`＊＊`）、禁存与引文；`search` 仅对通过整句安全检查的查询按 `_SAFE_QUERY_TOKEN_RE` 提取受控领域词，任意自由文本与未知人名不会进入向量检索请求。

</details>

<details>
<summary><strong>仓库结构与演进路线图（v4.2 → MVP v5 Phase 0 → Phase 1 → Phase 2）</strong></summary>

```text
heikes/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI 路由（router_v5 / companion / plan / route / experiences / public）
│   │   ├── engine/         # 确定性核验器、行动卡、预算、路线图谱、状态图编排
│   │   ├── memory/         # MemoryPort、Sqlite / Mem0 / Null 适配器、脱敏偏好与行程记忆
│   │   ├── router/         # Stage 0 归属切分、Stage 1 四路由分类与能力矩阵、统一调度器
│   │   ├── repositories/   # SQLite WAL 持久化（决策 / 6 态实况 / 求证卡 / 审核日志）
│   │   ├── privacy/        # 等长码点 PII 掩码与脱敏校验
│   │   └── providers/      # LLM / 高德 / 天气 / 社区 / TinyFish 适配与离线隔离
│   ├── migrations/         # SQLite 增量迁移脚本（含 004_mvp_v5_tables.sql）
│   └── tests/              # 504 项后端测试（Golden Eval / MVP v5 回归 / Mem0 对抗回归）
├── frontend/
│   ├── src/                # Vue 3 + TypeScript + Pinia（Intake / Overview / Verifier / VenueExperience / ShareCardRespond）
│   └── e2e/                # 4 项 Playwright 离线 E2E
├── mcp/                    # 本地只读 stdio MCP Server 与 SKILL.md
└── docs/                   # 架构规范、产品设计与实拍资源
```

- **v4.2（黑客松基线）**：南京软件谷云密城单场景核验、行动卡、路线图谱、预算与只读 MCP。
- **Phase 0（已完成）**：Stage 0 话语归属切分、4 路由与 5 维能力矩阵、白名单核验加固、Venue Pulse 6 态机 + 隐私隔离群聊求证卡、SQLite WAL 持久化与 `MemoryPort` 端口解耦（504 项后端测试 + 4 项 E2E + 多轮对抗式审查 GO 签字）。
- **Phase 1（进行中）**：已完成自托管嵌入式 **Mem0** 接入（SQLite 事实源 + 本地 Qdrant `on_disk=True` + Outbox 清理 + 白名单出站闸门）；下一批推进南京 4 类声明式规则模板、按需邮箱 Magic Link 账号认领、Provider 统一熔断与最小审核后台。
- **Phase 2（规划）**：通过第二城市单项政策验证模板可移植性 → 3–5 城政策轻扩张、第二高密度园区/活动试点、按数据密度自动涌现同日同行微看板。

</details>

---

## 文档

| 文档 | 内容 |
| --- | --- |
| [MVP v5 架构与路由规范](docs/MVP-V5-ARCHITECTURE.md) | 产品定位、Stage 0 切分、4 路由与能力矩阵、三层证据体系与权威权限矩阵 |
| [后端契约与接口文档](backend/README.md) | 详细请求/响应字段、v4.2 兼容编排、路线骨架与验收压测说明 |
| [环境变量示例](backend/.env.example) | 全部供应商、嵌入式 Mem0 与仅进程环境变量模板 |
| [只读 MCP 技能说明](mcp/SKILL.md) | OpenClaw / 本地 Agent 接入只读 stdio MCP 的配置方式 |
| [产品需求文档（PRD）](docs/PRD.md) · [项目设计](docs/PROJECT-DESIGN.md) | 早期黑客松阶段原始需求与场景设计背景 |

## 致谢与说明

- 本项目起源于 **2026 首届南京人才周黑客松**参赛作品「赴面 · 南京」，后续演进为面向通用到访决策场景的 MVP v5。
- 官方政策与接驳日历依据南京市人民政府、南京市人社局及雨花台区公开政务公告整理，实际资格、床位与班次请始终以官方渠道最新公告为准。
