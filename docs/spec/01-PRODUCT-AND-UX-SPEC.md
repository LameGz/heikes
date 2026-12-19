# 《赴面 · 南京》产品与前端交互详细设计 Spec (v1.1)

> 联合设计：Gemini 4 Neon × GPT-6.3 Astra (Max) · 已完成华为云码道（CodeArts Doer）18 项审计闭环修订（v1.0 → v1.1）  
> 适用赛事：中国（南京）软件谷 · “聚金陵·创未来” 2026 首届南京人才周黑客松（**AI + 生活服务**）  
> 核心交付边界：H0–H24 核心 Web 闭环（4 个主页面 + 1 个证据详情抽屉）；H24–H30 可选只读 MCP / OpenClaw Skill 扩展。

---

## 一、产品定位与核心答辩铁证

### 1.1 一句话定位与 Slogan
- **项目名称**：赴面 · 南京（英文代号：`FuMian-NJ`）
- **Slogan**：**第一次来南京，也能像来过一样。**
- **核心定位**：面向首次来南京软件谷（云密城）参加线下面试、参赛或参会的外地青年，将真假混杂、可能过期、不匹配个人条件的社区经验，转化为**有官方证据、适配本人条件、可即时重算的「住 · 行 · 穿 · 避」个人落脚行动卡**。

### 1.2 三大现场可验证的答辩铁证（评审必看）
1. **同一个“30天”**：精准区分宁青驿站一类/二类单次上限（5天/10天）、年度上限（15天/30天）、跨站折算（一类1天=二类2天，合计≤30天）与共享申请次数（≤3次）。
2. **同一个“1000元”**：不粗暴打假，而是同时亮出 2024 原政策答复与 2025-01-01 停止公告双证据链，将过期政策标红并移出福利推荐。
3. **同一条“软件谷免费接驳线”**：用户把面试/乘车日期从 **周一 08:00** 切到 **周日 08:00**（或 **周一 12:00**），前端在 **不重新调用 LLM（`extraction_invocations = 0`）** 的前提下毫秒级重算，自动撤下接驳推荐并切换常规公共交通方案。

### 1.3 严格反范围（明确不做）
- ❌ 泛旅游攻略、景点打卡推荐、美食榜单
- ❌ 模拟面试刷题、招聘投递平台
- ❌ 酒店房源比价、在线预订、支付交易、余房承诺
- ❌ 分钟级死板打卡日程表（保留对 P 人友好的“三阶段弹性卡片”，仅锁定面试/活动硬时间）
- ❌ 小红书/牛客自动化登录爬虫、违规抓取
- ❌ 独立用户注册登录系统、社区评论点赞流、向量数据库

---

## 二、全栈工程目录树

