# Pet Health Radar · 宠物健康方向调研平台

> **给产品团队的一句话**：输入"我们关注猫家庭健康监测方向，希望找到能落地为消费级产品的监测方向"，产出一份 2–4 页的研究报告，直接用于团队决策。

基于 PubMed / Semantic Scholar / arXiv / GitHub 的多源生物医学检索管线，把学术文献、开源工程、疾病先验、传感器 profile 合成为**Top 3 推荐方向 + 硬件栈 + AI 模型 + GitHub 工程参考**。

---

## 它解决什么问题

做宠物健康硬件 / 智能家居 / AI-for-Vet 方向调研时，团队常见的痛点：

- PubMed 关键词怎么拼、每个 MeSH 词条在讲什么，非医学背景的工程师搞不清
- 看了 20 篇论文不知道哪些方向真的能落地为消费电子
- "这个传感器成熟度怎么样？"、"哪些 GitHub 开源实现可以抄？" —— 散落在各处
- 做出来的 PPT 只是评分仪表盘，没有叙事，不能直接发给 CEO / 投资人

**这个平台的产出**是一份回答 5 个问题的**结构化报告**：

1. 哪些监测方向最值得关注  
2. 这些方向对应哪些健康问题 / 疾病风险  
3. 学术界当前采用什么技术路线 / sensing 方法  
4. 为什么这些方向有希望进入消费电子  
5. 最大的落地障碍是什么  

外加每个 Top 方向对应的**硬件载体（传感器/MCU/连接/供电）+ AI 模型 + GitHub 工程参考仓库**。

---

## 界面速览

网页上输入需求 → 系统按 6 层管线处理 → 默认展示**📄 研究报告视图**（也可切到 🔧 管道详情视图审计）。

```
┌─────────────────────────────────────────────────────────────┐
│  Pet Health Radar                     PubMed 500篇 · GitHub │
├─────────────────────────────────────────────────────────────┤
│  [输入区]  选择物种  🐱 猫 · 🐶 犬 · 🐰 兔 · 🐦 鸟 · ...    │
│            描述问题  [我们关注猫家庭健康监测方向...]          │
│            检索深度  ⚡快速  🔍标准  🔬深度                   │
│                         [🔍 开始调研]                        │
├─────────────────────────────────────────────────────────────┤
│  📄 研究报告  |  🔧 管道详情       [⬇ .md] [📋 复制]        │
├─────────────────────────────────────────────────────────────┤
│  # 研究报告：猫家庭健康监测方向调研                          │
│                                                              │
│  ## 1. 研究方法                                              │
│     1.1 查询解析 · 1.2 数据源 · 1.3 MeSH 词条表             │
│     1.4 检索策略拆解（每个 Boolean 子句 + 自然语言说明）    │
│     1.5 筛选条件 · 1.6 本地库统计 · 1.7 命中的 20 篇文献    │
│                                                              │
│  ## 2. 候选方向（5-10 个，统一六字段结构）                   │
│                                                              │
│  ## 3. 🥇🥈🥉 Top 3 推荐方向                                 │
│     · 排序理由（composite 分自然语言拆解）                  │
│     · 产品形态（对标消费级产品 + BOM 估算）                 │
│     · 与项目协同点 + 建议时间线                              │
│                                                              │
│  ## 4. 结论                                                  │
│                                                              │
│  ## 附录 A：Top 3 技术参考                                   │
│     硬件栈 / AI 模型 / GitHub 工程实现                       │
└─────────────────────────────────────────────────────────────┘
```

---

## 架构

6 层流水线，每层一个目录，单一职责：

| 层 | 目录 | 职责 |
|---|---|---|
| **L0 ingest** | `l0_ingest/` | PubMed / Semantic Scholar / GitHub / arXiv 抓取入库（SQLite） |
| **L1 intent** | `l1_intent/` | 中文/英文 query → 物种 + 疾病 + MeSH + 监测模式 + 时间窗 |
| **L2 evidence** | `l2_evidence/` | 本地库 Boolean + ilike 检索 + 去重 + Tier 排序 |
| **L3 code** | `l3_code/` | 关联 GitHub 仓库发现 + 健康度指标（stars / commits / close rate） |
| **L4 rank** | `l4_rank/` | 三维评分：Evidence 35% + Code 25% + Product 40% → composite |
| **L5 direction** | `l5_report/` | 疾病先验 × form factor profiles → 候选方向生成 |
| **L6 report** | `l6_report/` | 合成研究报告（methodology / candidates / top3 / conclusion / tech_stack） |

