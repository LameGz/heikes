# 赴面 · 南京后端 v4.2

在 `backend` 目录使用 Python 3.11 以上版本和支持 STRICT 表和 JSON 函数的 SQLite 3.37 以上版本。开发联调建议使用独立虚拟环境并按源码方式运行。

```sh
python -m pip install -e ".[test]"
python -m pytest -s
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

计划保存在单个进程的内存中。演示时使用单实例、单 worker，关闭热重载。服务重启后须重新核验，SQLite 中的待审回执、已审经验及规则快照会保留。浏览器访问本机 `/docs` 可查看 OpenAPI 模型。

## 配置

启动时按后端代码位置读取 `backend/.env` 中的供应商配置。支持 UTF-8、单行引号和注释，系统环境变量优先。不要提交密钥，日志中不要记录原帖、请求头、Webhook 地址或供应商返回内容。

| 环境变量 | 用途与默认值 |
| --- | --- |
| `FUMIAN_DB` | 默认使用 `backend/data/fumian.db`。设置为 `:memory:` 可做临时联调。 |
| `FUMIAN_RATE_LIMIT` | 每个来源地址每分钟请求上限，默认 300，预检请求除外。 |
| `LLM_API_BASE`、`LLM_API_KEY`、`LLM_MODEL` | 需同时配置。基础地址应含版本路径，客户端追加 `/chat/completions`。对话默认启用，旧版手动核验仍需显式允许远端提取。 |
| `AMAP_API_KEY` | 高德 Web 服务密钥。无密钥时保留本地接驳核验，并按开关使用 Open-Meteo。 |
| `FUMIAN_OPEN_METEO` | 默认为 `1`，启用软件谷 [Open-Meteo](https://open-meteo.com/en/docs) 14 天预报和 15 分钟内存缓存。单次限 6 秒，重试一次，两次合计限 10 秒。失败后用 wttr.in 南京实况，限 5 秒。关闭或两者失败时，有高德配置则查询高德日预报。 |
| `TINYFISH_API_BASE`、`TINYFISH_API_KEY` | 两项齐备时启用实时搜索。公司岗位和园区攻略并行，每路限 6 秒，成功结果脱敏后缓存 10 分钟。缺配置或两路失败时返回空列表。 |
| `XHS_MCP_URL`、`NOWCODER_MCP_URL` | 已运行并完成必要登录的 [小红书 MCP](https://github.com/xpzouying/xiaohongshu-mcp) 和 [牛客 MCP](https://github.com/DevEverything01/newcoder-mcp-server) 的 Streamable HTTP 端点。按需单独配置，各限 6 秒。 |
| `COMPANY_MCP_URL` | 选填。复用社区 MCP 客户端，支持 Streamable HTTP 的 JSON 与 SSE 回包，也支持以 `/sse` 结尾的传统 SSE 端点。仅有目标企业时发送企业名，限时 6 秒。 |
| `FUMIAN_OFFLINE` | 进程环境设为 `1` 时不加载 .env，关闭默认的模型、地图、天气、社区与企业提供方。显式 Webhook 推送独立处理，离线演示请选 `markdown_preview`。pytest 另行拦截真实外部 HTTP。 |

对话编排把掩码后的输入交给模型解析，摘要阶段发送关系摘要和核验结论对应的候选句，两次各限 10 秒。沿用 `LLM_MODEL` 配置，ModelVerse 可设为 `qwen3.8-flash`。模型只选候选句，输出无效时由本地组合。社区检索仅使用地点、活动、餐饮与住宿关键词。南京行程的粘贴内容和社区帖子只在本地核验。原有 `verify-and-build` 允许远端提取时只发送掩码后的帖子，每次最多 8 秒，结构错误最多重试一次。

## 前端联调

前缀为 `/api/v1`。Vite 可从 `http://localhost:5173` 或 `http://127.0.0.1:5173` 发起请求。跨端口请求使用 `credentials: "include"`，前后端保持相同主机名，或通过同源代理访问，避免浏览器拦截 SameSite=Lax 的 `fm_sid` Cookie。