```text
D:\南京黑客松\
├── docs\
│   └── spec\
│       ├── 01-PRODUCT-AND-UX-SPEC.md       # 本文档：产品、视觉、交互与交付规范
│       ├── 02-BACKEND-ENGINE-AND-API-SPEC.md # 后端领域模型、核验引擎、API与MCP契约
│       ├── 03-QA-AND-DELIVERY-SPEC.md      # 66条pytest + 14条Playwright与码道录屏规范
│       ├── policies_nanjing.seed.json      # 南京官方政策与接驳规则种子数据（9规则/8来源）
│       └── 001_init.sql                    # SQLite 3.37+ STRICT 初始化迁移脚本
├── backend\
│   ├── app\
│   │   ├── main.py                         # FastAPI 入口、CORS、匿名 HttpOnly 会话中间件
│   │   ├── config.py                       # 环境变量（LLM Key、AMAP Key、会话TTL）
│   │   ├── api\                            # plans.py / policies.py / venues.py / experiences.py / health.py
│   │   ├── schemas\                        # visit.py / claim.py / verdict.py / policy.py / cards.py / experience.py
│   │   ├── engine\                         # extract.py / normalize.py / verify.py / eligibility.py / calendar.py / advertising.py / commute.py / outfit.py / cards.py
│   │   ├── providers\                      # llm.py / amap.py / weather.py
│   │   ├── repositories\                   # catalog.py / experience.py / scene.py
│   │   ├── privacy\                        # redaction.py（本地PII正则与脱敏）
│   │   └── sessions\                       # plan_store.py（30分钟单进程内存会话）
│   ├── data\
│   │   ├── policies_nanjing.json           # 复制自 docs/spec/policies_nanjing.seed.json
│   │   └── demo_posts.json                 # 明确标注“演示样本”的混合经验帖夹具
│   ├── migrations\
│   │   └── 001_init.sql
│   └── tests\                              # unit/ api/ fixtures/ integration/
├── frontend\
│   ├── src\
│   │   ├── main.ts
│   │   ├── App.vue                         # 顶栏步骤导航 + 降级状态条 + 路由/视图容器
│   │   ├── api\                            # client.ts（统一封装 AbortController 与 revision 保护）
│   │   ├── stores\                         # usePlanStore.ts（VisitContext、claims、verdicts、cards、revision）
│   │   ├── types\                          # 与后端 Pydantic 1:1 对应的 TS 类型
│   │   ├── views\
│   │   │   ├── IntakeView.vue              # 页面①：我要去面试
│   │   │   ├── VerifierView.vue            # 页面②：经验鉴别室
│   │   │   ├── ActionCardView.vue          # 页面③：我的赴面卡（含快捷日期/目的重算条）
│   │   │   └── VenueExperienceView.vue     # 页面④：现场与经验
│   │   └── components\
│   │       ├── EvidenceDrawer.vue          # 抽屉⑤：证据详情抽屉
│   │       ├── HighlightedPost.vue         # 基于 Array.from(text) 的 Unicode 安全原文高亮组件
│   │       ├── QuickRecalcBar.vue          # 顶部悬浮日期/乘车时间/目的即时重算条
│   │       ├── StatusBadge.vue             # 红/黄/绿语义状态徽章（直接读取后端 verdict.light）
│   │       └── ProviderStatusBanner.vue    # 外部依赖降级/离线明确提示条
│   └── e2e\                                # Playwright 测试脚本（UI01–UI14）
└── mcp\                                    # [P2 可选扩展 H24–H30] 只读 MCP Server + SKILL.md
    ├── server.py
    └── SKILL.md
```

---

## 三、视觉设计系统（Design Tokens）

设计定位：**克制、可信、信息密度清晰的“城市落脚实用手册”风格**，彻底区别于聊天机器人对话框界面。

| Token 类别 | 变量名 | 色值 / 规范 | 使用规则 |
|---|---|---|---|
| **主背景** | `--bg-canvas` | `#F7F9F8`（浅暖灰白） | 全局页面底色，减轻长时间阅读压力 |
| **卡片底色** | `--bg-surface` | `#FFFFFF`（1px `#E2E8F0` 边框） | 行动卡、断言卡、实拍卡片 |
| **主品牌色** | `--brand-primary` | `#0F5C5C`（深青/金陵松石绿） | 主按钮、选中 Tab、阶段锚点 |
| **主色浅底** | `--brand-soft` | `#E6F2F2` | 关键提示高亮底、目的标签 |
| **正文字色** | `--text-primary` | `#0F172A` | 标题、正文、结论 |
| **次文字色** | `--text-secondary` | `#475569` | 来源说明、核验日期、辅助解释 |
| **🟢 核验绿** | `--light-green` | 文字 `#166534` / 底 `#DCFCE7` | **仅用于** `verdict.light === 'green'`（有依据且当前适用） |
| **🟡 核验黄** | `--light-yellow` | 文字 `#92400E` / 底 `#FEF3C7` | **仅用于** `verdict.light === 'yellow'`（待确认/缺信息/主观经验） |
| **🔴 核验红** | `--light-red` | 文字 `#991B1B` / 底 `#FEE2E2` | **仅用于** `verdict.light === 'red'`（冲突/已停发/当前不适用/站外引流） |
| **字体排版** | `font-sans` | `PingFang SC, Microsoft YaHei, Inter, sans-serif` | 金额/时间/版本号使用 `tabular-nums` 等宽数字 |
| **布局断点** | Desktop / Mobile | 桌面端 `max-w-6xl` 双栏对比；移动端自动堆叠单栏 | 保证答辩大屏与手机端均可清晰截图 |

