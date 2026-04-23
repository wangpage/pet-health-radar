# 数据源矩阵 · pet-health-radar

> ARCHITECTURE.md 的配套文件。列出 MVP 全部数据源、API 情况、配额、接入优先级。

---

## 〇、采集方式四层瀑布(决策树)

> **原则**: 对每一个数据源,从上往下试,**能上层解决就绝不下层**。成本、稳定性、合规风险都逐层变差。

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│   Tier 1 · RSS / Atom                    ✅ 首选            │
│   ├─ 成本: 零                                                │
│   ├─ 稳定性: 极高(十年没变)                                  │
│   ├─ 合规: 完全合法                                          │
│   └─ 实时性: 分钟级                                          │
│                                                             │
│   Tier 2 · 原生 API (官方)               ✅ 次选            │
│   ├─ 成本: 免费(有配额)                                      │
│   ├─ 稳定性: 高                                              │
│   ├─ 合规: 完全合法                                          │
│   └─ 实时性: 按需                                            │
│                                                             │
│   Tier 3 · 聚合 API (RapidAPI / 数据中台) ⚠️ 兜底          │
│   ├─ 成本: 免费额度 + 付费扩展                                │
│   ├─ 稳定性: 中(看中间商死活)                                │
│   ├─ 合规: 合法(中间商已处理 TOS)                            │
│   └─ 实时性: 取决于中间商刷新频率                             │
│                                                             │
│   Tier 4 · Playwright 动态爬虫           🚨 最后手段        │
│   ├─ 成本: 中(机器 + 维护)                                   │
│   ├─ 稳定性: 低(页面一改就坏)                                │
│   ├─ 合规: 灰色(看 robots.txt + TOS)                        │
│   └─ 实时性: 按 cron                                         │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 判断规则

对每个数据源问三个问题:

| 问 | 答案走向 |
|---|---|
| Q1: 有 RSS / Atom feed 吗? | 有 → **Tier 1**,结束 |
| Q2: 有官方 API(有或无免费额度)吗? | 有且免费够用 → **Tier 2** |
| Q3: RapidAPI / Apify / ScrapingBee 上有人做了吗? | 有且免费额度够 → **Tier 3** |
| 都没有 | **Tier 4**,Playwright + cron + selector 文档化 |

### 我们六大源的分层

| 源 | Tier | 理由 |
|---|---|---|
| arXiv | **T1** | 官方 RSS feed,完美 |
| PubMed | **T1+T2** | PubMed 搜索可生成 RSS(增量) + E-utilities API(存量) |
| 期刊 ToC (JVIM/JAVMA etc.) | **T1** | Wiley/SAGE/BMC 都有 RSS |
| GitHub | **T2** | REST + GraphQL API,auth 后 5000 req/h 够用 |
| HuggingFace | **T2** | Hub API 免费 |
| Papers with Code | **T2** | 官方 API + 整个 dump 开源 |
| Semantic Scholar | **T2** | 免费 API,有 key 后 1 req/s |

**结论**: MVP 完全不需要进 T3/T4。T3/T4 是为 v2 扩边缘源准备的。

### 什么时候真的需要 T3(RapidAPI 类)

- 目标站点**无 RSS、无官方 API、反爬强**,但 RapidAPI 上有人做了(如 Reddit、ProductHunt、部分社交平台)
- 用例举例(我们的 v2+ 候选):
  - **Reddit** r/cats / r/AskVet / r/CatAdvice → 采集"宠物主人真实问题",用于 L5 **用户需求反向验证**
  - LinkedIn 公司页 → 跟踪宠物硬件创业公司动向(PetLibro、Petkit、Whisker)
  - 天猫/京东评论 → 国内消费级产品真实吐槽

**注意**: RapidAPI 上 arXiv / ProductHunt / GitHub 都有第三方包装,**不要用**。我们有更好的官方渠道。RapidAPI 只用来解决"官方不给 API 且爬虫风险高"的场景。

### 什么时候真的需要 T4(Playwright)