| 请求 | 输入 | 成功响应 |
| --- | --- | --- |
| GET `/demo/fixture` | 无 | 首个夹具，含 `id, marker, source, allow_remote_extract, context, raw_post_text, expected_claims` |
| POST `/intent/orchestrate` | `user_message` 1–2000 字，可传 `episode_id`、`override_context`、`custom_post_text`（最多 4000 字）。`use_live_llm` 和 `auto_fetch_community` 均默认 true | `episode_id, clarification, intent, routing_trace, weather_snapshot, hotel_policy_advice, local_highlights, community_posts, combined_post_text, hybrid_summary, plan, kg_summary, company_intel, route_plan, web_intel, role_prep_brief, recalled_memories, graph_nodes` |
| POST `/memory/episodes` | 必填 `event_date`（YYYY-MM-DD），可选 `city, reusable_lesson, purpose, target_company, target_role, arrival_hub, estimated_budget` | HTTP 201，返回脱敏后的输入字段和 `episode_id, month_key, summary_note, created_at` |
| GET `/memory/timeline-summary` | `months` 为 1 至 12，默认 12，包含上海时间本月 | `total_visits, months_covered, monthly_recaps, top_preferences, overall_summary, next_month_advice` |
| POST `/route/plan` | `event_at, arrival_hub?, boarding_at?, destination?`。时间带时区，上车须早于活动，默认目的地 `yunmicheng` | 直接返回 `RoutePlan`，无额外包裹层，无外部调用，不修改计划版本 |
| POST `/plan/push` | `plan_ref, channel, webhook_url?`。预览选 `markdown_preview`，实际推送选 `feishu` 或 `wecom` 并给出对应官方机器人地址 | `delivered, channel, message, markdown_card, ics_content`。预览不发送，只有机器人明确成功才置 `delivered=true`。日历用 UTC 时间，保留 1 小时，按行程版本更新。 |
| POST `/experiences/rate` | `venue, target_type, target_id, vote, comment?, episode_id?, consent`。目标可选 post/shuttle/food/lodging，评判为 helpful 或 outdated_or_pitfall，评论最多 500 字，需明确同意 | HTTP 201，`rating_id, status="pending_review", message`。独立 STRICT 表，初次启动自动增量建表，未审不公开。 |
| POST `/plan/verify-and-build` | 必填 `context`，可选 `raw_post_text, source, allow_remote_extract` | 完整 `PlanResponse`，初始 `revision=1` |
| POST `/plan/recalculate` | `plan_ref, base_revision, context` | 完整 `PlanResponse`，版本加一，`llm_reused=true`、`extraction_invocations=0`、`refresh_required=["route","weather"]` |
| POST `/plan/enrich` | `plan_ref, revision, context, features`，功能列表含 `route`、`weather` 的任一项或两项 | 完整 `PlanResponse`，版本保持不变，未请求的功能标为 `not_requested` |
| GET `/policies/nanjing` | 可传 `?version=` | `version, checked_on, sources, calendars, rules` |
| GET `/venue/yunmicheng/scenes` | 无 | `scenes, scene_status, south_station` |
| POST `/experiences/submit` | `venue, observed_on, text, consent`。日期使用 YYYY-MM-DD，正文 5–500 个码点，`consent=true` | HTTP 201，`submission_id, status="pending_review", publicly_visible=false` |
| GET `/experiences` | 可选 `venue, limit, offset`，公开列表默认 20 条，最多 100 条 | `items` 只含已审记录，`my_submissions` 返回本会话最新 100 条回执 |
| GET `/health` | 无 | `status, api, database, ruleset_version, providers`。只读最近状态，不调用供应商。 |

对话中的 `plan` 和原有三个计划接口统一返回 `plan_ref, revision, ruleset_version, claims, verdicts, cards, providers, coverage, status, extraction_invocations, llm_reused, refresh_required`。