> **红黄绿铁律**：红、黄、绿三色**严格保留给后端返回的 `verdict.light`**，不得用于装饰按钮或普通标签；且红灯旁**必须**展示后端的中文原因标签（如“当前时段不适用”“政策已停止”“站外引流风险”），禁止统称为“虚假信息”。

---

## 四、4 个主页面 + 1 个证据详情抽屉交互 Spec

### 顶栏全局导航与状态栏
- 左侧：`赴面 · 南京` 标识 + 当前激活规则库版本徽章（如 `规则库 nj-20261219.1 · 核验至 2026-12-19`）。
- 中部 4 步视图切换器（非强制线性锁死，支持随时切换查看）：
  1. `我要去面试` (`data-testid="nav-intake"`)
  2. `经验鉴别室` (`data-testid="nav-verifier"`)
  3. `我的赴面卡` (`data-testid="nav-cards"`)
  4. `现场与经验` (`data-testid="nav-venue"`)
- 顶部条件降级横幅 (`ProviderStatusBanner.vue`, `data-testid="provider-banner"`)：当 `providers.llm / route / weather` 任一不为 `ok` 且已触发请求时展示清晰说明（例如：“天气接口暂不可用，已提供基础场合穿搭建议”），**绝不悄悄隐藏故障或用假数据冒充成功**。

---

### 页面 ①：`我要去面试` (`IntakeView.vue`) — 对应 Word 图 3-1

**布局结构**：左右双栏（桌面端）—— 左侧「行程与个人条件表单」，右侧「可选：粘贴社区经验帖 + 一键载入演示样本」。

1. **快捷演示入口（答辩高频按钮）**：
   - 按钮 `一键载入南京软件谷面试演示样例` (`data-testid="load-demo"`)：
     - 自动填入预设 `VisitContext`：目的=`interview`，抵达=`2026-12-19T17:00:00+08:00`（固定周六抵达，保证后续切周日/周一均合法），面试=`2026-12-21T10:00:00+08:00`（周一），计划乘接驳时间=`2026-12-21T08:00:00+08:00`，目的地=`yunmicheng`，抵达枢纽=`南京南站`，需住宿=`true`，入住=`2026-12-20`，天数=`2`，站点偏好=`B`，默认填入合规的 `eligibility` 初筛条件。
     - 自动填入明确标注`【演示样本】`的混合社区经验帖（含月租1200+加微信、宁青驿站30天、1000元补贴、地铁10分钟直达、天隆寺天天免费接驳、穿拖鞋面试也能过）。
2. **核心表单控件与 `data-testid`**：
   - 来宁目的三选一分段控件：`面试 / 参赛 / 参会` (`data-testid="purpose-interview"`, `data-testid="purpose-hackathon"`, `data-testid="purpose-conference"`)
   - 抵达日期时间 (`data-testid="arrival-datetime"`)
   - 活动/面试日期 (`data-testid="event-date"`) 与时间 (`data-testid="event-time"`)
   - 计划乘接驳时间（可选，清晰标注与活动开始时间不同）(`data-testid="boarding-time"`)
   - 目的地（首版锁定 `南京软件谷·云密城`）+ 抵达枢纽选择（`南京南站 / 南京站 / 禄口机场 / 自定义`）(`data-testid="arrival-hub"`)
   - 是否需要住宿开关 (`data-testid="needs-lodging"`) → 展开折叠区「宁青驿站资格初筛（全部可选，不填则按未知/待确认处理，不默认符合）」(`data-testid="eligibility-panel"`)
3. **社区经验帖输入区（可选，不填也能直接生成赴面卡）**：
   - 文本框 (`data-testid="raw-post-input"`, max 4000 字符，实时计数)
   - 隐私告知勾选框：`允许将脱敏后的文本发往远端大模型拆解断言（默认仅本地提取，手机号/微信号将在本地预先掩码）` (`data-testid="allow-remote-extract"`)
