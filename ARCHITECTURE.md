# 宠物健康检测文献查询系统 · 架构设计文档

> **版本**: v0.2 (补工程选型锚点)
> **日期**: 2026-04-23
> **定位**: 以"猫家庭健康监测"为第一落脚点的 **科研情报 + 开源发现 + Agent 编排平台**
> **Skill 名称(暂定)**: `pet-health-radar`
>
> **配套文档**:
> - [ENGINEERING.md](ENGINEERING.md) — 工程选型与代码骨架（"用什么做"）
> - [SOURCES.md](SOURCES.md) — 数据源矩阵与采集 Tier
> - [MVP_TASKS.md](MVP_TASKS.md) — 4 周落地节拍
> - [examples/ground_truth_ckd.md](examples/ground_truth_ckd.md) — 手工基准（考题）
>
> 本文档描述**意图**，不描述实现；技术选型调整只改 ENGINEERING.md，不回改这里。

---

## 0. 为什么做这件事

**一句话**: 把"顶级兽医文献 + GitHub/HuggingFace 生态 + 消费电子落地判断"压成一个可复用的 Skill,让任何一个宠物健康方向的调研,从 **3 天 → 30 分钟**。

**核心矛盾**:

| 现状 | 痛点 |
|---|---|
| PubMed/CAB 有海量猫健康论文 | 工程师读不动,兽医看不到代码 |
| GitHub 上有动物 CV/传感模型 | 脱离临床证据等级,容易选错方向 |
| 消费电子公司想做智能宠物硬件 | 不知道哪些方向是"学术成熟+用户愿意付费" |

**Skill 不是模型问题,是信息流问题**: 抓取 → 结构化 → 排序 → 判读。

---

## 1. 系统总览

```
┌────────────────────────────────────────────────────────────────┐
│                    用户自然语言 Query                           │
│         "猫 慢性肾病 家庭监测 非侵入式 2024年后"               │
└───────────────────────────┬────────────────────────────────────┘
                            │
            ┌───────────────▼──────────────┐
            │  L1  语义理解层 (Intent)     │  ← LLM 结构化
            └───────────────┬──────────────┘
                            │
            ┌───────────────▼──────────────┐
            │  L2  文献搜索层 (Evidence)   │  ← PubMed + Semantic
            │      顶级兽医期刊优先         │    Scholar + arXiv + CAB
            └───────────────┬──────────────┘
                            │
            ┌───────────────▼──────────────┐
            │  L3  仓库/模型发现层 (Tech)  │  ← GitHub API +
            │      论文→代码桥接            │    Papers with Code +
            └───────────────┬──────────────┘    HuggingFace
                            │
            ┌───────────────▼──────────────┐
            │  L4  质量评估层 (Rank)       │  ← 证据级别 + 仓库活跃度
            │      三条打分线并行           │    + 模型 benchmark
            └───────────────┬──────────────┘
                            │
            ┌───────────────▼──────────────┐
            │  L5  架构分解/产品化判断层    │  ← 技术路线 × 消费电子
            │      给出 "值不值得做"        │    落地障碍 × 产品形态
            └───────────────┬──────────────┘
                            │
                   📄 结构化报告输出
              (方向清单 / Top3 / 时间线)
```

**关键设计原则**:

1. **漏斗式,而非搜索式** — 每一层过滤掉 70% 噪声,最终只剩"高证据 + 有代码 + 能落地"的方向。
2. **证据级别优先于新颖度** — 顶级兽医期刊 > arXiv 预印本 > GitHub trending。避免"学术幻觉"。
3. **猫优先,其他物种可插拔** — MVP 只跑猫,但物种维度(种类、体重段、年龄段)是一等公民的 schema 字段,后期可扩犬、异宠。
4. **消费电子约束内建在 L5** — 价格带、功耗、佩戴难度、数据质量、长期可用性,这五条硬约束贯穿最终打分。
5. **采集 ≠ 检索** — L2/L3 是"检索层",下面还有一层 **L0 数据采集层**负责把数据持续灌进本地库。**查询时只打本地库**,不实时打外部 API。这一条是性能和成本的关键。

