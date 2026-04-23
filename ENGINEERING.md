# 工程设计文档 · pet-health-radar

> **定位**: [ARCHITECTURE.md](ARCHITECTURE.md) 说"做什么"，本文档说"**用什么做**"。
> **读者**: 第一位贡献者（包括未来的你自己）打开这个库，第一件事就是读这份文档。
> **日期**: 2026-04-23
> **原则**: 可维护性 > 可扩展性 > 可协作性。任何一个选型若三者之一为负，哪怕再流行也不用。

---

## 0 · TL;DR（一张桌子看完所有选型）

| # | 能力 | MVP 选型 | v2 扩展 | 替换掉的方案 |
|---|---|---|---|---|
| C1 | 多源采集 | `dlt` + `paperscraper` + `feedparser` | dagster-embedded-elt 包住 dlt | 手写 6 个 source.py |
| C2 | HTTP 韧性 | `httpx` + `tenacity` + `hishel`(缓存) | — | `requests` + 自造缓存 |
| C3 | 存储 + 去重 | `sqlmodel` + SQLite FTS5 + `dedupe` | + `sqlite-vec` | raw SQL + Pandas |
| C4 | 调度 | `huey` (SQLite backend) | `dagster` | `cron.sh` |
| C5 | LLM 结构化 | `instructor` + Pydantic | + `dspy` few-shot 自动优化 | `json.loads(response)` |
| C6 | 评分引擎 | **200 行自写** + YAML 权重表 | + UI override | 黑箱 ML ranker |
| C7 | 报告渲染 | `jinja2` + citation guard | + WeasyPrint→PDF | 纯 f-string 拼 |
| C8 | 配置 | `pydantic-settings` + YAML | + `hydra` override | argparse |
| C9 | 回归 | `pytest` + `vcrpy` + `scipy.stats` | + `ragas` | 联网 CI |
| C10 | Skill 表面 | `typer` CLI + Skill `SKILL.md` | + `fastmcp` | 裸 `__main__` |

**MVP 总包大小**: 13 个 direct dependency，全部 Python 3.11，**不含数据库服务、不含消息队列**。`uv pip install -e .` 一次到位。

---

## 1 · 目录结构（最终态，不是 MVP 阉割态）

```
pet-health-radar/
├── SKILL.md                    # Claude Skill 入口（C10）
├── ARCHITECTURE.md             # 五层漏斗（已有）
├── ENGINEERING.md              # 本文档
├── SOURCES.md                  # 数据源矩阵（已有）
├── MVP_TASKS.md                # 4 周节拍（已有）
│
├── pyproject.toml              # uv + ruff + mypy 全收口
├── .env.example                # API keys 清单（C8）
│
├── src/pet_health_radar/
│   ├── __init__.py
│   ├── config.py               # pydantic-settings（C8）
│   ├── cli.py                  # Typer app（C10）
│   ├── http_client.py          # httpx + tenacity + hishel（C2）
│   │
│   ├── l0_ingest/
│   │   ├── scheduler.py        # huey periodic tasks（C4）
│   │   ├── store.py            # SQLModel schema（C3）
│   │   ├── linker.py           # dedupe paper↔repo（C3.P5）
│   │   └── sources/
│   │       ├── pubmed.py       # @dlt.resource（C1.P1）
│   │       ├── arxiv.py        # @dlt.resource
│   │       ├── semantic_scholar.py
│   │       ├── paperswithcode.py
│   │       ├── github.py
│   │       ├── huggingface.py
│   │       └── rss.py          # feedparser 聚合（C1）
│   │
│   ├── l1_intent/
│   │   ├── schema.py           # Pydantic QuerySchema（C5.P2）
│   │   ├── parser.py           # instructor 调用
│   │   └── mesh_mapper.py      # 读 references/ + clarify 逻辑
│   │
│   ├── l2_evidence/
│   │   ├── query.py            # 纯 SQL over 本地库
│   │   ├── translate.py        # QuerySchema → 各源 query 字符串
│   │   └── merger.py           # DOI/title 去重
│   │
│   ├── l3_code/
│   │   ├── github_health.py    # augur 模式（P4）抽字段
│   │   ├── huggingface.py
│   │   └── linker.py           # paper↔repo 桥（P5）
│   │
│   ├── l4_rank/
│   │   ├── evaluator.py        # 通用加权器 ≈ 60 行（C6.P4）
│   │   ├── explain.py          # 每项子分数生成 reason
│   │   └── compose.py          # 三线 → composite
│   │
│   └── l5_report/
│       ├── funnel.py           # Top-N → Brief
│       ├── citation_guard.py   # P3：无 source_id 即 raise
│       └── templates/
│           └── direction_brief.j2
│
├── references/                 # 声明式领域先验（C8）
│   ├── veterinary_mesh.yaml
│   ├── top_vet_journals.yaml
│   └── feline_disease_priors.yaml
│
├── scoring/                    # 声明式评分权重（C6.P4）
│   ├── evidence_score.yaml
│   ├── code_score.yaml
│   └── product_score.yaml
│
├── scrapers/                   # Tier 4 爬虫（SOURCES.md §八）
│   ├── reddit_demand_signals.md   # 设计文档（已有）
│   └── selectors/
│       └── merck.yaml          # P7 selector-as-config
│
├── tests/
│   ├── conftest.py             # 全局 VCR（C9.P8）
│   ├── fixtures/
│   │   ├── cassettes/          # vcrpy YAML
│   │   ├── golden_queries.yaml
│   │   └── ground_truth/       # ← examples/ground_truth_ckd.md 的结构化副本
│   └── test_l*_*.py
│
├── examples/
│   ├── ground_truth_ckd.md     # 手工基准（已有，进 git 不再改）
│   └── cat_home_monitoring_overview.md  # MVP Week 4 产出
│
└── cache/                      # hishel HTTP 缓存 + huey SQLite
```