4. **主提交按钮与等待态设计（响应审计 #17）**：
   - `开始核验并生成我的赴面卡` (`data-testid="verify-submit"`) → 调用 `POST /api/v1/plan/verify-and-build`。
   - **最长 16s 等待态防护**：提交期间立即禁用按钮并展示分步进度文案（`正在本地脱敏 → 拆解断言 → 核验南京官方政策…`）；超过 5 秒追加提示 `远端模型响应较慢，超时将自动切换本地规则核验`，避免评委误判页面卡死。
   - **本地默认路径一致性（响应审计 #16）**：`allow_remote_extract` 默认 `false` 时走本地提取器，必须完整覆盖演示样本 6 类断言及共享 span（`×2` 角标），确保断网与联网演示核心亮点一致。
   - 成功后：若有帖子断言自动进入 **页面 ② 经验鉴别室**；若无帖子（`claims.length === 0`）直接进入 **页面 ③ 我的赴面卡**。

---

### 页面 ②：`经验鉴别室` (`VerifierView.vue`) — 对应 Word 图 3-2

**核心目标**：让评委 3 秒看懂“AI 不是在写读后感，而是在逐句拆解独立断言并用官方证据逐条裁定”。

**布局结构**：
- **顶部汇总统计条**：共拆解 `N` 条独立断言（🟢 可用 `x` / 🟡 待确认 `y` / 🔴 冲突·过期·不适用·引流 `z`），右侧提供按钮 `查看我的赴面行动卡 →` (`data-testid="go-action-cards"`)。
- **左栏：原文交互高亮视图 (`HighlightedPost.vue`)**：
  - 使用 `Array.from(text)` 按 Unicode 码点安全切分（防止 Emoji 导致偏移错位）。
  - **双文本索引铁律（响应审计 #14）**：前端高亮区间只消费基于**等长脱敏原文**计算并校验过的 `claim.start..end`；绝不消费归一化去空白文本的索引。
  - 按每条断言的 `start..end` 渲染底部色条（红/黄/绿）；多条断言共享同一 span（如“地铁10分钟直达云密城”拆出耗时+直达两条断言）时，取最高风险灯色（红 > 黄 > 绿）并在右上角显示数字角标 `×2`。
  - 点击任意高亮片段，右侧自动滚动定位对应断言卡，并可直接打开证据抽屉。
- **右栏：独立断言核验列表**：
  - 每张断言卡包含：`data-testid="claim-card-{claim_id}"` + 语义徽章（`fact` 中文标签 + `fit` 中文标签 + 若有 `ad` 独立显示红色风险标）+ 原文摘录 + 一句话行动建议 + `查看证据与原因` 按钮 (`data-testid="open-evidence-{claim_id}"`)。
  - **关键信息区分展示**：例如接驳车周日场景，断言卡清晰写明 `事实：有官方依据` + `对你：当前不适用（非工作日）` (`data-testid="shuttle-reason"`)，彻底杜绝把真实公告误标成“谣言”。

---

### 页面 ③：`我的赴面卡` (`ActionCardView.vue`) — 对应 Word 图 3-3

**核心目标**：把核验结论直接变成 P 人拿起来就能用的三阶段行动卡，并支持**页面顶部一键改日期/改时间/改目的的零 LLM 即时重算**！

