# MVP 任务卡 · pet-health-radar

> ARCHITECTURE.md 第 4 节"MVP 落地路径"的细化版。按 4 周拆成可勾的 Todo。
> 每个 checkbox 右侧的 `→Cx` 标签指向 [ENGINEERING.md](ENGINEERING.md) 里对应的能力维度与选型。

---

## Wave 映射（读这一节再看下面的 checklist）

| Wave | 周 | 引入的库 | 对应 §能力 |
|---|---|---|---|
| 0 | W1 早 | httpx / tenacity / hishel / sqlmodel / pydantic-settings | C2, C3, C8 |
| 1 | W1 晚 | dlt / paperscraper / feedparser / huey | C1, C4 |
| 2 | W2 | instructor / anthropic / dedupe | C5, C3 |
| 3 | W3 | jinja2 / scipy | C7, C6, C9 |
| 4 | W4 | pytest / vcrpy / typer | C9, C10 |

完整选型理由与升级触发见 [ENGINEERING.md §3 Phased Adoption](ENGINEERING.md#3--phased-adoptionwhat-to-depend-on-and-when)。

---

## Week 1 · L0 采集骨架 + L1 语义 + L2 文献单路通

### 目标
本地库里躺着 2000+ 篇猫相关论文;给一句自然语言,能从**本地库**出 Top 20。

### 任务
- [ ] `references/veterinary_mesh.yaml` — 写出 20 条"自然语言→MeSH term"映射 · →C8
- [ ] `references/top_vet_journals.yaml` — 从 SOURCES.md 搬过来 + 补全 ISSN · →C8
- [ ] `references/feline_disease_priors.yaml` — 从 SOURCES.md 搬过来 · →C8
- [ ] `src/pet_health_radar/config.py` — pydantic-settings + `.env.example` · →C8
- [ ] `src/pet_health_radar/http_client.py` — httpx + tenacity + hishel 全局单例 · →C2
- [ ] `src/pet_health_radar/l0_ingest/store.py` — SQLModel 定义 `Paper` / `Repo` / `IngestState` · →C3
- [ ] `src/pet_health_radar/l0_ingest/sources/pubmed.py` — `@dlt.resource`,一次性灌 5 年猫论文 · →C1.P1
- [ ] `src/pet_health_radar/l0_ingest/sources/rss.py` — feedparser,订阅 arXiv + PubMed 搜索 RSS · →C1
- [ ] `src/pet_health_radar/l0_ingest/scheduler.py` — huey periodic_task 取代 `cron.sh` · →C4.P6
- [ ] `src/pet_health_radar/l1_intent/schema.py` — Pydantic `QuerySchema` + clarify 校验器 · →C5.P2
- [ ] `src/pet_health_radar/l1_intent/parser.py` — instructor + anthropic 结构化调用 · →C5
- [ ] `tests/fixtures/golden_queries.yaml` — 10 条 golden query · →C9
- [ ] `tests/fixtures/ground_truth/ckd.yaml` — 把 [examples/ground_truth_ckd.md](examples/ground_truth_ckd.md) §1-§3 转结构化 · →C9
- [ ] `src/pet_health_radar/l2_evidence/query.py` — 纯 SQL over 本地库(FTS5) · →C3
- [ ] `src/pet_health_radar/l2_evidence/merger.py` — DOI + title_norm 去重规则 · →C3.P5

### 验收
- 10 条 golden query,每条跑出的 Top 20 里,**人工标注的"相关"论文 Recall@20 ≥ 80%**
- 缓存命中第二次跑 < 1s

---

## Week 2 · L3 仓库发现 + paper↔repo 桥

### 目标
每篇论文如果有代码,都能关联到一个可信 GitHub repo,并抽出健康度字段。

### 任务
- [ ] `src/pet_health_radar/l0_ingest/sources/paperswithcode.py` — `@dlt.resource`,按 DOI/title 查 repo · →C1
- [ ] `src/pet_health_radar/l0_ingest/sources/arxiv.py` — `@dlt.resource` 走 paperscraper · →C1
- [ ] `src/pet_health_radar/l3_code/github_health.py` — augur 模式抽 stars / 90d 斜率 / commit / issue 响应 · →C1.P4
- [ ] `src/pet_health_radar/l0_ingest/sources/huggingface.py` — 按 tag 搜模型 + Space · →C1
- [ ] `src/pet_health_radar/l0_ingest/linker.py` — dedupe active learning 训 paper↔repo 合并规则 · →C3.P5
- [ ] paper↔repo 映射的 10 条回归用例(VCR cassette) · →C9.P8

### 验收
- 10 篇"明确有代码"的论文,repo 映射准确率 ≥ 90%
- repo 健康度字段抽取无空值

---

## Week 3 · L4 三线打分 + L5 报告模板

### 目标
跑通"猫 CKD"一条完整链路,输出一份 2-4 页方向简报。

### 任务
- [ ] `scoring/evidence_score.yaml` — 5 因子声明式权重(见 ARCHITECTURE §4.1) · →C6.P4
- [ ] `scoring/code_score.yaml` — 7 因子声明式权重(§4.2) · →C6.P4
- [ ] `scoring/product_score.yaml` — 7 因子 + `hard_penalties` 规则(§4.3) · →C6.P4
- [ ] `src/pet_health_radar/l4_rank/evaluator.py` — 60 行通用加权器,输出 `ScoreBreakdown` list · →C6
- [ ] `src/pet_health_radar/l4_rank/compose.py` — 三线合成(权重在 scoring/composite.yaml) · →C6
- [ ] `src/pet_health_radar/l5_report/templates/direction_brief.j2` — Jinja2 模板,6 段 · →C7
- [ ] `src/pet_health_radar/l5_report/citation_guard.py` — 每条 claim 必须绑 source_id,否则 raise · →C7.P3
- [ ] `src/pet_health_radar/l5_report/funnel.py` — Top-N → 报告

### 验收
- "猫 CKD" query 跑完,产出一份带标题、每段不空、原文链接齐全的 MD 简报
- product_score 的每个子项都可以点开看到打分依据

---

## Week 4 · 回归 + 三个真实 query 交付

### 目标
用三个有区分度的真实场景验收系统输出的"方向判断"能力。

### 任务
- [ ] `tests/conftest.py` — 全局 VCR,cassette 落到 `tests/fixtures/cassettes/` · →C9.P8
- [ ] `tests/test_e2e_ckd.py` — 对 `ground_truth/ckd.yaml` 跑 recall@20 + Spearman ρ · →C9
- [ ] `src/pet_health_radar/cli.py` — Typer app,`query` 子命令 + `--species/--depth/--format` · →C10
- [ ] `SKILL.md` — Claude Skill descriptor + 触发词 + 入口命令 · →C10
- [ ] 跑 Query 1: **"猫 CKD 家庭非侵入监测"** — 验手工 vs 自动结果差异
- [ ] 跑 Query 2: **"猫行为异常 摄像头 AI"** — 验 CV 方向
- [ ] 跑 Query 3: **"猫 肥胖 智能食碗"** — 验硬件已成熟方向
- [ ] 每份简报人工打分(Top3 相关性、证据等级准确性、产品化判断合理性)
- [ ] 写一份 `examples/cat_home_monitoring_overview.md`(赛题那个问题)

### 验收
- 三份简报的"Top 3 推荐"与一位真实兽医 + 一位硬件工程师的共识重合度 ≥ 2/3
- 赛题级总览简报(2-4 页)成稿

---

## 卡住怎么办

| 卡在 | 先做什么 |
|---|---|
| PubMed 检索 Recall 过低 | 先做关键词爆破搜,不走 MeSH,跟 Semantic Scholar 结果融合 |
| GitHub API 跑着跑着被限流 | 拿 GITHUB_TOKEN 换 auth,5000/h 够用;还不够上 ETag 缓存 |
| LLM 把 Query Schema 解析错 | 把 10 条 golden 的错例塞回 few-shot 里 |
| product_score 打分主观 | 暂时全部写死规则,不用 LLM,v2 再引入 LLM 加分项 |
| 方向太多挑不出 Top 3 | 先按 composite 排,然后在"前 8 名"里手工挑 form factor 多样的 3 个 |

---

## 不在 MVP 内的(别顺手做了)

- 多物种(只跑猫,狗/兔后面再说)
- 付费数据源(CAB、VIN、ScienceDirect)
- 实时订阅(arXiv daily digest 这种 cron 任务)
- 本地 embedding / 向量库(Semantic Scholar 已经够)
- Web UI(Skill 命令行够)
- 多语言(只支持中英)

**MVP 的 KPI 只有一个: 赛题那个问题,跑出一份能直接交付的 2-4 页简报**。