- 需要固定日期时可发送“一键示范”，或将夹具的 `context` 传入 `override_context`。一般行程按上海日期换算，缺失信息的暂定值见 `intent.assumptions`。重算把 `intent.context` 微调后随 `plan.plan_ref` 和 `plan.revision` 提交。
- `routing_trace` 记录各步实际耗时、来源与降级情况。天气、地图和社区并发，耗时不能直接相加。实时帖沿用协定的 `source_mode=xhs_mcp_live`，具体平台见 `platform`。示范帖为 `curated_snapshot`，不能当作真实用户评价。高亮请以 `combined_post_text` 为准。
- 自订酒店按自费预算提示，依据 [宁青驿站申请说明](https://www.nanjing.gov.cn/hdjl/hygq/202612/t20261210_6060919.html) 和 [面试补贴整合公告](https://rsj.nanjing.gov.cn/njsrlzyhshbzj/202412/t20241227_5043412.html) 区分政策过渡住宿与单位报销。入职后两项政策只提供来源指引，不推定个人资格。

- 点击演示后只选取核验接口声明的四个字段提交。原样提交夹具会因多出测试元数据而收到 422。
- `claims[i]` 与 `verdicts[i]` 一一对应，ID 从 `verdicts[i].claim_id` 读取。高亮按 Unicode 码点半开区间 `[start,end)` 切片，前端可用 `Array.from(text)`。多断言可共用同一片段。
- 初建与重算后按 `refresh_required` 异步增强，通常一次请求两个功能。传入当前版本的完整行程。只接收与当前计划和版本一致的响应。仅请求单项时，只合并对应功能的结果。内存中保留当前版本行动卡用于导出，重算时清除旧版本。
- `cards.interview_day.travel` 中的 `SHUTTLE_CANDIDATE` 和 `USE_REGULAR_TRANSIT` 互斥。高德仅查询受支持的明确地名，不会补全原帖缺少的起点。
- `coverage=partial` 表示仅覆盖识别到的说法。本地模式保守报告部分覆盖。未贴原文时返回空断言、`coverage=none` 和完整行动卡。
- 错误结构为 `{"error":{"code":"...","message":"...","fields":[],"retryable":false}}`。404 或 410 重新核验，409 同步最新行程与版本，429 稍后重试。单进程最多保存 1000 份计划，30 分钟从创建时算起。

## v4.2 多轮规划与城市范围

- 首次编排返回 `episode_id`，同一行程追问时回传该值，并在原始行程描述后追加所选 `clarification.options[i].append_text`。同会话原地更新，未传或编号不属于本会话时创建新记录。新行程应省略该字段。计划有效期内只回复公司或岗位也能沿用时间和住宿信息。
- `clarification` 为 `null` 或单个问题，含 `missing_slot, question, options`。依次确认外地服务范围、面试公司、岗位。每个选项含 `label, append_text, from_memory`。历史选项需由用户选用。面试缺公司或外地范围待确认时保存为 `draft`，缺岗位仍可形成 `planned`。草稿不参与召回或月度汇总。
- `intent.requested_city` 默认为南京。识别到外地目的地时 `intent.city_supported=false`，`context.city` 为中文城市名，`context.destination=null`。保留跨城记忆、目标城市面经搜索和岗位准备，跳过南京天气、交通、政策、园区企业档案与社区样本。行动卡提示 `CITY_UNSUPPORTED`，计划为部分覆盖，`refresh_required=[]`。外地不估算本地预算，数据库预算记 0。
- 外地的 `route_plan.destination` 为目标城市，`stations` 和 `legs` 为空，距离、半径、耗时和车费为 `null`，`shuttle_active=false`。请展示 `shuttle_status_label`，跳过线路绘制和南京独立路线重算。公司通用信息标记为 `general_guidance`。
- 评判仍进入待审队列。无个人信息和引流的有效评语同时记入本人行程并标记 `completed_feedback`。省略编号时关联本会话最近创建的行程，指定无效或他人编号时仅写待审记录。重新规划保留已提交的反馈。个人反馈不作为公共核验依据。

## 搜索、天气与长期记忆

- `intent.target_role` 为原话中识别出的方向，未识别为 `null`。活动类型支持 `interview`、`exam`、`hackathon`、`conference`。纯参会跳过企业和搜索分支，询问参会攻略时仅查园区指南。关闭 `auto_fetch_community` 会跳过自动社区取帖和 TinyFish。
- `graph_nodes` 按拓扑顺序列出实际执行的节点。安装 `.[graph]` 使用 LangGraph，否则沿用同一套节点和条件边进行异步执行。并行节点汇合后只生成一份计划、摘要和长期记录。旧版 `routing_trace` 步骤顺序保持不变。
- `web_intel` 为最多 8 条去重结果，每条含 `title, url, site_name, snippet, category, source`。类别为 `company_role` 或 `community_guide`，来源为 `tinyfish_live`。公司搜索链接追加至 `company_intel.sources` 并标明待核实。牛客、小红书的脱敏搜索摘要单独进入知识图谱和模型上下文，不拼接进原帖、不参与官方裁定。
- 天气首层为实况，`hourly` 为小时数据，`event` 为活动时刻。当前温度有效但没有活动时段预报时，保留 `status=ok` 和 `event=null`，穿搭卡提示临行复查。`source` 可为 `open_meteo`、`wttr`、`amap`、`none`。
- 搜索按域名、分类关键词和相关度过滤排序，摘要限 140 字。面试返回 `role_prep_brief`，其他活动返回 `null`。其中 `interview_format` 仅列出面经提及的内容，`source_count` 按实际使用的面经链接去重。没有匹配时来源数为 0，保留岗位和企业准备建议。
- 路由前读取本会话的公司、岗位和偏好。随后 `memory_recall` 召回最多 3 条相似记忆，排除当前编号、草稿、活动日期之后的记录和同日同公司的未反馈计划。同公司加 5 分，同岗位加 4 分，同活动加 3 分，同城加 2 分，跨城同类加 1 分。相关的亲历反馈再加 3 分。同分优先近期记录。每条记忆的 `episode_status` 区分计划和亲历反馈，`applied_adjustment` 说明本次调整。
- 召回的月份、城市、活动、公司、岗位、经验和偏好参与知识图谱与综合建议。启用远端模型时，摘要模型能看到这些信息和面经要点。会话号与历史记录标识留在本地。关闭 `use_live_llm` 时，本地仍会召回和生成建议。
- `visit_episode` 启动时自动补齐旧表列。除最多 140 字的 `reusable_lesson` 外，`knowledge_json` 保留准备方法、最多三条来源标题和链接、餐饮及住宿建议、本人反馈。未提交评语时 `user_feedback=null`。旧记录默认 `planned` 和空知识对象。
- 复盘按活动日期所在月份倒序，只统计窗口内有记录的月份。每项含 `month, visit_count, companies, roles, purposes, total_budget, highlight`。次数是规划和补录的条数，金额是预计预算合计。下月建议固定 3 条。更换或清除 `fm_sid` 后无法访问原会话记录。

## 南京行程的企业与路线契约

- `intent.target_company` 为用户提及的企业名，未识别时为 `null`。仅面试或有目标单位时，在 `hybrid_summary` 前加入 `company_intel` 步骤。企业查询与天气、地图和社区查询并发。
- `kg_summary` 只含 `node_count: int, edge_count: int, key_relations: string[]`。服务端保留本次计算所需的节点、边和摘要。模型可见政策依据、行程、企业与断言风险，不发送原帖、个人资格和计划标识。
- `company_intel` 始终为对象，含 `company_name, detected_from_query, industry, park_location, distance_to_yunmicheng_km, interview_focus, reputation_notes, gate_tips, source_mode, sources, disclaimer`。其中 `detected_from_query` 为布尔值，距离为数值或 `null`，准备建议及口碑核查项为字符串数组，来源为 `{title, url}[]`，其余均为字符串。来源仅覆盖公开资料，办公区不能代替面试地址。
- 已配置的 MCP 通过 `tools/list` 匹配 `get_company_intel`、`company_intel`、`get_company_info`、`get_company_profile` 或 `search_company`，仅向 `company_name`、`name`、`keyword` 或 `query` 之一传企业名。要求同名或已知别名的 `company_name, industry, park_location, sources`，距离可选。支持直接 JSON 对象或 `company_intel` 包裹，来源需为不含凭据、查询串或片段的公开网页。匹配成功为 `company_mcp_live`。未配置、查无可靠来源、超时或未提及公司时用 `curated_valley_directory`。未收录企业只给通用核查清单。

改期时可从新行程中取四个字段直接提交给 `POST /api/v1/route/plan`。

```json
{"arrival_hub":"南京南站","event_at":"2026-12-21T10:00:00+08:00","boarding_at":"2026-12-21T08:00:00+08:00","destination":"yunmicheng"}
```

`RoutePlan` 与编排的 `route_plan` 同型。地点优先取 `stations` 最后一项的 `exit_hint`，即[南京市雨花台区宁双路19号云密城](https://www.njyh.gov.cn/ywdt/wsgs/202510/t20251028_5677534.html)。出发前按邀请函确认楼栋。未给出或不支持的出发地只展示天隆寺至园区的市内示例。坐标供示意，距离、时间、票价、行程半径均为预算值，具体走法交给导航。缺失上车时间时按常规交通安排。[接驳公告](https://www.njyh.gov.cn/ywdt/gnzx/202603/t20260320_5809182.html)和规则库日历只判断是否可考虑接驳，不保证有车。

```ts
type RoutePlan = {
  origin_hub: string, destination: "软件谷 · 云密城",
  total_distance_km: number, service_radius_km: number, estimated_minutes: number, estimated_fare_cny: number,
  shuttle_active: boolean, shuttle_status_label: string, shuttle_window_hint: string, metro_line: string,
  stations: { id: string, name: string, kind: "hub"|"metro"|"transfer"|"shuttle_stop"|"destination",
              line: string, km_from_start: number, km_to_dest: number, lat: number, lng: number,
              exit_hint: string, note: string }[],
  legs: { from_name: string, to_name: string, mode: "metro"|"shuttle"|"walk",
          distance_km: number, duration_min: number, fare_cny: number }[]
}
```

## 只读 MCP

安装测试依赖已包含 MCP SDK。仅需要 MCP 时可用 `python -m pip install -e ".[mcp]"`。在客户端将命令设置为虚拟环境的 Python，参数传入项目中 `mcp/server.py` 的绝对路径，使用 stdio。OpenClaw 工作流见 [SKILL.md](../mcp/SKILL.md)。它读取发行包内的规则和本地提取器，不启动 HTTP 服务、不写数据库、不调用高德或远端模型。

## 验收

- `python -m pytest tests/unit` 复验原有模型、规则库、迁移与夹具。
- `python -m pytest -s tests/test_api.py -k E16` 使用含 9 条断言的演示帖，预热 5 次后连续重算 100 次，按升序取第 95 个样本。计时覆盖 ASGI 应用处理与响应序列化，不含客户端网络往返。
- `python -m pytest tests/test_mcp.py` 验证注入拒绝与独立 stdio 客户端调用。其他外部依赖使用自构离线模拟值，测试不读取真实供应商密钥。