---

## 1.5 · L0 数据采集层(新增)

> 原架构里 L2/L3 直接打外部 API,实际跑起来会被限流、延迟高、同一 Query 重复花成本。正确做法是把采集和检索解耦:**一个慢慢灌,一个快速查**。

```
    ┌─────────────── 数据采集层(L0) ──────────────┐
    │                                               │
    │  🟢 MVP 必上:                                 │
    │   ├── API pull       (PubMed / GitHub / HF)  │
    │   ├── RSS feed       (arXiv / PubMed / 期刊)  │
    │   └── Paper↔Repo 桥  (Papers with Code 日抓) │
    │                                               │
    │  🟡 v2 差异化:                                │
    │   ├── GitHub Webhook (star/issue/push 实时)  │
    │   └── 爬虫 fallback  (Scholar / Merck Vet)   │
    │                                               │
    │  🔴 v3 高价值高成本:                          │
    │   ├── Chrome 插件    (用户行为,差异化杀手锏) │
    │   └── 搜索引擎自动化 (Google 爬)              │
    │                                               │
    └──────────────────┬────────────────────────────┘
                       │
                ┌──────▼──────┐
                │  本地库      │  SQLite (MVP) / Postgres (v2)
                │  papers/    │  + 轻量 embedding (sentence-
                │  repos/     │    transformers, 本地 CPU 够)
                │  events/    │
                └──────┬──────┘
                       │
          ┌────────────┴────────────┐
          │                         │
      L1→L5 检索/打分            趋势聚合
      (本文档 §2)               (新增看板)
```

### 三种采集方式的定位

| 方式 | 数据类型 | 实时性 | 工程成本 | MVP 取舍 |
|---|---|---|---|---|
| **API pull** | 显性数据(论文元数据、repo 元数据) | 低(每天一次) | 低 | ✅ **第一优先**,立刻做 |
| **RSS** | 新发论文流、新仓库流 | 中(小时级) | 极低(XML 解析) | ✅ **第二优先**,与 API 互补 |
| **Webhook** | 时间趋势信号(某 repo star 爆发) | 高(实时) | 中(需常驻服务 + 公网) | ⚠️ v2,MVP 跑不起常驻 |
| **爬虫** | API 没给的字段(Scholar 引用、Merck 共识) | 低 | 中高(反爬 + 维护) | ⚠️ v2,而且只爬无 API 的源 |
| **浏览器插件** | 用户行为(点击/停留/收藏) | 高 | 高(Chrome 上架 + 用户量) | ❌ v3,没用户时做它是空转 |
| **搜索引擎自动化** | 长尾补盲 | 低 | 极高(易被封) | ❌ v3 |

### 采集方式四层瀑布(决策树)

对每一个数据源,**从上往下试,能上层解决就绝不下层**:

```
Tier 1  RSS / Atom              ✅ 成本零,稳定性极高
Tier 2  原生官方 API             ✅ 免费配额够用
Tier 3  聚合 API (RapidAPI 类)   ⚠️ 兜底,给无 API 的 T3 站点用
Tier 4  Playwright 动态爬虫       🚨 最后手段,要有 selector 规则 + 合规审查
```

**我们六大源分层**: arXiv/PubMed/期刊 → T1;GitHub/HF/PWC/Semantic → T2。**全部在前两层解决,MVP 不碰 T3/T4**。

T3 启用时机: v2 想接 **Reddit r/AskVet / r/CatAdvice** 做用户需求反向验证(这些站点反爬强、无官方 API、但 RapidAPI 有人做了)。

T4 启用时机: v3 想接 **Merck Veterinary Manual**(兽医共识金标准,无 API)或 **FDA 宠物食品召回**(公开信息,无 API)。必须配套 `selectors.yaml` + 失败告警 + 合规审查。

详细源清单与优先级见 [SOURCES.md § 零 / 七 / 八](SOURCES.md)。

