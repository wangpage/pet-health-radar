---
name: pet-health-radar
description: 宠物健康方向调研 — 把顶级兽医文献 + GitHub 生态 + 消费电子落地判断压成一份 Top-3 方向简报。第一落脚点是猫家庭健康监测。
---

# pet-health-radar

## 触发词

`/pet-health-radar <自然语言查询>`

**示例**：
- `/pet-health-radar 猫 慢性肾病 家庭监测 非侵入式`
- `/pet-health-radar 狗 认知障碍 可穿戴早期预警`（v2 多物种）

## 可选参数

| 参数 | 取值 | 说明 |
|---|---|---|
| `--species` | `cat` (默认) / `dog` / `rabbit` / ... | 物种维度 |
| `--depth` | `fast` / `standard` (默认) / `deep` | fast 只跑 L2+L4；deep 全 5 层 |
| `--format` | `funnel` (默认) / `brief` / `table` | 输出形态 |

## 入口命令

```bash
pet-health-radar query "<自然语言查询>" [--species cat] [--depth standard] [--format funnel]
```

## 五层处理流程

1. **L1 Intent** — 自然语言 → `QuerySchema`
2. **L2 Evidence** — PubMed/arXiv/Semantic/PWC 本地库检索
3. **L3 Code** — GitHub/HuggingFace 桥接
4. **L4 Rank** — 证据/代码/产品化三线打分
5. **L5 Report** — Top-3 方向简报（2-4 页 Markdown）

详见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 失败与降级

详见 [ARCHITECTURE.md §3.3](ARCHITECTURE.md#33-失败与降级)。

核心保证：
- LLM 瞎编 → citation_guard 模板渲染时 raise
- 外部 API 限流 → 退本地库 + 单路兜底
- 代码全空方向 → 保留方向但 `code_score=0`，报告标注"纯学术阶段"