- 目标站点**无 RSS、无官方 API、无第三方包装**,但数据高价值
- 用例举例(我们的 v3 候选):
  - **Merck Veterinary Manual** — 没 API,但是"医学共识"的金标准。写 5-10 条 XPath rule,cron 每周跑
  - **VIN** — 付费墙,有兽医账号的话可以 Playwright 登录后爬(内部使用)
  - **FDA 宠物食品召回公告** — HTML 结构稳,没 API,定时爬
- 必须配套:
  - 明确的 `selectors.yaml`(每个字段的 CSS/XPath 规则)
  - 失败告警(selector 失效 = 页面改版)
  - 频率节制(尊重 robots.txt,不过 1 req/s)
  - 合规检查(看 TOS 是否明确禁止,禁止就不做)

---

## 一、学术文献源(L2 层)

| # | 来源 | URL | API | 认证 | 配额 | 覆盖 | MVP | 角色 |
|---|------|-----|-----|------|------|------|-----|------|
| 1 | **PubMed E-utilities** | eutils.ncbi.nlm.nih.gov | REST | 可选 API key | 3 req/s(无key),10 req/s(有key) | 医学/兽医主力,80+ 兽医期刊 | ✅ | **L2 主引擎** |
| 2 | **Semantic Scholar** | api.semanticscholar.org | REST | 可选 API key | 100 req/5min(无key),1 req/s(有key) | 全领域语义搜 + citation graph + TLDR | ✅ | 语义补盲 + 引用图 |
| 3 | **arXiv** | export.arxiv.org/api | Atom | 无 | 每 3s 一次 | AI × 动物(CV、行为识别) | ✅ | 最新 AI 方法 |
| 4 | **Papers with Code** | paperswithcode.com/api | REST | 无 | 宽松 | 论文 ↔ GitHub 强关联 | ✅ | **L2→L3 桥接核心** |
| 5 | **CAB Abstracts** | cabdirect.org | 需订阅 | 付费 | — | 兽医/动物/农业专库 | ❌ | v2 再接 |
| 6 | **VIN** | vin.com | 无 API | 付费 | — | 临床兽医黄金库 | ❌ | 人工复核用 |
| 7 | **Merck Vet Manual** | merckvetmanual.com | 爬虫 | 无 | 自控 | 兽医百科(共识判断) | ⚠️ | v2 — 用来判医学共识 |
| 8 | **Google Scholar** | scholar.google.com | 无官方 | scholarly 包 | 非常严格 | 覆盖最广,引用数最准 | ❌ | v2 备胎 |
| 9 | **ResearchGate** | researchgate.net | 无官方 | 爬虫 | 严格 | 全文 + 讨论 | ❌ | 长期不做 |
| 10 | **ScienceDirect** | sciencedirect.com | 付费 API | 机构 key | — | Elsevier 偏临床 | ❌ | 长期不做 |

**MVP 必接: 1、2、3、4**(全部免费 + 有 API)。

---

## 二、顶级兽医期刊白名单(L4 evidence_score 用)

这张表写到 `references/top_vet_journals.yaml`,用来给 `journal_tier` 打分。

| 期刊 | ISSN | 分区 | journal_tier |
|---|---|---|---|
| Journal of Veterinary Internal Medicine | 0891-6640 | Q1 | 9 |
| Journal of the American Veterinary Medical Association (JAVMA) | 0003-1488 | Q1 | 9 |
| BMC Veterinary Research | 1746-6148 | Q1 | 8 |
| Veterinary Research | 0928-4249 | Q1 | 9 |
| Veterinary Journal | 1090-0233 | Q1 | 8 |
| American Journal of Veterinary Research | 0002-9645 | Q2 | 7 |
| Journal of Feline Medicine and Surgery | 1098-612X | Q2 | 8 |
| Veterinary Record | 0042-4900 | Q2 | 7 |
| Preventive Veterinary Medicine | 0167-5877 | Q1 | 8 |

(其他期刊默认 journal_tier=5,不在白名单 ≠ 低质量,只是没有先验加分)

---

## 三、代码/模型源(L3 层)