### 为什么 RSS 在 MVP 里重要

- arXiv/PubMed/大部分兽医期刊都有 **新文章 RSS feed**,订阅一次,每天增量。
- **RSS 不会被限流**,API 会。
- RSS 的 push 模型天然适合"新论文提醒",比轮询 API 便宜一个数量级。
- 实现成本 ≈ 200 行 Python + `feedparser`。

### 为什么 Chrome 插件是 v3(而不是 v1 的"差异化核心")

同意它是真正的护城河,但**没有种子用户就没有行为数据**。MVP 阶段:
- 没有用户 → 插件采集到的是空集 → 无法训练排序
- 插件开发成本 ≥ 整个 MVP 骨架 + Chrome Web Store 审核 + 用户安装引导
- **正确路径**: MVP 先把报告做到能打动种子用户 → 种子用户同意装插件 → 行为数据反哺排序 → 护城河成立

一个反向建议: MVP 阶段如果想采集用户行为,**在 Skill 内部埋点**就够了(记录用户对每份报告的"有用/没用"反馈),比 Chrome 插件轻 10 倍,且数据归属清晰。

### 为什么 MVP 不上 Kafka/Redis

MVP 数据量级估算:
- PubMed 猫相关新论文 ≈ **20-50 篇/天**
- arXiv AI×动物 ≈ **5-10 篇/天**
- GitHub 相关新 repo ≈ **2-5 个/天**

**合计每天 ≤ 100 条记录**。SQLite + 定时任务完全够用。上 Kafka 是杀鸡用牛刀,基础设施维护成本会吞掉产品迭代时间。

规则: **SQLite 顶到 10 万行再换 Postgres,百万行再考虑消息队列**。在此之前任何"为了扩展性"引入的中间件都是负债。

### L0 → L2/L3 的接口契约

```
L0 (本地库)
  papers/*.json   ← 每篇论文一个文件,DOI 为主键
  repos/*.json    ← 每个 repo 一个文件,owner/name 为主键
  events.sqlite   ← 时间序列(star 增长、commit 频率)

L2/L3 不再打外部 API,只读本地库。
本地库缺数据时才触发"按需抓取",抓完入库,再读。
```

这一条让 L2/L3 的代码变得极简: 只是一个带过滤的 SQL query。

---

## 2. 五层架构详述

### L1 · 语义理解层

**职责**: 把用户一句话,翻译成下游三个搜索引擎都能吃的**结构化 Query Schema**。

**输入**:
```
"帮我查猫的慢性肾病有没有什么家用的非侵入监测方向"
```

**输出 (Query Schema)**:
```yaml
species: [cat]                    # felis catus
domain: veterinary_health
condition:
  primary: chronic_kidney_disease
  mesh_terms: [CKD, renal insufficiency, feline]
monitoring_mode: [non_invasive, home_setting]
sensing_hint: null                # 让下游搜
time_window: [2020, 2026]
evidence_filter:
  min_level: observational_study
  exclude: [case_report]
product_constraint:
  price_tier: consumer            # <$500
  form_factor: [wearable, ambient, litterbox, bowl]
output_format: funnel_report
```

**实现**:
- LLM (Claude Opus 4.7) + Few-shot prompt
- Prompt 里硬编码一张 **兽医名词→MeSH/MeSH-Tree 映射表**(放在 `references/veterinary_mesh.yaml`)
- 用户没说的字段 → 显式标 `null`,下游自由检索;不要 LLM 瞎猜

**失败模式**: 用户说"我家猫好像瘦了" → LLM 必须追问而不是硬编译成 `weight_loss`。在 prompt 里加一条"模糊症状必须 clarify"。

---

### L2 · 文献搜索层

**职责**: 从**学术证据**层面,把 Query 变成一份加权的 Paper List。

**数据源矩阵**(按优先级 + 可爬性):

