# Scraper 设计文档 · Reddit Demand Signals

> **上游**: ARCHITECTURE.md L0 采集层 · [SOURCES.md § 七 Tier 3](../SOURCES.md)
> **下游**: L5 产品化判断层的 `product_score.user_compliance` 与需求反验
> **状态**: v2 候选(MVP 不做)
> **优先级**: ⭐⭐⭐ — T3 第一个接入的源

---

## 1. 为什么独立做这个

Reddit 是我们数据源里**唯一一个直接反映"真实养猫人当下在担忧什么"**的信号源。

PubMed / arXiv / 期刊 告诉你**学界**在研究什么。
GitHub / HuggingFace 告诉你**开发者**在造什么。
Reddit 告诉你**用户**在为什么烦恼,以及他们**愿不愿意长期用**某种方案。

L5 报告里"产品化判断"有一栏叫 `user_compliance`(用户是否愿意长期用),MVP 阶段只能靠我们拍脑袋打分。接入 Reddit 之后,这一项可以**用真实需求量化**:

> "过去 12 个月 r/AskVet + r/CatAdvice 里提到 CKD 相关症状的帖子有 840 个,但提到'穿戴设备'的只有 12 个,且 9 个是在抱怨猫不愿意戴 — `user_compliance` 打 3 分,不是 7 分。"

这是没有 Reddit 信号时做不到的判断。

---

## 2. 目标 Subreddit 清单

按"信噪比 × 覆盖面"排序:

| Subreddit | 订阅数 | 信噪比 | 角色 |
|---|---|---|---|
| **r/AskVet** | 高 | ⭐⭐⭐⭐⭐ | 核心 — **真实兽医在线回答主人问题**,有金标准判断 |
| **r/CatAdvice** | 高 | ⭐⭐⭐⭐ | 主人发病症求建议,覆盖面最广 |
| **r/OlderCats** | 中 | ⭐⭐⭐⭐ | 老年猫场景,直接对应 CKD/甲亢/关节炎 |
| **r/CatHealth** | 中 | ⭐⭐⭐⭐ | 健康向主题聚焦 |
| **r/Veterinary** | 中 | ⭐⭐⭐ | 专业兽医讨论,技术判断源 |
| **r/VetTech** | 中 | ⭐⭐⭐ | 兽医技师日常,辅助判断 |
| **r/cats** | 极高 | ⭐⭐ | 覆盖面最大,但大部分是可爱照片,要严过滤 |
| **r/SeniorKitties** | 小 | ⭐⭐⭐ | 老年猫情感向,价值中等 |

**MVP 入池: 前 4 个**。r/cats 信噪比太差,接了反噬排序。

---

## 3. 采集方式决策(**不用 RapidAPI**)

SOURCES.md § 七里把 Reddit 标成 Tier 3,但具体到采集方式,**走官方 API 比走 RapidAPI 好**:

| 方案 | 成本 | 实时性 | 稳定性 | 推荐 |
|---|---|---|---|---|
| **Reddit 官方 API + PRAW** | 免费(需注册 app) | 分钟级 push | 高(官方保证) | ✅ **首选** |
| RapidAPI `reddit34` | 免费 500/月 | 轮询 | 中(中间商) | ❌ 对 Reddit 反而差 |
| Pushshift 历史档案 | 免费 | 历史数据 | 2023 后严重受限 | ❌ 不用了 |

**为什么 Reddit 官方 API 反而比 RapidAPI 优**:
- Reddit 官方 API 免费、无总量上限、60 req/min,完全够用
- PRAW 有 `subreddit.stream.submissions()` 接口,**天然 push 模型**,比 RapidAPI 轮询先进一代
- 没有中间商,Reddit 改规则我们直接知道

**RapidAPI 的定位应该严格限定**: 只用于**没有官方 API 或官方 API 极其难用的站点**。Reddit 恰好不是这种。

这也是对 SOURCES.md § 零决策树的一次实战应用 — Tier 判断不是按站点名,是按"这个站点对这个用途的最佳采集路径"。

---

## 4. DemandSignal Schema

每个入库的 Reddit 帖子归一化成这个结构,**原文不存储**(隐私 + 合规),只存结构化信号:

```yaml
# 一条 DemandSignal 记录
signal_id: sha256(permalink)         # 主键,不存用户名
source: reddit
subreddit: r/AskVet
posted_at: 2026-04-22T14:23:00Z
collected_at: 2026-04-22T14:35:00Z

# 帖子热度(隐含需求强度)
upvotes: 142
comments: 38
answered_by_vet_flair: true          # 是否有 "Veterinarian" flair 用户回复

# 症状/疾病归类(L1 语义层复用)
species: cat
age_bucket: senior                    # young / adult / senior
symptoms_extracted:                   # NER 出的症状词
  - polydipsia
  - polyuria
  - weight_loss
disease_hypothesis:                   # 根据 feline_disease_priors.yaml 回推
  primary: chronic_kidney_disease
  confidence: 0.72

# 产品化信号(这是我们独有的字段)
monitoring_mentioned: [litterbox, scale]  # 帖子里出现的监测手段
compliance_signal:                        # 主人/兽医对方案的态度
  - device: wearable_collar
    sentiment: negative
    reason: "cat pulls it off"

# 兽医回复(如有)
vet_response_summary: |
  二句话摘要(LLM 生成,不存原文)
vet_recommended_action: [blood_test, urine_usg, diet_change]

# 合规
original_redacted: true               # 用户名、具体位置信息全部剥除
retention_days: 365                   # 1 年后自动删除
```

