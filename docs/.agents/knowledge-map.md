# Knowledge Map

本仓文档索引与跨文档编辑契约的唯一入口。

## 文档索引

| 文档 | 职责 |
|---|---|
| [`README.md`](../../README.md) | 英文 profile 主页（月度构建产物：4 FIG Bento 看板 + 14 DATA 标记） |
| [`docs/i18n/zh-CN/README.md`](../i18n/zh-CN/README.md) | 中文镜像主页（与英文版逐行结构镜像） |
| [`docs/methodology.md`](../methodology.md) | 公开口径定义、诚实性说明、三余/负熵归档史与参考文献 |
| [`docs/motion-constraints.md`](../motion-constraints.md) | SVG 动效/布局闸门的「为什么」层（闸门机械强制在 `scripts/build_profile_svgs.py`，冲突时以闸门为准） |
| [`docs/.agents/issue.md`](issue.md) | Issue 台账（头部索引 + 详情锚点） |

## 双语镜像编辑契约卡

改任一 README 前必读。两份文件是**逐行结构镜像**：marker 行号、结构骨架行号（标题/分割线/表格/居中容器）、总行数必须逐位一致；合法差异仅三类——正文语言、img `src` 绝对化（中文版仓库外渲染所需）、语言切换及说明文档相对路径。

1. **机器领地，永不手改**：`<!-- FIG:k -->…<!-- /FIG:k -->` 体（img/alt/src 每次刷新从零重建，手改必被覆盖）；`<!-- DATA:k -->值<!-- /DATA:k -->` 的值。生成器为 [`scripts/build_profile_svgs.py`](../../scripts/build_profile_svgs.py)。
2. **标记即契约**：key 必须 ∈ `FACT_KEYS`/`FIG_SPEC`；两文件 (kind,key) 有序流必须全等且非空（`audit_parity`）；增删/换序标记须两文件同步，且计数变化需同步 `tests/test_contract.py` 的 14/4 断言。
3. **含 marker 的行谨慎编辑**：值以外的行内文字可改，但 marker 本身与其相对顺序不可动；`DATA:cur_year`/`DATA:cur_total` 是月度刷新「当年数字不回退」守卫的状态源，永不删除。
4. **2×2 Bento 看板布局**：4 张图（`growth`、`punchcard`、`ground`、`tongues`）按固定顺序成两行双栏居中排布（`tests/test_readme_structure.py` 机器强制），无 `<details>` 折叠墙。
5. **编辑后验证**（仓库根，两命令即 PR CI lint job 全部门禁）：
   ```bash
   python3 -m unittest discover tests                  # 契约 + Golden Master + 双文件行级镜像 + 单调性状态源
   python3 scripts/build_profile_svgs.py --lint        # 零网络，marker 流与 assets 闭包审计
   ```
6. **散文重复收敛原则**：同一事实只在一个权威位置手写；机器供数（DATA/alt）的重复无漂移风险。