1. **顶部悬浮即时重算条 (`QuickRecalcBar.vue`)**：
   - 内嵌快捷控件：`活动日期` (`data-testid="event-date"`)、`计划乘车时间` (`data-testid="boarding-time"`)、`来宁目的` (`data-testid="quick-purpose"`)、按钮 `即时重算` (`data-testid="recalculate"`)。
   - **日期切换同步与钳制保护（响应审计 #9 / #12）**：
     - 当修改 `event-date`（例如 `2026-12-21` 改为 `2026-12-20`）时，自动同步更新 `event_at` 与 `boarding_at` 的日期部分；
     - 若新日期等于 `arrival_at` 所在日期且同步后出现 `boarding_at < arrival_at` 或 `boarding_at >= event_at`，前端执行确定性钳制：**自动清空 `boarding_at` 并展示行内提示“抵达当天请重新选择乘车时间”**（或钳制至 `arrival_at` 且 `< event_at`），严禁静默提交非法时间顺序。
     - 若 `recalculate` 返回 **`404 PLAN_NOT_FOUND` 或 `410 PLAN_EXPIRED`**，前端走统一恢复动线：提示“当前会话已过期或服务已重启”并提供一键 `重新核验生成赴面卡` 按钮；若返回 `409 REVISION_CONFLICT` 则提示同步最新状态。
   - **零 LLM 重算 & 竞态防覆盖机制**：
     - 点击重算只调用 `POST /api/v1/plan/recalculate`（携带 `plan_ref`、`base_revision` 与完整新 `context`）。
     - 展示轻量徽标：`规则引擎即时重算 · 本次 LLM 调用 0 次 · 耗时 xx ms` (`data-testid="recalc-metrics"`)。
     - 收到 `refresh_required: ["route", "weather"]` 后，前端异步发起 `POST /api/v1/plan/enrich`（传入最新 `revision`），并保存 `AbortController`；若用户快速连点切换日期，立即 `abort()` 前一次 `enrich` 请求，且合并更新前严格校验 `resp.revision === store.revision`，杜绝旧结果覆盖新界面（覆盖 Playwright `UI13`）。
2. **三阶段切换 / 分区展示（按目的动态文案）**：
   - 阶段 1：`出发前` (`before_departure`)
   - 阶段 2：`抵达南京` (`on_arrival`)
   - 阶段 3：`面试当天`（参赛时显示 `比赛当天`，参会时显示 `会议当天`）(`interview_day`)
3. **四维行动卡网格（住 / 行 / 穿 / 避）**：
   - **住 (`stay`)**：宁青驿站初筛固定文案（严禁出现“保证申请成功/预留床位”）+ 官方入口路径 + 南京南站首站服务中心 + 周边比选区域建议。
   - **行 (`travel`)**：
     - 当接驳车适用时，渲染 `data-testid="shuttle-candidate"` 卡片（天隆寺3号口 → 云密路北，标注试运营以现场为准）；
     - 当切到周日或午间平峰时，`shuttle-candidate` **DOM 完全移除（`count === 0`）**，替换为 `data-testid="regular-transit"`（常规公共交通替代建议）并展示 `data-testid="shuttle-reason"`。
   - **穿 (`wear`)**：展示当前天气依据（气温/现象或降级提示）+ 场合基础着装 + 随身必备物（如面试带邀请函/简历、比赛带电脑/充电器）。
   - **避 (`avoid`)**：集中呈现已停发补贴、条件冲突政策、站外引流拦截与待核对清单；每条卡均可点击关联的 `claim_id` / `evidence` 拉出 **证据详情抽屉**。

---

### 页面 ④：`现场与经验` (`VenueExperienceView.vue`) — 对应 Word 图 3-4

1. **实景实地模块（对应“让我提前感受现场环境”）**：
   - 调用 `GET /api/v1/venue/yunmicheng/scenes`。
   - **已采集实拍图状态**：网格展示 5–8 张云密城现场实拍照片（含拍摄点位、拍摄时间、拍摄者署名、`实地实拍`徽标，点击可放大）。
   - **未采集空状态**：明确显示 `现场实拍照片待采集（不使用网图冒充）`，同时完整展示已核实的 **南京南站「青年之家」首站服务中心**（政策导览、就业服务、智能行李寄存提示）卡片。
2. **已核验现场经验列表**：
   - 调用 `GET /api/v1/experiences?venue=yunmicheng`，仅渲染后端 `published_experience` 视图中的已审核经验。
   - 若当前匿名会话刚提交过新经验，在独立分区「我的提交回执」展示 `submission_id` 与 `待人工核验（未进入公开库）` 状态 (`data-testid="my-submissions"`)。