| # | 来源 | API | 认证 | 配额 | MVP | 角色 |
|---|---|---|---|---|---|---|
| 1 | **GitHub REST + GraphQL** | ✅ | PAT | 5000 req/h(auth) | ✅ | **仓库主引擎** |
| 2 | **Papers with Code** | ✅ | 无 | 宽松 | ✅ | 论文→代码唯一可信映射 |
| 3 | **HuggingFace Hub** | ✅ | 可选 token | 免费 | ✅ | 模型发现 + Space demo 可运行性 |
| 4 | **Replicate** | ✅ | 需 token | 按调用付费 | ⚠️ | v2 — Demo 一键跑验证 |
| 5 | **Trendshift** | ⚠️ 网页 | 无 | 自控 | ❌ | v2 — 趋势加分项 |
| 6 | **Civitai** | ✅ | 无 | 宽松 | ❌ | 生成模型,宠物场景基本用不上 |

**MVP 必接: 1、2、3**。

---

## 四、猫常见疾病先验(L5 层)

写到 `references/feline_disease_priors.yaml`。用来给 Query 里的疾病做消费电子适配评估的先验。

| 疾病 | VeNom / ICD | 老年猫患病率 | 当前家用监测可行性 | 消费级已有产品 |
|---|---|---|---|---|
| 慢性肾病 (CKD) | VeNom: Chronic kidney disease | 30-40% | 中(尿/行为/饮水) | 智能水碗、猫砂盆 |
| 甲状腺功能亢进 | Hyperthyroidism | 10% | 低(目前靠血检) | 无 |
| 糖尿病 | Diabetes mellitus | 0.5-2% | 中(血糖、饮水、排尿) | CGM 人用改造 |
| 肥胖 | Obesity | 40-60% | 高(体重、进食) | 智能食碗 |
| 下泌尿道综合征 (FLUTD) | FLUTD | 1-3% | 高(猫砂盆行为) | Petkit、Whisker |
| 骨关节炎 | Osteoarthritis | 60%+ (>10岁) | 中(IMU、步态) | 项圈类 |
| 口腔疾病 | Dental disease | 70%+ | 低(需专业检查) | 无 |
| 心肌病 (HCM) | HCM | 15% | 低(需超声) | 无 |
| 胰腺炎 | Pancreatitis | 难估 | 低 | 无 |

---

## 五、API Key 清单(MVP 需要申请的)

| 服务 | 是否必需 | 申请链接 | 成本 |
|---|---|---|---|
| PubMed E-utilities API key | 推荐 | ncbi.nlm.nih.gov/account | 免费 |
| Semantic Scholar API key | 推荐 | semanticscholar.org/product/api | 免费 |
| GitHub Personal Access Token | 必需 | github.com/settings/tokens | 免费 |
| HuggingFace token | 可选 | huggingface.co/settings/tokens | 免费 |

**MVP 总预算: 0 元**。与用户全局记忆"零付费数据预算"的偏好一致。

---

## 六、RSS Feed 清单(L0 采集层第二优先)

> API pull 是"拉取存量",RSS 是"监听增量"。两者互补,MVP 必上。

### 论文 RSS

| 来源 | Feed URL | 更新频率 |
|---|---|---|
| PubMed 搜索订阅(猫疾病) | `https://pubmed.ncbi.nlm.nih.gov/rss/search/<query_hash>/` | 每日 |
| arXiv cs.CV 新论文 | `http://arxiv.org/rss/cs.CV` | 每日 |
| arXiv q-bio.QM 新论文 | `http://arxiv.org/rss/q-bio.QM` | 每日 |
| Journal of Feline Medicine and Surgery | SAGE Journals ToC feed | 月刊 |
| JVIM (J Vet Internal Med) | Wiley Online Library ToC feed | 月刊 |
| BMC Veterinary Research | BMC ToC feed | 持续 |

**PubMed RSS 创建法**: 在 PubMed 网页搜 "cats kidney disease monitoring" → 点 "Create RSS" → 拿到 feed URL,系统订阅即可。

### 代码 RSS / Atom