**字段设计原则**:
- **不存原文** — 只存 LLM 生成的结构化摘要,规避 Reddit 内容 TOS 转载限制
- **不存用户名** — 帖子 ID 哈希即可
- **1 年淘汰** — 需求信号是**时效性数据**,过期反而拖累排序

---

## 5. 过滤 Pipeline

采集到一条帖子后,顺序走这 5 层过滤:

```
原始帖子
  ↓
① 基础门槛       upvotes >= 5 AND comments >= 3
  ↓              (过滤无人理会的噪声帖)
② 物种/场景     title+body 必须命中 cat/feline 词根
  ↓              (非猫帖直接丢)
③ 症状词 NER   命中 feline_disease_priors.yaml 的症状词表
  ↓              至少命中 1 个才入库
④ 语言检测     仅保留英文(MVP),中文 v3 再加
  ↓
⑤ Spam/推广    模型识别"隐藏广告帖"(宠物食品推销、服务推广)
  ↓
入库 DemandSignal
```

**预计留存率**: 每日 10000 条流入,最终入库 200-400 条。

---

## 6. 与 L5 的接口

`product_score` 中 `user_compliance` 子项的计算规则,从"拍脑袋 0-10"改为:

```python
def compliance_score(direction: Direction) -> float:
    # 1. 查近 12 个月命中该 direction 的 DemandSignal
    signals = db.query_signals(
        symptoms=direction.target_symptoms,
        since=now - 365d
    )

    # 2. 基准需求强度(信号量 × 热度加权)
    demand_intensity = sum(s.upvotes for s in signals) / len(signals)

    # 3. 依赖方案的合规度扣分
    negative_mentions = count_matching(
        signals,
        device=direction.proposed_form_factor,
        sentiment="negative"
    )

    # 4. 正面 / 负面比例 → 合规度
    score = 10 * (positive - 0.5 * negative) / total
    return clip(score, 0, 10)
```

这个信号的存在,让 `product_score` 从"架构师主观判断"变成"**可追溯到真实用户帖子的数据支撑**"。

---

## 7. 合规与伦理(必须严格执行)

Reddit 的内容 TOS 不是摆设,**违反直接被封 app**:

| 规则 | 实施方式 |
|---|---|
| 不转载原文 | 存储只保留 LLM 结构化摘要,不存 title/body/comment 原文 |
| 不暴露用户名 | permalink 哈希化,username 字段永不落库 |
| 不给第三方 | DemandSignal 只在内部排序用,**不在报告中直接引用**(除非链接回 Reddit 原帖,让用户自己点去看) |
| 遵守 robots | 走官方 API 即满足 |
| Rate limit | PRAW 默认尊重 X-Ratelimit-* headers,不手动绕 |
| 用户删帖 | 每周一次 diff,原帖 404 的 signal 一并删 |
| 未成年相关 | 帖子 NSFW flag + 涉及未成年的自动过滤,完全排除 |

**报告中引用 Reddit 信号的格式约束**:

> ✅ "过去 12 个月,r/AskVet 中 CKD 相关咨询 840 次,其中 78% 主人反馈对穿戴设备不接受"
> ❌ "user @xxx 在 r/AskVet 发帖说'我家猫..' "

聚合统计可以,具体引用不行。

---

## 8. 实施计划(v2,约 5-7 天)

| Day | 产出 |
|---|---|
| D1 | Reddit app 注册 + PRAW 跑通,订阅 4 个 subreddit 的 stream |
| D2 | 过滤 pipeline 第 1-3 层(基础门槛 + 物种 + 症状 NER) |
| D3 | LLM 结构化摘要(GPT-4o-mini / Claude Haiku 够用,20k tokens/day 够) |
| D4 | DemandSignal 入库 + 1 年 TTL + 用户删帖同步任务 |
| D5 | 合规审查清单过一遍 + 单元测试 |
| D6-7 | 跑 30 天历史数据,回填 DemandSignal → 对 L5 `user_compliance` 灰度切换 |

**验收**:
- 3 个 golden direction(CKD / 肥胖 / FLUTD)跑完后,`user_compliance` 分值与 MVP 手写分值差异 >2 分的方向,要能给出**可追溯到具体 signal 的解释**
- 合规审查: 人工抽 50 条 DemandSignal,确认 0 条能回推到原用户身份

---

## 9. 不做的事(避免 scope creep)

- ❌ 实时分析(v3 再说,MVP 批处理够用)
- ❌ 中文 subreddit(Reddit 中文社区小,不如 v3 直接接微博/小红书)
- ❌ 评论树深挖(只取 top-level comment 的 vet flair 回复,够用)
- ❌ 情感模型(sentiment 用 LLM 零样本打标,不训专模)
- ❌ 向用户回推 Reddit 链接(聚合统计即可,点具体帖会稀释我们的交付价值)

---

## 10. 失败与降级

| 情况 | 降级 |
|---|---|
| Reddit API 限流 / 封 app | 切换到 `pullpush.io` 镜像(社区维护,有数据延迟) |
| PRAW stream 断连 | 自动回落到 `top?t=day` 轮询 |
| LLM 摘要超支 | 降级只做"命中症状词"的标签,不做摘要(精度降一档但不崩) |
| 某 subreddit 改规则 | 单 subreddit 隔离,其他 3 个继续工作 |