3. **贡献一条新现场经验表单**：
   - 地点选择 (`yunmicheng | nanjing_south | tianlongsi`) (`data-testid="exp-venue"`)
   - 观察日期 (`data-testid="exp-date"`)
   - 经验内容文本框（5–500字，明确提示请勿包含手机号/微信号/个人隐私）(`data-testid="exp-text"`)
   - 授权脱敏与公开审核勾选框 (`data-testid="exp-consent"`)
   - 提交按钮 (`data-testid="exp-submit"`) → 调用 `POST /api/v1/experiences/submit`：
     - HTTP 201：提示“已进入待核验队列，审核通过后才会公开”（公开列表中确认不出现该记录）；
     - HTTP 422 (`PII_DETECTED`)：红色提示“包含无法安全处理的联系方式，请删除后重试”，**绝不在错误提示中回显原始手机号/微信号**（覆盖 `UI14`）。

---

### 抽屉 ⑤：`证据详情抽屉` (`EvidenceDrawer.vue`) — 对应 Word 图 3-5

从页面 ② 或页面 ③ 任意一条断言/行动卡点击唤出，右侧滑出（480px 宽，移动端底部全屏抽屉）：
- **区 1：原文摘录与断言拆解**：展示 `quote`、`kind`、`subject`、数值与限定词。
- **区 2：四维独立裁定矩阵**：
  - 事实状态 (`fact`) + 个人适用 (`fit`) + 广告风险 (`ad`) + 最终灯色 (`light`)
  - 若涉及宁青驿站额度，专门渲染 **折算明细卡**（单次上限 / 全年上限 / 剩余申请次数 / 一类折算二类计算过程，覆盖 `UI03`）。
  - 若涉及面试补贴，同时渲染 **2024 原政策 + 2025-01-01 停止公告** 双时间线卡片（覆盖 `UI04`）。
- **区 3：官方依据原文链接**：按 `evidence` ID 从 `/api/v1/policies/nanjing` 的 `sources` 字典读取标题、发布日期、复核日期与官方 URL（外链新标签页打开；编辑建议明确标注“产品建议，非官方政策”）。
- **区 4：下一步推荐行动**：清晰展示后端 `verdict.action`。

---

## 五、云密城 5–8 张实拍素材采集规范与隐私红线

选手可利用参赛现场优势，15 分钟内完成采集并通过脚本录入 `scene` 表：
1. 云密城外部园区主标识；2. 周边公共道路与入口指示牌；3. 云密路北接驳站点标识；4. 园区公共出入口；5. 目标楼栋编号外观；6. 公开大厅签到指引牌；7. 天隆寺地铁站 3 号口方向实景；8. 园区内公共步行路径指引。

**隐私与合规红线（缺一不可，数据库 `CHECK` 强制约束 `rights_ok = 1 AND privacy_ok = 1`）**：
- 严禁拍摄或露出：可识别人脸、访客登记名单、个人工牌/身份证、门禁二维码、企业内部办公区与电脑屏幕。
- 若照片偶然拍到路人或车牌，发布前必须做高斯模糊打码。

---

## 六、120 秒路演脚本与 Word 4 章节交付映射

### Word 成果说明文档命名与结构
- **文件名**：`AI+生活服务-参赛选手名字-赴面南京AI异地面试助手.docx`（微信发送给赛事联络员 **叶嘉棋**）

| Word 章节 | 必含内容 | 截图 / 录屏对应编号 |
|---|---|---|
| **1. 项目介绍** | 异地求职/参赛非旅游痛点、南京官方数据依据、一核四翼思路、企业 HR/园区 B 端商业模式 | 架构概念图 |
| **2. 技术架构** | 整体分层图、LLM 提取+确定性核验双层架构、高德与隐私合规边界、SQLite STRICT/触发器安全设计、码道 6 节点覆盖表、66+14 自动化测试结果 | 系统架构图、pytest/Playwright 实测通过截图 |
| **3. 功能说明及截图** | 按 4 页面 + 证据抽屉逐步写出可复现操作路径 | **图 3-1** 需求录入；**图 3-2** 经验鉴别室；**图 3-3** 四维赴面卡；**图 3-4** 实景与待审闭环；**图 3-5** 证据抽屉与周一→周日重算对照 |
| **4. 录屏文件** | 完整码道开发录屏（6 个节点时间戳索引）+ 120 秒精剪功能演示（对应 `0-12s / 12-32s / 32-52s / 52-72s / 72-98s / 98-120s`） | 两个独立可播放视频文件，与图文逐帧一致 |
