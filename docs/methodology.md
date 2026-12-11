# Methodology, Caliber, and Honesty Notes

This document records the measurement caliber, exclusions, architecture notes, and references behind the [profile README](../README.md) ([简体中文](./i18n/zh-CN/README.md)).

## Public Caliber and Guards

Every automatically updated figure on the profile uses the anonymous public caliber: the GitHub contributions page as rendered to a logged-out visitor, `is:public` search, and public REST endpoints. `GITHUB_TOKEN` supplies API quota only and never widens the scope; draft releases are excluded so local and CI runs agree.

The generator ([`scripts/build_profile_svgs.py`](../scripts/build_profile_svgs.py)) runs monthly via [GitHub Actions](../.github/workflows/refresh-profile-data.yml) and aborts without writing a single byte if any closure check fails: day tooltips must sum to the yearly total, hour/weekday/day/commit-type histograms must equal total authored commits, the current-year total must not decrease, and bilingual marker streams must remain identical.

## Definitions and Known Distortions

- **Source repository**: a non-fork repository with at least 10 authored commits (`MIN_SOURCE_COMMITS = 10`).
- **Stars**: `analysis_claude_code` mirrors CrazyBoyM / ShareAI-Lab's Claude Code source analysis (foundational commits belong to the upstream authors; my additions are reading notes). Most profile stars sit on that mirror rather than original repositories.
- **Square-root scale**: the yearly contribution chart uses a square-root scale so early low-volume years (such as 1 commit in 2016) remain visible alongside high-volume years; recent growth is visually understated rather than inflated.
- **Minimum bar floor and zero slots**: non-zero bars below `2.5px` render at `2.5px`; true zeros render as hollow slots below the axis so zero never looks taller than small non-zero values.
- **Language bytes**: GitHub's language API measures committed byte volume (including vendored or generated files), not engineering effort. The slope chart displays both the raw endpoint share and the share excluding `threefish-ai.github.io` (whose HTML bytes are static-site build output).
- **Private contributions**: private work (including day-job production systems) is intentionally omitted from automated profile charts because visitors cannot click through to verify private counts.
- **PR lifetime**: `negentropy` uses solo self-merged PRs as titled, revertible change units rather than human review gates; PR median lifetime measures change-unit size, not review speed.
- **Unsigned macOS build**: `give-me-a-break` releases are unsigned and un-notarized; the repository README provides the `xattr -dr` command explicitly.

## Repository Lifecycle and Doctrine

`negentropy-perceives` (433 commits) and `agentic-ai-cognizes` (945 commits) were both archived on `2026-05-18` after graduating into the [negentropy](https://github.com/ThreeFish-AI/negentropy) trunk (`perceives` service and `apps/cognizes`), eliminating cross-repository manual integration while preserving their commit totals in historical counts.

The engineering doctrine across these repositories lives in [agents.md](https://github.com/ThreeFish-AI/agents.md), structured in three tiers (`./sync.sh --link` symlinks it into local agent configs):

| Tier | Focus | Core Practices |
|---|---|---|
| 道 (Mindset) | First principles | Context-driven, minimal intervention, evidence-based, systemic integrity, knowledge crystallization, low-entropy expression |
| 法 (Strategy) | Architecture | Plan first, subagent concurrency, verification before done, reuse-driven, boundary management, orthogonal decomposition, SSOT |
| 术 (Tactics) | Execution | AI-pair pipeline, git/hooks/issue discipline, `uv` + `pnpm`, DB safety rails, Archify & plain-language norms |

Core testability seams across repositories follow the same pattern: injecting a virtual clock into `give-me-a-break`'s state machine, isolating `hyper-git`'s `engine/` with zero `vscode` imports (enabling 403 unit tests), persisting `coding-proxy` per-vendor circuit breakers in local SQLite-WAL, and keeping `negentropy`'s default path runnable locally with zero cloud credentials.

## Recompute Locally

```bash
for r in $(gh api users/ThreeFish-AI/repos --paginate --jq '.[]|select(.fork==false)|.name'); do gh api "/repos/ThreeFish-AI/$r/commits?author=ThreeFish-AI" --paginate --jq '.[].commit.message|split("\n")[0]'; done
```

## References

1. Yu Huan, *Weilüe* (魏略), "Biographies of Confucian Scholars," via Pei Songzhi's annotation to Chen Shou, *Records of the Three Kingdoms* (三国志), *Biography of Wang Lang*, 3rd c. CE.
2. E. Schrödinger, *What Is Life? The Physical Aspect of the Living Cell*. Cambridge, U.K.: Cambridge University Press, 1944.
3. S. Leroy, "Why is it so hard to do my work? The challenge of attention residue when switching between work tasks," *Organizational Behavior and Human Decision Processes*, vol. 109, no. 2, pp. 168–181, 2009.
4. T. Stubblebine, "Replace your to-do list with interstitial journaling to increase productivity," *Better Humans*, Sep. 2017. [Online]. Available: https://betterhumans.pub
5. B. J. Fogg, "Fogg Behavior Model — Prompts," Stanford Behavior Design Lab. [Online]. Available: https://behaviordesign.stanford.edu/