| 数据源 | 覆盖 | API | 成本 | 在本系统的角色 |
|---|---|---|---|---|
| **PubMed (E-utilities)** | 医学/兽医主力,80+ 兽医期刊 | ✅ 官方免费 | 0 | **L2 主引擎** |
| **Semantic Scholar API** | 语义检索 + citation graph + TLDR | ✅ 免费 100 req/5min | 0 | **语义补盲 + 引用图** |
| **arXiv** | AI × 动物(CV、行为识别) | ✅ 官方免费 | 0 | **最新 AI 方法** |
| **Papers with Code** | 论文 ↔ GitHub 强关联 | ✅ 开放 API | 0 | **L2 → L3 桥接核心** |
| **CAB Abstracts** | 兽医/动物/农业专库 | ⚠️ 付费 | ~$$$ | MVP 跳过,v2 再说 |
| **VIN** | 临床兽医黄金库 | ❌ 付费且无 API | 付费 | 只在 L5 人工复核时查 |
| **Merck Vet Manual** | 兽医百科(共识判断) | ⚠️ 爬虫 | 0 | L4 判"是否医学共识" |
| **Google Scholar** | 覆盖最广,引用数最准 | ❌ 无官方,靠 `scholarly` 包 | 0 | 引用数补全,备胎 |

**MVP 必接**: PubMed + Semantic Scholar + Papers with Code + arXiv。其余 v2 再加。

**检索策略**:
1. **并行 4 路**: 同一个 Query Schema 同时打到 4 个 API。
2. **Query 翻译表** (Query Schema → 各源 Query):
   - PubMed: `("Cats"[Mesh]) AND ("Kidney Diseases"[Mesh]) AND ("Monitoring, Physiologic"[Mesh]) AND ("2020"[PDAT] : "2026"[PDAT])`
   - Semantic Scholar: 自然语言 + filter `fieldsOfStudy=Veterinary`
   - arXiv: `cat:cs.CV AND abs:(feline OR cat) AND abs:monitoring`
3. **去重**: 用 DOI 优先,无 DOI 用 (title_normalized + first_author + year) 三元组。
4. **缓存**: 每个 Query Schema 的 hash → 24h 本地缓存,避免重复打 API。

**输出格式** (每篇论文):
```yaml
- doi: 10.xxxx/xxxx
  title: "..."
  year: 2024
  journal: "Journal of Veterinary Internal Medicine"
  journal_if: 2.9
  evidence_level: cohort_study
  citations: 12
  semantic_tldr: "..."           # 来自 Semantic Scholar
  has_code: true                 # 来自 Papers with Code
  code_url: "github.com/..."     # ← 直接喂给 L3
  mesh_terms: [...]
  raw_abstract: "..."
```

---

### L3 · 仓库/模型发现层

**职责**: 把"学术方向"落到**能跑起来的代码/模型/Demo**上。没代码的方向,打分直接砍半。

**数据源矩阵**:

| 数据源 | API | 在本系统的角色 |
|---|---|---|
| **GitHub REST + GraphQL API** | ✅ 5000 req/h (auth) | **仓库主引擎**(star、commit 频率、issue 响应、语言、license) |
| **Papers with Code** | ✅ | **论文→代码唯一可信映射**(L2 已接,这里复用) |
| **HuggingFace Hub API** | ✅ 免费 | 模型发现 + Space demo 可运行性 |
| **Trendshift** | ⚠️ 网页抓 | 趋势信号(star 增长 + 互动),仅作加分项 |
| **Replicate** | ✅ API | Demo 可运行性验证(一键跑) |
| **Civitai** | ✅ API | 生成模型,宠物场景基本用不上,MVP 跳 |

**MVP 必接**: GitHub API + Papers with Code + HuggingFace。Trendshift 放 v2。

**发现策略**(三路并行):

1. **Paper→Repo 路**: L2 里 `has_code=true` 的论文,直接取其 repo。最高权重。
2. **关键词搜 GitHub**:
   ```
   topic:feline OR topic:cat-health OR topic:veterinary
   language:python OR language:swift
   stars:>50
   pushed:>2023-01-01
   ```