| 来源 | Feed | 用途 |
|---|---|---|
| GitHub `/repos/{owner}/{repo}/releases.atom` | 每个目标 repo 一条 | 新 release 通知 |
| GitHub Trending(非官方) | `https://github.com/trending.atom?since=daily` | 日趋势 |
| Hugging Face 模型更新 | 走 HF API `list_models(sort=lastModified)`,伪 RSS | 每日 pull |

### 实现建议

- 用 `feedparser` Python 包,一行搞定。
- 每个 feed 存一个 `last_seen_guid`,只入新条目到本地库。
- **不要订阅超过 30 个 feed**,否则噪声比 API pull 还大。

---

## 七、Tier 3 聚合 API 候选(v2 扩源清单)

> 仅当 T1/T2 无法覆盖时启用。免费额度大概能支撑种子期。

| 目标 | 推荐中间商 | 免费额度 | 用途 | 优先级 |
|---|---|---|---|---|
| Reddit(r/cats / r/AskVet / r/CatAdvice) | RapidAPI `reddit34` | 免费 500/月 | 用户真实问题 → L5 需求反验 | ⭐⭐⭐ |
| ProductHunt | RapidAPI 多家 | 免费 | 宠物硬件新品雷达 | ⭐ |
| Apify | apify.com | $5/月免费 | 各类网站通用爬虫 | ⭐⭐ |
| ScrapingBee | scrapingbee.com | 1000 req 免费 | 反爬穿透 | ⭐ |

**评分原则**:
- ⭐⭐⭐ = v2 值得立刻接
- ⭐⭐ = v2 按需接
- ⭐ = v3 以后再看

**接入模式**: 所有 T3 来源的响应**必须归一化成我们 L0 本地库的 schema**,不要直接塞原始 JSON — 否则数据源换了上层全崩。

---

## 八、Tier 4 Playwright 爬虫候选(v3 扩源清单)

> 只在前三层都失败时用。每个站点必须有 `selectors.yaml` 和失败告警。

| 目标 | 合规状态 | 预期成本 | 价值 | 优先级 |
|---|---|---|---|---|
| Merck Veterinary Manual | robots.txt 允许索引 | 低(HTML 稳) | 兽医共识判断(L4 用) | ⭐⭐⭐ |
| FDA 宠物食品召回 | 公开信息 | 低 | 安全事件预警 | ⭐⭐ |
| 国内宠物医院官网(瑞鹏/新瑞鹏) | 待确认 | 中 | 临床真实病例 | ⭐ |
| 天猫/京东宠物用品评论 | TOS 禁止商业爬取 | 高 | 消费者真实反馈 | ❌ 不碰 |
| VIN | 付费会员区 | — | 临床金标准 | ⭐(内部使用) |

**Playwright 工程规范**:
1. 每个爬虫一个 Python 文件,`scrapers/merck.py`
2. 配套一个 `scrapers/selectors/merck.yaml`,所有 CSS/XPath 写死
3. 运行时拉取 selectors,**不要硬编码在代码里**(改规则不用改代码)
4. 必须有 `last_successful_run` 日志 + 3 次连续失败告警
5. 尊重 robots.txt,使用 `robotexclusionrulesparser`
6. 全局 rate limit ≤ 1 req/s,遵守站点 `Crawl-delay`
7. User-Agent 不伪装,写明"pet-health-radar research crawler, contact: <email>"

---

## 九、已知坑位

1. **PubMed 的 MeSH term 有时滞**: 2024-2026 的新论文 MeSH 标注不全,要同时跑关键词全文搜做兜底。
2. **arXiv 没有严格的兽医分类**: 要用 `cs.CV AND abs:feline` 这种方式过滤,召回会漏,接受。
3. **GitHub topic 覆盖率低**: 很多兽医相关 repo 不打 topic,要同时搜 README 关键词。
4. **Semantic Scholar TLDR 偶尔为 None**: 要有回落到 abstract 前 200 字的逻辑。
5. **Papers with Code 的 repo 链接可能失效**: 接入时必须 HEAD 检测 repo 存在性,标 `repo_alive=bool`。