**关键设计决策**：
1. **`references/` 和 `scoring/` 是一等公民，不在 src/ 下**——强调"领域知识是数据，不是代码"。
2. **`sources/` 一个文件一个源**——扩 Reddit/Merck 不动其他文件，满足可扩展性。
3. **`tests/fixtures/ground_truth/` 和 `examples/ground_truth_*.md` 是一对**——手工文档是真人基准，fixture 是自动化对照，分别进不同目录不混淆。

---

## 2 · 十个能力 × 选型决策 × 代码模式

每一节按 **问题 → 选型 → 代码骨架 → 什么时候升级** 四段式。

---

### C1 · 多源数据采集抽象

**问题**: 6 个源 API 形状各异（PubMed XML、arXiv Atom、GitHub GraphQL、Semantic Scholar JSON、HF paginated、PWC），还要留口子给 RSS 和 v3 爬虫。手写 6 个 client 的典型下场：每次加字段都要改 5 处。

**选型**: **dlt** 做采集抽象 + **paperscraper** 提供 PubMed/arXiv/bioRxiv/medRxiv 现成客户端 + **feedparser** 做 RSS。

**为什么不是 Meltano/Airbyte**: Meltano 2024 被收购后社区转向 dlt；Airbyte 适合 600+ SaaS 连接器的公司场景，我们只有 6 个源，**ELT-as-library 比 ELT-as-platform 轻一个量级**。([dlt vs Meltano vs Airbyte 对比](https://www.leolytixco.com/blog/open-source-series-meltano-vs-airbyte-vs-dlt))

**代码骨架**（以 PubMed 为例）：
```python
# src/pet_health_radar/l0_ingest/sources/pubmed.py
import dlt
from paperscraper.pubmed import get_and_dump_pubmed_papers

@dlt.resource(
    write_disposition="merge",
    primary_key="doi",
    columns={"evidence_level": {"data_type": "text"}},
)
def pubmed_cat_papers(
    since: dlt.sources.incremental[str] = dlt.sources.incremental("published_at"),
):
    for paper in get_and_dump_pubmed_papers(query=_build_feline_query(since.last_value)):
        yield _normalize(paper)   # 归一化到 papers schema
```

**升级触发**: 当源数 > 15，或需要"paper → repo → commit → issue"多表血缘可视化时，用 [dagster-embedded-elt](https://dagster.io/blog/dagster-embedded-elt) 把现有 dlt resource 包进 Dagster job，**零改动**。

---

### C2 · HTTP 韧性层

**问题**: PubMed 3 req/s 无 key、GitHub 5000 req/h、Semantic Scholar 1 req/s 有 key。一个失控就整链路挂，且重复 query 吞配额。

**选型**:
- `httpx` — 同步/异步双栈、原生连接池
- `tenacity` — 指数退避重试（标准库都在抄它）
- `hishel` — httpx 原生 RFC 9111 响应缓存，disk-backed SQLite

**代码骨架**（一个文件收口全部客户端）:
```python
# src/pet_health_radar/http_client.py
import httpx, hishel
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

_CACHE_STORAGE = hishel.SQLiteStorage(ttl=86400)  # 24h 缓存

def client(name: str) -> httpx.Client:
    limits = {"pubmed": httpx.Limits(max_connections=3),
              "github": httpx.Limits(max_connections=10),
              ...}
    transport = hishel.CacheTransport(
        transport=httpx.HTTPTransport(retries=0),
        storage=_CACHE_STORAGE,
    )
    return httpx.Client(transport=transport, limits=limits[name], timeout=30)

@retry(stop=stop_after_attempt(5),
       wait=wait_exponential(multiplier=1, min=1, max=30),
       retry=retry_if_exception_type(httpx.HTTPStatusError))
def get_json(c, url, **kw):
    r = c.get(url, **kw); r.raise_for_status(); return r.json()
```

**为什么不是纯 `requests-cache`**: hishel 在 httpx 生态里更正统，且支持异步。v2 要用 async 采集时直接能用。

**升级触发**: 如果某个源 429 频繁，加 `stamina`（tenacity 的 async 继任者）+ leaky-bucket 令牌桶。

---

### C3 · 本地结构化存储 + 实体对齐

**问题**: 去重是 L2 merger 的核心能力（[ARCHITECTURE.md §2 L2 去重策略](ARCHITECTURE.md#l2--文献搜索层)），但 DOI 缺失的 arXiv preprint、老论文无 DOI、title 大小写空格差异这些场景，手写正则会永远追不完。

**选型**:
- `sqlmodel` — Pydantic + SQLAlchemy 共用一个类
- SQLite FTS5（内置）— 全文搜，无第三方依赖
- `sqlite-vec` — MVP 不上，但建表时预留 `embedding BLOB` 字段
- `dedupe` — active learning 训练去重规则

**Schema 骨架**:
```python
# src/pet_health_radar/l0_ingest/store.py
class Paper(SQLModel, table=True):
    doi: Optional[str] = Field(primary_key=True)   # 可空（老论文无 DOI）
    title: str
    title_norm: str = Field(index=True)             # 去空格小写，去重用
    first_author_surname: str = Field(index=True)
    year: int
    journal: str
    has_code: bool = False
    code_url: Optional[str] = None                   # ← L3 linker 填
    mesh_terms: List[str] = Field(sa_column=Column(JSON))
    embedding: Optional[bytes] = None                # v2 sqlite-vec 用
    # ... 其他字段

class Repo(SQLModel, table=True):
    full_name: str = Field(primary_key=True)        # owner/name
    linked_paper_doi: Optional[str] = Field(foreign_key="paper.doi")
    # ... P4 code_score 用的所有字段
```

**去重模式**:
```python
# 第一阶段（MVP）: 纯规则
def is_same_paper(a, b):
    if a.doi and a.doi == b.doi: return True
    return (a.title_norm == b.title_norm
            and a.first_author_surname == b.first_author_surname
            and abs(a.year - b.year) <= 1)

# 第二阶段（v2）: dedupe 训练
#   跑 30 条人工标注 → 生成 blocking 规则 → 合并候选对
```

**升级触发**: 当 papers 表 > 10 万行或查询 > 1s，切到 Postgres（schema 不用改，sqlmodel 自动翻译）。

---

### C4 · 调度 / 增量同步

**问题**: 五个源每天拉一次、RSS 每小时一次、paper↔repo 每周一次、embedding 后台刷新。多个 crontab 线各自分裂，状态管理易断。

**选型**: **huey + SQLite backend**。理由：
- 一个 Python 进程搞定 task queue + periodic + result storage
- SQLite 文件就是状态（断电重启可续）
- 对 MVP 每天 ≤ 100 条新数据，**Prefect/Dagster 都是过度设计**

**代码骨架**:
```python
# src/pet_health_radar/l0_ingest/scheduler.py
from huey import SqliteHuey
from huey.api import crontab

huey = SqliteHuey(filename="cache/scheduler.db")

@huey.periodic_task(crontab(hour="6", minute="0"))
def daily_api_pull():
    for src in [pubmed, arxiv, semantic_scholar, paperswithcode, github, huggingface]:
        src.pipeline.run()   # dlt resource 自带 incremental state

@huey.periodic_task(crontab(minute="*/30"))
def rss_poll():
    rss.poll_all()

@huey.periodic_task(crontab(hour="2", minute="0", day_of_week="0"))
def weekly_link_refresh():
    linker.rebuild()
```

运行: `huey_consumer pet_health_radar.l0_ingest.scheduler.huey`，一个进程，够了。

**升级触发**: 多机部署、需要 Web UI 看 run history → 升 Dagster，其中 huey task 直接包成 Dagster `@op`。

---

### C5 · LLM 结构化输出

**问题**: [ARCHITECTURE.md L1](ARCHITECTURE.md#l1--语义理解层) 的 QuerySchema 有十几个字段和枚举值，LLM 用 `json.loads` 吃响应每次都有三种死法：字段缺、值写成自然语言、markdown ``` 包起来。

**选型**: **instructor + Pydantic**。([Instructor](https://python.useinstructor.com/))
- 一个 Pydantic class 定义了 schema、约束、校验、clarify 逻辑
- 内建重试：LLM 吐错就把错误信息塞回 prompt 再跑
- 支持 Claude / OpenAI / Gemini 15+ 家，不锁供应商

**为什么不是 outlines**: outlines 走 FSM 约束 token（适合开源模型本地推理），但我们用 Claude API，约束只能在应用层；instructor 的重试-校验环更对口。([对比](https://simmering.dev/blog/structured_output/))

**代码骨架**:
```python
# src/pet_health_radar/l1_intent/schema.py
class ConditionSpec(BaseModel):
    primary: Literal["chronic_kidney_disease", "hyperthyroidism", "diabetes", ...] | None
    mesh_terms: List[str]
    is_vague: bool = False
    clarification_question: Optional[str] = None

    @model_validator(mode="after")
    def require_clarify_if_vague(self):
        if self.is_vague and not self.clarification_question:
            raise ValueError("Vague symptom must emit clarification_question")
        return self

# src/pet_health_radar/l1_intent/parser.py
import instructor, anthropic
client = instructor.from_anthropic(anthropic.Anthropic())

def parse(user_input: str) -> QuerySchema:
    return client.messages.create(
        model="claude-opus-4-7",
        response_model=QuerySchema,
        max_tokens=2000,
        messages=[{"role": "user", "content": PROMPT.format(q=user_input)}],
    )
```

**升级触发**: 当 golden_queries 增长到 50+ 条，用 [DSPy](https://github.com/stanfordnlp/dspy) 自动优化 few-shot 组合，取代手写 prompt。

---

### C6 · 可组合、可解释的评分引擎

**问题**: [ARCHITECTURE.md §4](ARCHITECTURE.md#l4--质量评估层) 有三条打分线，每条 5-7 个子因子，权重在文档里写死。改权重 = 改代码 = 无法 A/B。更危险的是：每个分数都要"可追溯"，否则兽医复核时没法 push back。

**选型**: **不用框架**。Pydantic + YAML + 60 行通用 evaluator。借鉴 [OSSInsight](https://ossinsight.io/) 和 [augur](https://github.com/chaoss/augur) 的 **metric-as-declaration** 模式。

**为什么不用 ML ranker**: 用户记忆明确"拒绝 ML/LLM 黑箱"。L4 的价值恰恰在于**可解释、可审计**，ML 模型解不了兽医 push back。

**YAML 骨架**:
```yaml
# scoring/product_score.yaml
version: 1
factors:
  - id: sensing_maturity
    weight: 0.25
    extractor: product.sensing_maturity
    explainer: |
      传感器是否已在消费电子上量产。量产 = 10，实验室原型 = 3，论文 only = 0。
  - id: bom_cost_fit
    weight: 0.20
    extractor: product.bom_cost_usd
    transform: "clip(1 - (x-80)/80, 0, 1) * 10"
    explainer: "BOM 硬约束 <$80。$80 = 10 分，$160+ = 0 分，线性扣。"
  # ... 其余 5 因子
hard_penalties:
  - when: "direction.requires_blood_draw"
    factor: form_factor_fit
    set_to: 0
    reason: "需要抽血 → 家用非侵入打 0 分"
```

**Evaluator 骨架**（整个 ~60 行）:
```python
# src/pet_health_radar/l4_rank/evaluator.py
class ScoreBreakdown(BaseModel):
    factor: str
    raw_value: float
    normalized: float   # 0-10
    weight: float
    contribution: float
    explanation: str    # ← 人类可读的理由
    source: str         # ← 数据来自哪条记录/哪个源

def evaluate(spec_path: Path, subject: dict) -> tuple[float, list[ScoreBreakdown]]:
    spec = yaml.safe_load(spec_path.read_text())
    breakdown = []
    for f in spec["factors"]:
        raw = _extract(f["extractor"], subject)
        norm = _transform(f.get("transform", "x"), raw)
        breakdown.append(ScoreBreakdown(
            factor=f["id"], raw_value=raw, normalized=norm,
            weight=f["weight"], contribution=norm*f["weight"],
            explanation=f["explainer"].format(**subject),
            source=subject.get("_source_ref", "unknown"),
        ))
    for p in spec.get("hard_penalties", []):
        _apply_penalty(breakdown, p, subject)
    return sum(b.contribution for b in breakdown), breakdown
```

**升级触发**: 当用户手工反馈积累 100+ 条方向打分，引入 **learning-to-rank** 对权重做校准（只校权重，子因子定义仍保留），可解释性不降。

---

### C7 · 模板化报告产出 + 引用追溯

**问题**: [ARCHITECTURE.md §5 风险表](ARCHITECTURE.md#5-关键风险与对策) 第一行 "学术幻觉（LLM 瞎编论文）" 是致命风险。MVP 报告由 LLM 生成时，每一句话都必须能回溯到数据库里的 DOI/URL，否则人工复核成本失控。

**选型**:
- **Jinja2** — 模板引擎
- **自写 `citation_guard.py`** — 借鉴 [paper-qa](https://github.com/Future-House/paper-qa) 的 citation-binding 模式

**模板骨架**:
```jinja2
{# src/pet_health_radar/l5_report/templates/direction_brief.j2 #}
## 3. 当前主要技术路线

{%- for approach in direction.approaches %}
- **{{ approach.title }}** ({{ cite(approach.top_paper_doi) }}):
  {{ approach.description }}
  代码参考: {{ repo_link(approach.top_repo) }}
{%- endfor %}
```

**Citation guard 模式**:
```python
# src/pet_health_radar/l5_report/citation_guard.py
class GuardedEnv(jinja2.Environment):
    def render_direction(self, direction: Direction) -> str:
        rendered = self.get_template("direction_brief.j2").render(
            direction=direction,
            cite=self._cite,
            repo_link=self._repo_link,
        )
        self._assert_all_refs_resolved(rendered)
        return rendered

    def _cite(self, doi: str) -> str:
        if doi not in self.known_dois:
            raise UnresolvedCitation(doi)    # ← 硬 fail，不 silently 通过
        return f"[{self.papers[doi].short_ref}]"
```

**升级触发**: 需要 PDF 产出时接 [WeasyPrint](https://github.com/Kozea/WeasyPrint)；需要多篇报告交叉引用时引入 [quarto](https://quarto.org/)。

---

### C8 · 声明式配置 + 领域先验

**问题**: MeSH 映射、期刊白名单、疾病先验三张表如果写在代码里，兽医顾问改一个 ISSN 都要 PR。API keys 散落 env var 容易漏。

**选型**:
- `pydantic-settings` — `.env` + env var 合并
- YAML + Pydantic schema — 领域先验表

**Settings 骨架**:
```python
# src/pet_health_radar/config.py
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    pubmed_api_key: Optional[str] = None
    github_token: str
    semantic_scholar_key: Optional[str] = None
    hf_token: Optional[str] = None
    anthropic_api_key: str

    sqlite_path: Path = Path("cache/radar.db")
    references_dir: Path = Path("references/")

    depth: Literal["fast", "standard", "deep"] = "standard"
```

**领域表骨架**（启动时 fail-fast 校验）:
```python
# src/pet_health_radar/l1_intent/mesh_mapper.py
class MeshEntry(BaseModel):
    natural: str                        # "慢性肾病"
    mesh: str                           # "Kidney Diseases"
    species: List[str]
    tree_numbers: List[str]

# 启动时加载并校验
entries: list[MeshEntry] = [
    MeshEntry(**e) for e in yaml.safe_load(Path("references/veterinary_mesh.yaml").read_text())
]
```

---

### C9 · Golden fixtures + 回归评估

**问题**: [examples/ground_truth_ckd.md](examples/ground_truth_ckd.md) §5 写了"这份文档不再改，自动化产出要跟它比对"——需要把手工基准转成机器可比的 YAML，并自动算 Recall / Spearman。

**选型**:
- `pytest` + `vcrpy` — API 录制-回放
- `scipy.stats.spearmanr` — [ground_truth_ckd.md §4.1](examples/ground_truth_ckd.md) 的直觉分 vs 深入排名一致性
- `ragas`（v2）— citation 对齐度量化

**Cassette 模式**:
```python
# tests/conftest.py
import vcr
my_vcr = vcr.VCR(
    cassette_library_dir="tests/fixtures/cassettes",
    record_mode="once",                   # 第一次录，之后回放
    filter_headers=["authorization", "api-key"],
    match_on=["method", "scheme", "host", "path", "query"],
)
```

**Ground truth 结构化**:
```yaml
# tests/fixtures/ground_truth/ckd.yaml
# ↑ 由 examples/ground_truth_ckd.md §1-§3 手工转译而来，手工文档仍是真人基准
query: "猫 慢性肾病 家庭监测 非侵入式 2020-2026"
candidate_pool:
  - id: litterbox_usg, form_factor: litterbox, sensing: [optical]
  - id: smart_bowl_water, form_factor: bowl, sensing: [weight]
  # ... 10 条
top3:
  - litterbox_usg
  - smart_bowl_water
  - camera_cv_behavior
rationale: "…"   # §3 一句话强判断
```

**回归测试**:
```python
def test_l2_recall_on_ckd():
    cand = pet_health_radar.run(load_gt("ckd").query).top_20
    assert recall_at_20(cand, load_gt("ckd").candidate_pool) >= 0.8

def test_l4_ranking_correlation():
    predicted = [d.composite for d in run("ckd").ranked]
    manual = load_gt("ckd").intuition_scores
    rho, _ = spearmanr(predicted, manual)
    assert rho >= 0.6   # MVP 门槛，v2 提高到 0.75
```

---

### C10 · Skill / CLI 交付表面

**问题**: 架构里 Skill 触发词 `/pet-health-radar <query>` + 可选参数 `--species --depth --format`。要 Claude Skill 和裸 CLI 两种都能跑。

**选型**: **Typer + Claude Skill descriptor**。Typer 基于 Pydantic 自动生成 help；Claude Skill 是一个 `SKILL.md` + 一段 Python 入口。

**CLI 骨架**:
```python
# src/pet_health_radar/cli.py
import typer
app = typer.Typer(name="pet-health-radar")

@app.command()
def query(
    question: str = typer.Argument(..., help="自然语言问题"),
    species: str = typer.Option("cat"),
    depth: str = typer.Option("standard"),
    format: str = typer.Option("funnel"),
):
    result = pipeline.run(question, species=species, depth=depth)
    renderer.emit(result, format)
```

**Skill descriptor**:
```markdown
<!-- SKILL.md -->
---
name: pet-health-radar
description: 宠物健康方向调研 — 文献、代码、产品化落地一次性检索
---

触发词: /pet-health-radar <自然语言查询>
入口: python -m pet_health_radar.cli query
```

**升级触发**: 需要被其他 Agent（例如一个产品经理 Agent）工具调用 → 套 [fastmcp](https://github.com/jlowin/fastmcp) 把 `query()` 暴露为 MCP tool。

---

## 3 · Phased Adoption（什么时候上什么库，分几波）

| 阶段 | 新增的依赖 | 理由 | 对应 MVP_TASKS |
|---|---|---|---|
| **Wave 0 · Week 1 早** | httpx / tenacity / hishel / sqlmodel / pydantic-settings / pyyaml | HTTP 和存储是所有层的底座 | Week 1 前两天 |
| **Wave 1 · Week 1 晚** | dlt / paperscraper / feedparser / huey | L0 采集骨架 | Week 1 三到五天 |
| **Wave 2 · Week 2** | instructor / anthropic / dedupe | L1 intent + paper↔repo 桥 | Week 2 |
| **Wave 3 · Week 3** | jinja2 / scipy | L4 打分 + L5 报告 | Week 3 |
| **Wave 4 · Week 4** | pytest / vcrpy / typer | 回归 + CLI 收口 | Week 4 |
| **v2** | dagster / sqlite-vec / sentence-transformers / praw | 扩展 L0 + Reddit 信号 + 向量检索 | — |
| **v3** | fastmcp / dspy / playwright | Agent 互操作 + few-shot 自优 + 爬虫降级 | — |

**总预算**: MVP 13 个 direct deps，v2 +5，v3 +3。**永不引入的库**: LangChain（对这个项目是过度抽象）、Celery（huey 够了）、Chroma/Qdrant（sqlite-vec 够了）。

---

## 4 · 跨层约定（Invariants）

写代码时必须记住的、跨层不成文规定。违反这些 invariant 的 PR 自动打回：

1. **L2/L3 永远只读本地库**，缺数据时只能**触发异步补抓**，不能在 query 路径上同步打外部 API（[ARCHITECTURE.md §1.5](ARCHITECTURE.md#15--l0-数据采集层新增)）。
2. **所有外部 HTTP 必须经过 `http_client.py`**，不允许直接 `requests.get()` / `httpx.get()`。
3. **LLM 输出必须过 Pydantic**，不允许 `json.loads(response)`。
4. **评分子因子必须产生 `ScoreBreakdown`**，不允许直接 return float。
5. **报告里每条 claim 必须带 `source_id`**，citation_guard 在渲染时检查。
6. **领域知识（MeSH / 期刊 / 疾病）不准进 src/**，只在 `references/*.yaml`。
7. **dlt resource 必须声明 `primary_key`**，否则 merge 写入会变 append。
8. **VCR cassette 进 git**，但 PR 里新增 cassette 要 reviewer 手动确认过敏感信息已脱敏。

---

## 5 · 可维护性 / 可扩展性 / 可协作性 的具体兑现

这份设计不是空喊口号，三个 -ility 各自对应具体机制：

### 可维护性
- **单一职责**: 一层一个子目录；一个数据源一个文件
- **声明式优先**: 领域先验、权重、selector 全部 YAML 外置
- **强类型边界**: Pydantic QuerySchema 是 L1↔L2 唯一接口，SQLModel 是 L0↔L2 唯一接口
- **编译期幻觉检测**: citation_guard 把学术幻觉从运行时 bug 变成模板渲染错误

### 可扩展性
- **多物种零成本**: `species` 是一等公民字段，犬/兔扩展只加 `references/canine_mesh.yaml`
- **多源零耦合**: dlt resource 独立，加 Reddit/Merck 只新增 `sources/reddit.py`，不动已有代码
- **打分权重热调**: 修 `scoring/*.yaml` 不用发版
- **调度系统可升级**: Huey → Dagster 可渐进，先迁移一条 pipeline 灰度

### 可协作性
- **兽医顾问可直接 PR**: `references/top_vet_journals.yaml` 加 ISSN 不用 Python 知识
- **Ground truth 不可篡改**: examples/ 进 git 后手工基准是考题，自动化是考卷，角色分离
- **VCR 让 CI 离线**: 新人克隆仓库即可跑全量测试，不等 API key 审批
- **SKILL.md + typer --help**: 新用户不看 README 也能知道怎么调

---

## 6 · 下一步：把本文档转成可执行 issue

建议 MVP 一开始就按 [MVP_TASKS.md](MVP_TASKS.md) 的 Week 1 checklist，把其中每个 checkbox 补一个**"用哪个库"**的注脚。我在 MVP_TASKS.md 里已经做了这个动作（见该文档新加的 "Wave 映射" 表）。

本文档和 [ARCHITECTURE.md](ARCHITECTURE.md) 的关系：
- ARCHITECTURE.md **不会**随技术选型调整而改（它描述意图）
- ENGINEERING.md **可以**随 Wave 推进而版本演进（它描述实现）

---

**文档到此。若有 reviewer 反对某个选型，请以"它在哪个 -ility 上比 MVP 选型更好"为论点，而不是"我更熟它"。**