3. **HuggingFace 模型搜**: 按 `tags=animal` + `pipeline_tag=image-classification / object-detection`。

**每个仓库抽取的字段**:
```yaml
repo: owner/name
stars: 320
stars_last_90d: 120         # 增长斜率,核心健康度指标
last_commit: 2026-03-10
open_issues: 8
closed_issues_90d: 15       # 响应活跃度
license: MIT
has_demo: true
has_pretrained: true
linked_paper_doi: "..."
species_coverage: [cat, dog] # 从 README/code 里 NER 出来
sensing_modality: [vision, IMU, PPG]
```

**反模式告警**:
- ⚠️ "10k stars 但两年没更新" → 退化学术 demo,慎推
- ⚠️ "有代码但无预训练权重 + 数据集私有" → 不可复现,不推
- ⚠️ "只有论文作者本人在提 commit" → bus factor = 1,v2 再考虑

---

### L4 · 质量评估层

**职责**: 三条独立打分线并行,最后加权合成一个 `composite_score`。**每一条分数都要可解释、可追溯、不黑箱**。

#### 4.1 论文质量分(Evidence Score, 0-10)

```
evidence_score =
    0.35 × journal_tier     ← JCR 分区/IF (顶级兽医期刊表见 references/)
  + 0.25 × evidence_level   ← 元分析>RCT>队列>病例>综述>观点
  + 0.20 × citation_density ← citations / year_since_pub, 取对数
  + 0.10 × recency          ← 近 3 年 +1,近 5 年 +0.5
  + 0.10 × mesh_match_score ← 与 Query Schema 的 MeSH 重合度
```

**顶级兽医期刊白名单**(直接锁 `journal_tier≥8`):
- Journal of Veterinary Internal Medicine
- Journal of the American Veterinary Medical Association (JAVMA)
- BMC Veterinary Research
- Veterinary Research
- Veterinary Journal
- American Journal of Veterinary Research

#### 4.2 仓库质量分(Code Score, 0-10)

```
code_score =
    0.25 × star_growth_90d        ← 斜率,不是绝对数
  + 0.20 × commit_freshness       ← 最近 90 天提交数
  + 0.15 × issue_response_rate    ← 关闭率 + 平均响应时长
  + 0.15 × has_pretrained         ← 有无权重(0/1)
  + 0.10 × has_demo               ← HF Space / Replicate / Colab
  + 0.10 × license_openness       ← MIT/Apache > GPL > 其他
  + 0.05 × contributor_diversity  ← 非作者贡献者数
```

#### 4.3 产品化可行性分(Product Score, 0-10) ← **本系统最大差异化**

这条分数是其他通用科研 Agent **没有**的,是 L5 判断的核心。

```
product_score =
    0.25 × sensing_maturity       ← 传感器是否已量产消费级?
  + 0.20 × bom_cost_fit           ← 估算 BOM 是否 <$80 (消费带硬约束)
  + 0.15 × power_envelope         ← 可否做到 >30 天电池 / 常插电
  + 0.15 × form_factor_fit        ← 佩戴 vs 环境 vs 水碗/猫砂盆
  + 0.10 × data_quality_sufficiency ← 家庭环境数据能否支撑算法
  + 0.10 × user_compliance        ← 用户是否愿意长期用?(猫配合度!)
  + 0.05 × regulatory_risk        ← 医疗器械监管风险,越低越好
```

**关键启发式规则**(硬性扣分):
- 需要抽血/取尿样 → `form_factor_fit = 0`(除非是猫砂盆内置)
- 需要剃毛/贴电极 → `user_compliance ≤ 3`(猫的抗议级别 > 狗)
- 传感器单片成本 >$30 → `bom_cost_fit ≤ 4`
- 需要 FDA/CE 医疗器械二类以上 → `regulatory_risk ≤ 3`

#### 4.4 合成分

```
composite = 0.40 × evidence + 0.25 × code + 0.35 × product
```

产品化权重故意拉高到 35%,因为系统最终是为"**值不值得做**"服务的,不是为 paper-chasing。

