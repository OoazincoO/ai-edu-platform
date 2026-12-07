"""一次性/定时同步脚本：把 Remotive 实时岗位同步进 edu_job。

用法（在 backend 目录下）：
    python sync_jobs.py

服务器上可挂 cron 每日执行一次。全部数据源拉取失败时脚本以非零码退出
并打印原因，数据库保持原样（本地岗位保底）。
"""
import sys

from app.database import SessionLocal
from app.job_sync import sync_jobs
from app.migrate import ensure_schema


def main() -> int:
    ensure_schema()
    db = SessionLocal()
    try:
        report = sync_jobs(db)
    finally:
        db.close()
    print("同步报告:", report)
    if report["feeds_ok"] == 0:
        print("全部数据源拉取失败：请检查服务器能否访问 remotive.com，本地岗位未受影响。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
