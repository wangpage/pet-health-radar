# 猫家庭健康监测 · 方向总览（赛题级交付稿）

> **Query**: "猫家庭健康监测，未来有希望落地为消费级产品的方向"
> **定位**: MVP 第一个端到端 golden query 的手工交付基准（[ARCHITECTURE.md §8](../ARCHITECTURE.md) 要求）
> **日期**: 2026-04-23
> **来源声明**: 本稿大部分内容整合自 `/Users/page/.codex/docs/cat-health-monitoring-skill-architecture.md` §6-§13 的平行研究产出（同日同命题独立产出）。自动化 L1-L5 完成后，系统输出应以本稿为 baseline 对照打分。
> **注意**: 本稿是"考卷基准"，[examples/ground_truth_ckd.md](ground_truth_ckd.md) 是更窄的 "CKD 专"基准，两者互补不替代。

---

## 0 · 研究方法

### 0.1 数据源

本次调研优先用了：
- **PubMed / PMC** — 兽医与生物医学主源（J Feline Med Surg / J Vet Intern Med / JAVMA 等收录）
- **Semantic Scholar** — 语义检索 + citation graph
- **官方平台文档** — NCBI Entrez / arXiv / GitHub / HuggingFace / Papers with Code

### 0.2 关键词组合

核心检索词对（均用 `cat OR feline` 打底）：

| 维度 | 词 |
|---|---|
| 场景 | home monitoring / wearable / owner-operated |
| 模态 | accelerometer / activity monitor / PPG / ECG / camera / litter box / load cell |
| 指标 | respiratory rate / heart rate / urination / glucose / weight / BCS / pain |
| 疾病 | osteoarthritis / chronic kidney disease / FLUTD / diabetes / cardiomyopathy |

### 0.3 筛选原则

**优先保留**: 猫相关 + 家庭/门诊环境 + 具体 sensing 信息 + 支撑产品判断的 review/validation。
**降权/排除**: 纯实验室研究、纯临床诊断流程、单讲疾病机理。

---

## 1 · 七个候选方向总表

| # | 方向 | 监测指标 | 健康问题/风险 | 主要技术路线 | 消费级化的理由 | 最大障碍 | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | 智能猫砂盆 / 排泄监测 | 排尿频次、停留时长、结团重量、体重、异常姿态 | FLUTD/FIC、尿闭、CKD、糖尿病、便秘 | load cell、摄像头 ReID、RFID | 无穿戴 + 自然发生 + 高频 | 多猫归因、猫砂材质差异 | **consumer_ready** |
| 2 | 活动 / 移动能力监测 | 总活动量、跳跃、静息、步态、梳理 | OA、慢性疼痛、肥胖、术后恢复 | 颈圈 IMU、视频姿态估计 | 传感器成熟 + 成本低 + 可建基线 | 个体差异大、标注难、佩戴依从 | **consumer_ready** |
| 3 | 静息呼吸 / 心肺监测 | 睡眠 RR、HR、HRV、咳喘 | HCM/心衰、哮喘、应激、术后观察 | 摄像头胸廓、床垫 ballistocardiography、音频 | 睡眠场景被动采集 + 临床价值高 | 毛发遮挡、运动伪影、可穿戴依从弱 | **research_valuable_but_hard**（消费级边缘） |
| 4 | 体重 / 体况评分（BCS） | 体重趋势、BCS、体型变化 | 肥胖、CKD、甲亢、衰弱 | 智能秤、猫砂盆/食盆称重、视觉 BCS | 硬件最简单 + 长期依从性高 | 慢变量、单点特异性弱 | **low_single_value**（底座层适用） |
| 5 | 饮水 / 进食行为监测 | 饮水量、进食时长、频次 | CKD、糖尿病、甲亢、压力 | 智能饮水机/食盆 load cell + RFID | 固定设备 + 消费电子形态贴合 | 蒸发误差、湿粮复杂、多猫归因 | **low_single_value**（辅助层） |
| 6 | 连续血糖 / 代谢监测 | 间质葡萄糖、TIR | 糖尿病、肥胖高风险 | 皮下 CGM / FGMS | 临床价值极强 + 供应链成熟 | 贴附失败率、皮肤反应、市场窄、偏医疗器械 | **research_valuable_but_hard** |
| 7 | 疼痛 / 应激表型识别 | Grimace、姿态、藏匿、发声 | 术后疼痛、慢性疼痛、应激 | 面部识别、视频姿态、音频、多模态融合 | 硬件便宜 + 用户价值直觉 | 标注贵、家庭遮挡严重、真值不稳定、隐私压力 | **research_valuable_but_hard** |