---

### L5 · 架构分解 / 产品化判断层

**职责**: 拿到 L4 的 Top-N 排序后,**按固定模板吐出一份 2-4 页的调研报告**,直接可交付。

**输出模板**(见 `templates/direction_brief.md`):

```markdown
# 方向名称:{direction}

## 1. 监测指标
- 核心指标:
- 辅助指标:

## 2. 对应的猫健康问题 / 疾病风险
- 主要关联疾病(附 ICD-10 或 VeNom 代码):
- 早期预警价值(提前 X 个月发现):

## 3. 当前主要技术路线
- 传感方式:
- 信号处理:
- 算法:(引用 Top 3 论文 + Top 1 repo)

## 4. 为什么有机会消费级化
- 传感器成熟度:
- 已有消费级类比产品(人用/犬用):
- 场景天然契合度:

## 5. 最大工程 / 产品化障碍
- 技术障碍:
- 用户障碍(以猫的配合度为中心):
- 商业障碍:

## 6. 建议关注时间线
- [ ] 现在可做
- [ ] 1-2 年窗口
- [ ] 3-5 年长线
```

**Top 3 推荐**: 必须跨"产品形态"多样化,**不允许三个都是穿戴式**。强制覆盖至少 2 种 form factor(例:穿戴 + 猫砂盆环境 + 水碗环境)。

**结论段**: 回到团队视角,"对于这样的团队,哪些方向最值得关注",要给出一句话强判断,**不允许两面话**。

---

## 3. 5 层之外:系统工程侧

### 3.1 代码结构(MVP)

