# heikes — 赴面 · 南京（FuMian-NJ）

> 中国（南京）软件谷 · 2026 首届南京人才周 48 小时黑客松（AI + 生活服务赛道）

专为异地来南京软件谷（云密城）参加**面试 / 考试 / 参赛 / 会议**的外地青年打造的**长记忆多智能体事件排查与社区经验核验工作台**。

## 核心能力

- **长记忆主动召回与跨月复盘**：SQLite 持久化保存过往跨月/跨城赴面经历与分权重偏好（每日 `×0.97` 遗忘衰减、Top-K 召回），下次面对不完备短句时主动召回相似历史经验注入本次编排，并生成多月阶段总结与下月行动建议。
- **LangGraph 风格多节点条件路由**：11 节点有向工作流（意图识别 → 长记忆召回 → 天气 / 南京官方政策 / 地铁公里数 / 企业背调 / TinyFish 全网搜索 / 社区核验并行扇出 → 后端知识图谱融合 → 综合建议 → 沉淀新记忆）。
- **TinyFish 实时搜索 × 小红书/牛客协同**：自动清洗噪声与乱码，提纯目标公司与岗位的面试流程、准备方法与高频避坑点，并对照南京官方政策白名单逐句核验红黄绿灯。
- **防掉线天气与南京地铁公里数路线**：Open-Meteo 14 天预报 + 15 分钟缓存 + `wttr.in` 兜底；交互式南京地铁 1 号线与软件谷免费接驳站点图（零 LLM 即时重算）。
- **赴面花销预算单 & 随身伴游问答**：一键对比宁青驿站免费住与自订酒店省钱额、行内改价；左下角上下文伴随 AI 问答秒回细节；支持 PNG 长图、`.ics` 日历及飞书/企微群机器人推送。

## 本地快速运行

### 1. 后端（FastAPI + Python 3.11+）

从仓库根目录进入 `backend/`。首次运行时复制模板，已有 `.env` 请跳过复制。Windows PowerShell 的复制命令是 `Copy-Item .env.example .env`。

```bash
cd backend
cp .env.example .env   # 按需填写模型、搜索等服务配置，勿提交 .env
python -m pip install -e ".[test]"
python -m pytest -q    # 450 条测试
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

`FUMIAN_DB`、`FUMIAN_RATE_LIMIT`、`FUMIAN_OFFLINE` 均为可选项，仅从进程环境读取。如需调整，请在启动前设置。详见[后端配置](backend/README.md#配置)。

### 2. 前端（Vue 3 + TypeScript + Vite + Tailwind CSS v4）

```bash
cd frontend
npm install
npm run dev            # http://127.0.0.1:5173
npm run test:e2e       # 离线 E2E，自动拉起 dev 服务，用固定夹具拦截 /api/v1，无需后端
```

E2E 优先使用 Playwright 自带 Chromium（`npx playwright install chromium`）；未安装时在 Windows 上自动回退到系统 Edge。