领域知识在 `references/*.yaml`（6 个物种的疾病先验 + 顶级期刊 + MeSH 归一化），评分权重在 `scoring/*.yaml`，**不与 src 代码耦合**。

---

## 快速开始

### 1. 安装 uv 和依赖

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

cd pet-health-radar
uv sync                    # 首次会自动装 Python 3.13
```

### 2. 配置 API key

```bash
cp .env.example .env
# 编辑 .env，填入:
#   PUBMED_API_KEY=...    (https://www.ncbi.nlm.nih.gov/account/ 免费申请)
#   GITHUB_TOKEN=...      (github.com/settings/tokens，只需 public_repo)
#   PUBMED_EMAIL=you@example.com
```

### 3. 初始化数据库 + 摄取文献

```bash
uv run pet-health-radar init-db
uv run pet-health-radar ingest --source pubmed    # 默认 500 篇宠物医学文献
```

### 4. 启动 Web 服务

```bash
uv run pet-health-radar serve --port 8000
```

打开 [http://127.0.0.1:8000/](http://127.0.0.1:8000/) ，输入查询，默认即可看到研究报告视图。

### 5. CLI 查询（可选）

```bash
uv run pet-health-radar query "猫 慢性肾病 家庭监测 非侵入式"
```

---

## 已覆盖的物种与疾病

| 物种 | 疾病先验文件 | 核心疾病 |
|---|---|---|
| 🐱 猫 | `feline_disease_priors.yaml` | CKD、甲亢、糖尿病、肥胖、FLUTD、OA、牙病、HCM、胰腺炎 |
| 🐶 犬 | `canine_disease_priors.yaml` | OA、肥胖、心脏病、糖尿病、CKD 等 |
| 🐰 兔 | `rabbit_disease_priors.yaml` | 胃肠停滞、牙病、尿路疾病、呼吸道疾病 等 |
| 🐦 鸟 | `bird_disease_priors.yaml` | 鸟类肥胖、鹦鹉热、羽病、呼吸道疾病 等 |
| 🐹 小型哺乳 | `small_mammal_disease_priors.yaml` | 豚鼠/仓鼠常见病 |
| 🦎 爬行 | — | 待补充 |

---

## Form Factor Profile（硬件载体库）

目前覆盖 8 类家庭消费级硬件，每类含：sensing 分数、BOM 成本、消费级对标、技术/用户/商业障碍、**以及具体硬件栈 / AI 模型 / GitHub 工程参考**。详见 [src/pet_health_radar/l5_report/direction_generator.py](src/pet_health_radar/l5_report/direction_generator.py)。

- 🧺 `smart_litterbox` · 智能猫砂盆
- 💧 `smart_water_bowl` · 智能饮水机
- 🍽 `smart_food_bowl` · 智能食碗 / 喂食器
- ⚖️ `smart_scale` · 智能体重秤
- 📷 `camera_vision` · 视觉行为分析摄像头
- 🐾 `smart_collar` · 智能颈圈 / IMU
- 🏠 `cage_sensor` · 笼舍环境传感器
- 🪵 `perch_scale` · 栖架体重秤

---

## API

`POST /api/query` — SSE 流式返回 zone 2 → zone 6（意图解析 → 方向结构 → 评分 → 推荐 → 研究报告）。

`GET /api/status` — 本地库统计 `{papers, repos}`。

OpenAPI 文档：[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

---

## 文档索引

| 文档 | 内容 |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 六层漏斗意图与数据流 |
| [ENGINEERING.md](ENGINEERING.md) | 选型、目录结构、跨层 invariant |
| [SOURCES.md](SOURCES.md) | 数据源矩阵 + 采集 Tier |
| [WEBAPP_SPEC.md](WEBAPP_SPEC.md) | 网页前端规范 |

---

## 贡献规范（跨层 invariants）

1. 外部 HTTP 必须过 `http_client.py`（限流 + 重试）
2. LLM 输出必须过 Pydantic schema
3. 评分子因子必须产生 `ScoreBreakdown`
4. 报告中引用的每篇文献必须带 `source_id`（PMID / DOI / arXiv ID）
5. 领域知识（疾病先验、传感器 profile、评分权重）不入 `src/`

---

## License

MIT