> **完整骨架** + 每个文件对应的库选型见 [ENGINEERING.md §1](ENGINEERING.md#1--目录结构最终态不是-mvp-阉割态)。下面是简略版，保留意图层面的分层。

```
pet-health-radar/
├── SKILL.md                    # Skill 入口描述
├── ARCHITECTURE.md             # 本文档
├── ENGINEERING.md              # 工程选型（用什么库、代码骨架）
├── SOURCES.md                  # 数据源矩阵 + API 配额
├── src/
│   ├── l1_intent/
│   │   ├── parser.py           # LLM 调 Query Schema
│   │   └── mesh_mapper.py
│   ├── l2_evidence/
│   │   ├── pubmed.py
│   │   ├── semantic_scholar.py
│   │   ├── arxiv.py
│   │   ├── paperswithcode.py
│   │   └── merger.py           # DOI 去重
│   ├── l3_code/
│   │   ├── github.py
│   │   ├── huggingface.py
│   │   └── linker.py           # paper→repo 桥接
│   ├── l4_rank/
│   │   ├── evidence_score.py
│   │   ├── code_score.py
│   │   ├── product_score.py
│   │   └── compose.py
│   └── l5_report/
│       ├── funnel.py
│       └── templates/
├── references/
│   ├── veterinary_mesh.yaml
│   ├── top_vet_journals.yaml
│   └── feline_disease_priors.yaml  # 猫常见病先验表
├── cache/                       # Query hash → 结果
└── tests/
    └── fixtures/
        └── golden_query_ckd.yaml  # 端到端回归
```

### 3.2 Skill 调用约定

- 触发词: `/pet-health-radar <自然语言查询>`
- 可选参数:
  - `--species cat|dog|rabbit|...`(默认 cat)
  - `--depth fast|standard|deep`(fast=只跑 L2+L4,deep=全 5 层)
  - `--format funnel|brief|table`

### 3.3 失败与降级

| 故障 | 降级策略 |
|---|---|
| PubMed API 限流 | 退到本地缓存 + Semantic Scholar 单路 |
| GitHub API 配额耗尽 | 只用 Papers with Code 的 repo 映射 |
| LLM Query 解析失败 | 回落到关键词全文搜,并在报告里标 "⚠️ 低置信度" |
| 某方向代码全为空 | 保留方向但 code_score=0,在报告中说明"纯学术阶段" |

---

## 4. MVP 落地路径(4 周)

| 周次 | 产出 | 关键验收 |
|---|---|---|
| **Week 1** | L1 + L2 单测通 | 给定 10 个 golden query,PubMed 检出 Top 20 论文 Recall@20 ≥ 80% |
| **Week 2** | L3 + paper↔repo 桥 | 10 篇有代码的论文,repo 映射准确率 ≥ 90% |
| **Week 3** | L4 三线打分 + L5 模板 | 跑通 "猫 CKD" 完整链路,输出一份 2-4 页报告 |
| **Week 4** | 回归测试 + 3 个真实 query | 交付三份方向简报(CKD / 行为变化 / 肥胖) |

**第一个端到端 golden query 就用赛题里的**: "猫家庭健康监测,未来有希望落地为消费级产品的方向"。

---

## 5. 关键风险与对策

| 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|
| **学术幻觉**(LLM 瞎编论文) | 中 | 致命 | L2 全链路带 DOI,L5 输出**必须附原文链接**,未验证内容打 ⚠️ |
| **证据级别错判** | 中 | 高 | 期刊白名单 + evidence_level 规则化,不走 LLM 判断 |
| **仓库 star 灌水** | 低 | 中 | 只看 90 天 star 增长斜率,不看绝对数 |
| **猫数据稀缺**(比狗少) | 高 | 高 | 允许"人用传感器方向"作为类比补充,在报告中明确注明 |
| **产品化判断主观** | 高 | 高 | product_score 所有子项必须写出打分依据,可人工 override |
| **API 成本失控** | 低 | 中 | 24h Query 缓存 + 分层调用(浅层够用就不跑 deep) |

---

## 6. 为何是"猫"优先

1. **学术数据最密集**: PubMed 搜 `"cats"[MeSH]` 过去 5 年 ≈ 4 万篇,是异宠的百倍量级。
2. **消费电子最成熟**: 猫砂盆、智能水碗、摄像头这套生态已经有上市公司(PetLibro、Petkit)在推,BOM 成本曲线走完了。
3. **用户付费意愿高**: 北美/日本/中国一线城市,单只猫年均医疗支出已过千美元,家庭监测有明确 willingness-to-pay。
4. **疾病谱明确**: CKD / 甲亢 / 糖尿病 / 肥胖 / FLUTD 五大慢病占老年猫诊所就诊 70% 以上,方向天然聚焦。

**但物种维度是一等公民**: 所有 schema 字段保留 `species` 维度,系统后期可零成本扩犬、兔、鹦鹉等。**不做跨物种共用假设**(犬猫生理差异巨大)。

---

## 7. 与通用科研 Agent 的差异

| 维度 | 通用 Research Agent | **pet-health-radar** |
|---|---|---|
| 检索范围 | 全领域 | **兽医 + 动物医学工程**强垂直 |
| 质量打分 | 只看学术(citation) | **证据 + 代码 + 产品化**三线 |
| 输出形态 | 综述/摘要 | **可直接交付的方向简报 + Top3 决策** |
| 目标用户 | 研究员 | **兽医 × 硬件工程师 × 产品经理**三角 |
| 领域先验 | 无 | **顶级兽医期刊白名单 + 猫常见病先验表** |

**差异化护城河是 L4.3(产品化分) + L5 模板**,不是 L1 和 L2。

---

## 8. 下一步(本文档交付后立刻做的事)

1. 把 `references/top_vet_journals.yaml` 和 `references/feline_disease_priors.yaml` 写出来(半天)
2. 写 L1 parser + 10 个 golden query(一天)
3. PubMed E-utilities 接通,跑 "猫 CKD" 第一条链路(一天)
4. 用本架构文档本身的方法,**手工跑一遍** "猫家庭健康监测方向" 调研,产出一份示例交付稿放 `examples/`,用作未来自动化产出的对照基准

> 手工跑一遍这步不能跳过 — 没有 ground truth 对照,自动化产出只能自说自话。

---

**文档到此。欢迎 review。**
