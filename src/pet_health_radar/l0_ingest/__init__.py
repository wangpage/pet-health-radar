"""L0 数据采集层。

职责 (ARCHITECTURE.md §1.5)：把 API / RSS / 爬虫采到的异构数据，归一化写入
本地 SQLite 库。L2/L3 只读本地库，不再打外部 API。

子包：
  - sources/   一个文件一个源，dlt @resource 模式（ENGINEERING.md P1）
  - store      SQLModel schema，papers/repos/events/ingest_state
  - linker     paper↔repo 桥，MVP 规则，v2 dedupe
  - scheduler  huey periodic_task，daily pull + hourly RSS
"""
