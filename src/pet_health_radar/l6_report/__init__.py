"""L6 · 研究报告合成器

基于 L1-L5 pipeline 产出，合成一份结构化研究报告。
面向产品最终用户（而非开发调试），回答 5 个核心问题：
  1. 哪些监测方向最值得关注
  2. 对应哪些猫健康问题/疾病风险
  3. 当前学术界采用什么技术路线 / sensing 方法
  4. 为什么有希望进入消费电子
  5. 最大落地障碍
"""

from .synthesizer import synthesize

__all__ = ["synthesize"]
