"""一次性数据迁移：把现有 SQLite 库（edu.db）全量搬到 MySQL。

用法（在 backend 目录）：
  TARGET_DATABASE_URL='mysql+pymysql://edu:<密码>@127.0.0.1:3306/edu_ai?charset=utf8mb4' \
  /path/to/venv/bin/python migrate_sqlite_to_mysql.py [sqlite文件路径，默认 ./edu.db]

做法：用应用自己的 ORM 模型在 MySQL 建表（create_all），再按外键
依赖顺序逐表复制行，最后逐表核对行数。目标库必须为空库，避免重复灌入。
迁移完成后把 /etc/edu-ai.env 的 DATABASE_URL 指到 MySQL 并重启服务即可；
SQLite 文件保留作回滚备份，不要删。
"""
import os
import sys

from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import Base  # noqa: E402
import app.models  # noqa: E402,F401  确保全部模型注册到 Base.metadata

SRC_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "edu.db")
TARGET_URL = os.environ.get("TARGET_DATABASE_URL", "")
if not TARGET_URL.startswith("mysql"):
    sys.exit("请先设置 TARGET_DATABASE_URL 环境变量（mysql+pymysql://...）")
if not os.path.exists(SRC_PATH):
    sys.exit(f"源 SQLite 文件不存在：{SRC_PATH}")

src = create_engine(f"sqlite:///{SRC_PATH}")
dst = create_engine(TARGET_URL)
Base.metadata.create_all(dst)

Src = sessionmaker(bind=src)
Dst = sessionmaker(bind=dst)
s, d = Src(), Dst()
try:
    total = 0
    for table in Base.metadata.sorted_tables:
        rows = s.execute(table.select()).mappings().all()
        existing = d.execute(func.count()).select().scalar() if False else \
            d.query(func.count()).select_from(table).scalar()
        if existing:
            sys.exit(f"目标表 {table.name} 已有 {existing} 行，目标库不是空库，已中止")
        if rows:
            d.execute(table.insert(), [dict(r) for r in rows])
        d.commit()
        check = d.query(func.count()).select_from(table).scalar()
        assert check == len(rows), f"{table.name} 行数不一致：源 {len(rows)} 目标 {check}"
        total += len(rows)
        print(f"{table.name}: {len(rows)} 行 OK")
    print(f"迁移完成：共 {len(Base.metadata.sorted_tables)} 张表、{total} 行，逐表核对一致")
finally:
    s.close()
    d.close()
