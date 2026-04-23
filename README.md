# pet-health-radar

> 猫家庭健康监测方向调研 Skill · 五层漏斗科研情报平台

## 文档导航

| 文档 | 角色 |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 意图层 — 五层漏斗设计、数据流、风险 |
| [ENGINEERING.md](ENGINEERING.md) | 实现层 — 选型、目录、代码模式、Phased Adoption |
| [SOURCES.md](SOURCES.md) | 数据源矩阵 + 采集 Tier |
| [MVP_TASKS.md](MVP_TASKS.md) | 4 周落地节拍 |
| [examples/ground_truth_ckd.md](examples/ground_truth_ckd.md) | 手工基准（进 git 不再改） |
| [scrapers/reddit_demand_signals.md](scrapers/reddit_demand_signals.md) | v2 Reddit 采集设计 |

## 快速开始

```bash
# 1. 安装 uv（如未装）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. 同步依赖（首次会自动下 Python 3.11）
uv sync

# 3. 复制 API key 模板
cp .env.example .env && $EDITOR .env

# 4. 跑测试
uv run pytest

# 5. 查询
uv run pet-health-radar query "猫 慢性肾病 家庭监测 非侵入式"
```

## 项目布局

见 [ENGINEERING.md §1 目录结构](ENGINEERING.md#1--目录结构最终态不是-mvp-阉割态)。

关键原则：
- **领域知识是数据**：`references/*.yaml` + `scoring/*.yaml`，不入 src/
- **数据源一文件一个**：`src/pet_health_radar/l0_ingest/sources/*.py`
- **ground truth 是考题**：`examples/*.md` 进 git 后不再改

## 贡献规范

PR 进 main 前需满足的跨层 invariant 见 [ENGINEERING.md §4](ENGINEERING.md#4--跨层约定invariants)。摘要：

1. 外部 HTTP 必须过 `http_client.py`
2. LLM 输出必须过 Pydantic
3. 评分子因子必须产生 `ScoreBreakdown`
4. 报告引用必须带 `source_id`
5. 领域知识不入 src/

## License

MIT
