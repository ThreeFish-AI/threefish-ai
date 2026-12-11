<div align="center">

### <img src="https://github.com/ThreeFish-AI.png?size=96" width="32" align="middle" alt="Aurelius Huang 的个人头像。ID ThreeFish 由来：汉语里董遇的「三余」（sān yú）与「三鱼」几乎同音。" /> Aurelius Huang · 三余

**代码库与日子的熵减。**

<sub>白天做生产级 Agent 基础设施 · [English](../../../README.md) · [简体中文](./README.md) · [笔记](https://threefish-ai.github.io) · 截至 <!-- DATA:asof -->2026-12-11<!-- /DATA:asof --></sub>

> <sub>冬者岁之余，夜者日之余，阴雨者时之余（董遇 · 三世纪）</sub>

</div>

<p align="center">
  <!-- FIG:growth --><img src="https://raw.githubusercontent.com/ThreeFish-AI/threefish-ai/master/assets/growth.svg" width="420" alt="2016–2026 逐年贡献柱状图，平方根标度：1, 0, 0, 13, 129, 198, 675, 589, 1,181, 2,081, 11,264。2017、2018 为真实零值，画作基线下方的空槽。2023（589）低于 2022（675）。数据：GitHub。" /><!-- /FIG:growth -->
  <!-- FIG:punchcard --><img src="https://raw.githubusercontent.com/ThreeFish-AI/threefish-ai/master/assets/punchcard.svg" width="420" alt="开源提交按星期 × 小时的打卡图（共 4,091 条，Asia/Shanghai，列自 04:00 至 03:00，行自周一至周日，窗口 2024-06-22 至 2026-12-10）。格面积与提交数成正比，边长保留一位小数。周一至周日合计：639、491、548、430、508、801、674。最密格 Sunday 22:00，81 条。168 格中 31 格为真实零值，画作空心方框。周末合计 1,475 条，占 36.1%（平坦份额为 28.6%）。数据：GitHub。" /><!-- /FIG:punchcard -->
</p>
<p align="center">
  <!-- FIG:ground --><img src="https://raw.githubusercontent.com/ThreeFish-AI/threefish-ai/master/assets/ground.svg" width="420" alt="各源仓库提交量水平条形图（降序）：negentropy 2,248；coding-proxy 871；hyper-git 186；vibe-video 148；threefish-ai.github.io 117；guided-learn 112；rsi 79；give-me-a-break 77；vibe-stock 76；agents.md 48；stock-trading-agent 45；skills 25；review-once 19；preening-substrate 16；vibe-tts 13；threefish-ai 11。共 4,091 条提交、65 个 release、16 个源仓库；negentropy 占 54.9%。Release 分布：coding-proxy 36、hyper-git 14、give-me-a-break 13、negentropy 2。preening-substrate 已归档。" /><!-- /FIG:ground -->
  <!-- FIG:tongues --><img src="https://raw.githubusercontent.com/ThreeFish-AI/threefish-ai/master/assets/tongues.svg" width="420" alt="源仓库语言字节占比的斜率图，两种口径。左：GitHub 语言端点原样——HTML 73.8%，Python 16.3%，TypeScript 8.8%，Swift 0.5%，JavaScript 0.2%，CSS 0.1%。右：剔除 threefish-ai.github.io（其 HTML 字节是静态站构建产物而非手写源码）——HTML 44.8%，Python 34.5%，TypeScript 18.6%，Swift 1.0%，JavaScript 0.4%，C# 0.3%。HTML 在两种口径下均居首。字节数度量的是提交源码体积，不是作者归属或工作量，且含 vendored 文件。无计入字节的仓库：preening-substrate、rsi。数据：GitHub。" /><!-- /FIG:tongues -->
</p>

<div align="center">
<sub><!-- DATA:cur_year -->2026<!-- /DATA:cur_year -->：<!-- DATA:cur_total -->11,264<!-- /DATA:cur_total --> 次贡献 · PR 中位 <!-- DATA:neg_median -->7<!-- /DATA:neg_median --> 分钟 · <!-- DATA:conv_pct -->73.1%<!-- /DATA:conv_pct --> Conventional Commits · <!-- DATA:rel_total -->65<!-- /DATA:rel_total --> 个 release</sub>
</div>

---

### 核心项目

| 项目 | 定位 | 技术栈与规模 |
|---|---|---|
| [negentropy](https://github.com/ThreeFish-AI/negentropy) | 个人知识引擎（感知、记忆衰减、沙盒执行） | Python · Next.js · Google ADK · <!-- DATA:neg_commits -->2,248<!-- /DATA:neg_commits --> 提交 · <!-- DATA:neg_pr -->1,212<!-- /DATA:neg_pr --> PR |
| [coding-proxy](https://github.com/ThreeFish-AI/coding-proxy) | 编码 Agent 的 N 级故障转移与协议桥接 | Python · FastAPI · SQLite-WAL · <!-- DATA:rel_cp -->36<!-- /DATA:rel_cp --> 个 release |
| [hyper-git](https://github.com/ThreeFish-AI/hyper-git) | 将 IntelliJ 变更列表、提交 DAG 与合并带入 VS Code | TypeScript · 403 单测 · <!-- DATA:rel_hg -->14<!-- /DATA:rel_hg --> 个 release · [应用市场](https://marketplace.visualstudio.com/items?itemName=ThreeFish-AI.hyper-git-agentic-git) |
| [give-me-a-break](https://github.com/ThreeFish-AI/give-me-a-break) | 实时合成粉红噪声的菜单栏休息工具 | Swift (macOS) · C# · <!-- DATA:rel_gmab -->13<!-- /DATA:rel_gmab --> 个 release |
| [agents.md](https://github.com/ThreeFish-AI/agents.md) | 经 `./sync.sh --link` 软链的分层 Agent 规约 | Shell · Markdown · 三层规范 |

<sub>**技术栈：** Python 3.13 · TypeScript · Swift · FastAPI · Next.js 16 · Google ADK · PostgreSQL · SQLite-WAL · MCP · `uv` · `pnpm` · OTel / Langfuse</sub>

<sub>**上游与笔记：** 合入 <!-- DATA:ext_merged -->5<!-- /DATA:ext_merged -->/<!-- DATA:ext_prs -->6<!-- /DATA:ext_prs --> 个公开上游 PR（[langgenius/dify](https://github.com/langgenius/dify) ×<!-- DATA:ext_dify -->4<!-- /DATA:ext_dify -->、[next-ai-draw-io](https://github.com/DayuanJiang/next-ai-draw-io)） · [知识库](https://threefish-ai.github.io)（AI Infra · Agent 工程化 · 信息学）</sub>

---

<div align="center"><sub>公开口径指标每月自动刷新 · <a href="../../methodology.md">口径方法与诚实性说明</a> · <a href="https://threefish-ai.github.io">笔记</a> · <a href="https://threefish.blog.csdn.net/">CSDN</a></sub></div>