---

## 2 · 各方向详细判断（对应 [templates/direction_brief.j2](../src/pet_health_radar/l5_report/templates/direction_brief.j2) 的 6 段结构）

### A · 智能猫砂盆 / 排泄监测

**监测指标**:
- 核心: 排尿频次、排便频次、停留时间、结团重量、体重
- 辅助: 排尿失败尝试、异常姿态

**对应健康问题**:
- FLUTD / FIC / 尿闭（senior_prevalence 1-3%）
- CKD 多尿早期信号（35%）
- 糖尿病多饮多尿（1.5%）
- 便秘

**当前技术路线**:
- 底部 load cell 称重
- 摄像头 + 目标检测 + 行为识别
- 多猫 ReID / RFID
- 可扩展：尿试纸、气味传感

**为什么机会消费级化**:
- 完全无穿戴
- 天然高频采样
- 用户价值直觉强
- 与猫现有行为耦合 → 最易形成"每天都在采数据"的家庭基础设施

**最大工程/产品化障碍**:
- 多猫家庭归因（Petkit/Whisker 现有产品的痛点）
- 不同猫砂材质对称重与视觉识别的影响
- 只能做"异常预警"，不能做"确诊"

**证据要点**:
- Quantification of Urine Elimination Behaviors in Cats with a Video Recording System ([PMID 28256091](https://pubmed.ncbi.nlm.nih.gov/28256091/)) — 系统检出的平均排尿次数 **显著高于** 主人回忆值
- Multi-Cat Monitoring System Based on Concept Drift Adaptive Machine Learning Architecture ([PMID 37960551](https://pubmed.ncbi.nlm.nih.gov/37960551/)) — YOLOv4 + EfficientNetV2 + 自适应概念漂移识别多猫行为

**时间线**: `现在可做`

---

### B · 活动 / 移动能力监测

**监测指标**:
- 核心: 总活动量、久卧时间、跳跃次数
- 辅助: 楼梯使用、步态、梳理/玩耍结构

**对应健康问题**:
- 骨关节炎（>10 岁 60%+）
- 慢性疼痛
- 肥胖与肌肉流失（40-60%）
- 术后恢复与老龄衰弱

**技术路线**:
- 项圈三轴加速度计
- IMU + ML 行为分类
- 视频姿态估计 / markerless gait analysis

**消费级化的理由**:
- IMU 和算法都成熟（Whistle、FitBark 人类/犬用产品供应链可复用）
- 覆盖最广泛的慢病与老龄化问题
- 适合长期基线监测

**最大障碍**:
- 行为↔疾病非一对一
- 个体差异极大，必须做个体基线
- 部分猫对项圈长期容忍度一般

**证据要点**:
- The Use of Triaxial Accelerometers and Machine Learning Algorithms for Behavioural Identification in Domestic Cats ([PMID 37631701](https://pubmed.ncbi.nlm.nih.gov/37631701/))
- Osteoarthritis in the cat: how common and how easy to recognise ([PMID 22247326](https://pubmed.ncbi.nlm.nih.gov/22247326/)) — OA 常表现为行为/生活方式改变而非明显跛行，**连续监测比一次体检更有价值**
- A Validation of Supervised Deep Learning for Gait Analysis in the Cat ([PMID 34489668](https://pubmed.ncbi.nlm.nih.gov/34489668/))

**时间线**: `现在可做研究原型 / 1-2 年稳定消费产品`

---

### C · 静息呼吸 / 心肺监测

**监测指标**: 睡眠/静息 RR、HR、HRV、夜间咳喘、SpO2

**对应健康问题**:
- 肥厚型心肌病失代偿（HCM 15%）
- 充血性心衰预警
- 猫哮喘
- 应激

**技术路线**:
- 摄像头胸廓运动识别
- 可穿戴 PPG / ECG
- 睡窝/垫子 ballistocardiography
- 音频事件检测

**消费级化的理由**:
- 静息场景非接触信号稳定
- 早预警价值高
- 不必全天候，抓住静息窗口即可

**最大障碍**:
- 清醒时运动伪影重
- 毛发对光学不友好
- 可穿戴依从率低
- 需要大量"正常基线"做异常检测

**证据要点**:
- Respiratory rate of clinically healthy cats measured in veterinary consultation rooms ([PMID 29680402](https://pubmed.ncbi.nlm.nih.gov/29680402/)) — 家中静息 RR 远低于门诊环境
- Heart rate and HRV of healthy cats in home and hospital environments ([PMID 15922226](https://pubmed.ncbi.nlm.nih.gov/15922226/))
- Twenty-four hour Holter monitoring of unsedated healthy cats in the home environment ([PMID 19457726](https://pubmed.ncbi.nlm.nih.gov/19457726/))
- Two different smartwatches exhibit high accuracy in evaluating HR and SpO2 in cats ([PMID 36322488](https://pubmed.ncbi.nlm.nih.gov/36322488/))

**时间线**: `1-2 年重点关注 / 3-5 年成熟产品`

---

### D · 体重 / BCS（底座层，不独立推荐）

不重复 A/B/C 的展开，要点：
- BCS 与猫生存/寿命强相关（[PMID 29393723](https://pubmed.ncbi.nlm.nih.gov/29393723/)）
- 视觉 BCS 评估与临床评分仍有偏差（[PMID 40901064](https://pubmed.ncbi.nlm.nih.gov/40901064/)）→ 适合趋势特征而非单次精确判断

**定位**: 作为 A/B/C 的底层状态变量，不单独立项。

---

### E · 饮水 / 进食（辅助层，不独立推荐）

要点：
- 固定设备易做但单点解释力有限
- 湿粮、蒸发、洒水都引入噪声
- 多猫归因仍是难点

**定位**: 平台型辅助数据层，与 A（猫砂盆）数据做交叉验证。

---

### F · 连续血糖（窄人群医疗器械，暂缓）

要点：
- 多项验证显示 FreeStyle Libre 在猫上与参考血糖高相关（[PMID 33991129](https://pubmed.ncbi.nlm.nih.gov/33991129/), [PMID 34223655](https://pubmed.ncbi.nlm.nih.gov/34223655/), [PMID 35762266](https://pubmed.ncbi.nlm.nih.gov/35762266/)）
- 但 outpatient 研究中 15 次贴附有 12 次失效或位移（[PMID 34223655](https://pubmed.ncbi.nlm.nih.gov/34223655/)）
- 更新款 FreeStyle Libre 3 在 client-owned 糖尿病猫的验证（[PMID 41742494](https://pubmed.ncbi.nlm.nih.gov/41742494/)）

**定位**: 特定病种医疗器械路线，**不适合作为猫家庭健康数据平台的第一入口**。

---

### G · 疼痛 / 应激识别（学术有趣，产品化远）

要点：
- Feline Grimace Scale 已验证可用于急性疼痛评估
- Owner-Assessed Feline Acute Pain Scale 2025 新出（[PMID 41096396](https://pubmed.ncbi.nlm.nih.gov/41096396/)）
- 但家庭级自动化证据仍少

**定位**: 3-5 年跟踪方向。

---

## 3 · Top-3 推荐（对团队的强判断）

### 推荐 1 · 智能猫砂盆 / 排泄监测

- **为什么 Top-1**: 最适合家庭场景，零佩戴；可持续被动采样；同时覆盖 FLUTD/CKD/糖尿病/便秘；最容易成为"家庭猫健康数据平台"的核心入口。
- **最大风险**: 多猫归因未解决 → 早期版本只对单猫家庭 PMF。

### 推荐 2 · 活动 / 移动能力监测

- **为什么 Top-2**: 覆盖老龄猫、疼痛、肥胖三大长期需求；算法/硬件成熟；对长期趋势最敏感。
- **最大风险**: 项圈佩戴依从率；行为↔疾病映射的基线建立需要长周期数据。

### 推荐 3 · 静息呼吸 / 心肺监测

- **为什么 Top-3**: 临床价值高 + 早预警 + 如果能在睡窝/固定静息窗口做被动采集，产品壁垒会很高。
- **最大风险**: 技术成熟度尚未 consumer_ready；毛发与运动伪影是硬问题；可能需要 2 年窗口等待。

### 一句话强判断

> 对于想在 2-3 年内做出家用猫健康监测硬件的团队，最值得押注的组合是 **猫砂盆为主入口 + 体重/活动为辅助解释层 + 静息呼吸为高价值增强层**，因为这三层同时满足 _家庭可部署 + 成本可控 + 用户能长期用 + 数据支撑健康分析 + 能逐步形成护城河_。

**不允许两面话**。

---

## 4 · 组合路线（平台视角）

| 层级 | 方向 | 角色 |
|---|---|---|
| 主入口 | 猫砂盆 | 家庭固定基础设施，持续被动采集 |
| 解释层 | 体重 + 活动 | 回答"为什么排泄数据在变化" |
| 增强层 | 静息呼吸 / 心肺 | 高价值早预警，后期引入 |

**反向明确不做**:
- ❌ 连续血糖 做第一产品（窄人群医疗器械）
- ❌ 疼痛视觉识别 做第一产品（家庭稳定性未解）
- ❌ 体重/饮水/进食 **独立**立项（单点价值弱，必须组合）

---

## 5 · 打分表（用 [scoring/product_score.yaml](../scoring/product_score.yaml) 的 6 因子）

| 方向 | clinical_value | sensing_feasibility | home_scene_fit | data_stability | user_adoption | cost_power_fit | 合成分 × w | Verdict |
|---|---|---|---|---|---|---|---|---|
| 猫砂盆 | 9 | 8 | 9 | 6 | 9 | 7 | ≈ 8.1 | consumer_ready |
| 活动监测 | 7 | 9 | 6 | 5 | 6 | 9 | ≈ 7.1 | consumer_ready |
| 静息呼吸 | 9 | 6 | 6 | 5 | 6 | 5 | ≈ 6.7 | research_valuable_but_hard |
| 体重/BCS | 5 | 10 | 10 | 7 | 9 | 10 | ≈ 7.3 | low_single_value |
| 饮水/进食 | 5 | 8 | 7 | 5 | 7 | 8 | ≈ 6.3 | low_single_value |
| CGM | 10 | 5 | 3 | 7 | 3 | 4 | ≈ 6.3 ×0.4(penalty) = 3.6 | research_valuable_but_hard |
| 疼痛识别 | 7 | 5 | 6 | 3 | 6 | 7 | ≈ 5.7 | research_valuable_but_hard |

> 权重:
> - clinical_value 0.30
> - sensing_feasibility 0.25
> - home_scene_fit 0.15
> - data_stability 0.10
> - user_adoption 0.10
> - cost_power_fit 0.10

**打分注**:
- 合成分 ≈ 纯权重加和；真正 composite 还要乘以 evidence_score/code_score 的加权（`composite = 0.40·evidence + 0.25·code + 0.35·product`，[scoring/composite.yaml](../scoring/composite.yaml)）。
- CGM 触发 `regulatory_tier == FDA_class_II` 的 hard_penalty，clinical_value × 0.4。
- 以上分值是手工打的 baseline，自动化系统产出应对照这些数字打 Spearman ρ ≥ 0.6。

---

## 6 · 关键参考文献（21 篇 PubMed）

完整列表见 `/Users/page/.codex/docs/cat-health-monitoring-skill-architecture.md §13.1`，本稿要点已分别嵌入各方向的"证据要点"段。速查 PMID：

| 方向 | 关键 PMID |
|---|---|
| 猫砂盆 | 28256091, 37960551 |
| 活动/OA | 37631701, 22247326, 16167592, 34489668 |
| 心肺 | 29680402, 15922226, 19457726, 36322488 |
| CGM | 33991129, 34223655, 35762266, 33078691, 41742494 |
| 体重/BCS | 29393723, 40901064 |
| 疼痛 | 41096396 |
| FLUTD/CKD | 27102690, 30736893, 35218249 |

---

## 7 · 自动化对照基准（供 L4/L5 回归用）

本稿的产出应当被 pet-health-radar 自动化系统在以下 4 个指标上对照：

| 指标 | 阈值 | 对照方法 |
|---|---|---|
| candidate_pool 召回 | Recall@7 ≥ 5/7 | 自动化生成的 direction 列表是否覆盖本稿的 7 个方向 |
| Top-3 排序一致性 | Spearman ρ ≥ 0.6 | 自动化 Top-3 vs 本稿 Top-3 |
| verdict 分类准确率 | ≥ 70% | 自动化对每个 direction 的 verdict 三分法标注 vs 本稿 |
| PubMed 引用 Recall | Recall@20 ≥ 15/21 | 自动化报告里出现的 PMID 与本稿 21 个 PMID 的重合度 |

这些阈值写入 [tests/fixtures/ground_truth/ckd.yaml](../tests/fixtures/ground_truth/ckd.yaml) 的 `thresholds` 段，CI 回归跑。

---

**本文档在 git 里标为"baseline 基准"，与 [examples/ground_truth_ckd.md](ground_truth_ckd.md) 一样不再改。后续自动化产出要对照它打准确率，改它等于偷改考卷。**
