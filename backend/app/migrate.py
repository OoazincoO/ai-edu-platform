"""轻量结构补列迁移：给旧库补上后续迭代新增的列。

create_all 只建不存在的表、不会给已存在的表加列；演示库（edu.db）
是早期版本建的，新增字段靠这里在启动时用 ALTER TABLE 补齐。
仅针对 SQLite 的演示/开发场景：逐列检查、缺失才加，并回填默认值。
"""
import sqlalchemy as sa

from .database import engine

# (表名, 列名, SQLite 列定义, 回填 SQL 或 None)
_ADDS = [
    ("edu_user", "token_version", "INTEGER NOT NULL DEFAULT 0", None),
    ("edu_job", "created_by", "INTEGER", None),  # 审计#20 职位发布者（教师归属）
    ("edu_notification", "related_type", "VARCHAR(30)", None),  # 审计#25 通知跳转关联
    ("edu_notification", "related_id", "INTEGER", None),
    ("edu_course", "updated_at", "DATETIME",
     "UPDATE edu_course SET updated_at = created_at WHERE updated_at IS NULL"),  # 审计#25 收藏更新判定
    ("edu_user", "role_apply_status", "VARCHAR(20) NOT NULL DEFAULT 'none'", None),  # 教师身份申请状态
    ("edu_user", "role_apply_reason", "TEXT", None),  # 教师身份申请理由
    ("edu_user", "role_apply_at", "DATETIME", None),  # 教师身份申请时间
    ("edu_course_chapter", "video_url", "VARCHAR(500)", None),  # 章节视频地址
    ("edu_course_chapter", "doc_url", "VARCHAR(500)", None),  # 章节文档地址
    ("edu_assignment", "grading_mode", "VARCHAR(20) NOT NULL DEFAULT 'manual'", None),  # 作业批改方式 ai/manual
    ("edu_job", "source", "VARCHAR(20) NOT NULL DEFAULT 'local'", None),  # 岗位来源 local/remotive
    ("edu_job", "external_id", "VARCHAR(64)", None),  # 外部岗位标识（同步去重）
    ("edu_job", "external_url", "VARCHAR(500)", None),  # 外部岗位原文链接
    ("edu_job", "synced_at", "DATETIME", None),  # 最近同步时间
    ("edu_course", "kind", "VARCHAR(20) NOT NULL DEFAULT 'normal'", None),  # 课程类型 normal/practice（实训课）
    # 报名方式 open/paid/redeem（课程兑换码）：回填按存量 is_free 推导，免费→open、付费→paid
    ("edu_course", "enroll_mode", "VARCHAR(20) NOT NULL DEFAULT 'open'",
     "UPDATE edu_course SET enroll_mode = CASE WHEN is_free THEN 'open' ELSE 'paid' END"),
    ("edu_practice_record", "design_file_url", "VARCHAR(500)", None),  # 设计方案文件（md/pdf/Word）存档地址
    ("edu_practice_record", "code_archive_url", "VARCHAR(500)", None),  # 软件程序压缩包（源码工程打包）地址
    ("edu_notification", "broadcast_id", "INTEGER", None),  # 课程广播来源（广播已读统计）
    ("edu_exam", "deadline", "DATETIME", None),  # 考试截止时间（可空=不限期）
]


def ensure_schema():
    """启动时调用：补齐 _ADDS 中缺失的列，已存在则跳过（幂等）。"""
    insp = sa.inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, column, ddl, backfill in _ADDS:
            if table not in tables:
                continue
            cols = {c["name"] for c in insp.get_columns(table)}
            if column in cols:
                continue
            conn.execute(sa.text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            if backfill:
                conn.execute(sa.text(backfill))
