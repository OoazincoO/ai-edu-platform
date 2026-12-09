"""一次性清理脚本：删除指定课程中标题为「测试」/「text」的残留作业。

背景：走查发现课程 8（AI 工程师认证冲刺）有两条教师端测试残留作业
（标题恰为「测试」「text」），学生端可见，需清理。

用法（在 backend/ 目录下）：
    python cleanup_course8_junk_assignments.py            # dry-run：只列出命中条目与提交数，不删
    python cleanup_course8_junk_assignments.py --apply    # 真正删除（连同其提交记录）
    python cleanup_course8_junk_assignments.py --course-id 8 --titles 测试 text

连接：走 app.config 的 DATABASE_URL——默认本地 SQLite；线上执行前须先
export DATABASE_URL（见 /etc/edu-ai.env）再用 venv 的 python 运行本脚本。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal  # noqa: E402
from app.models import Assignment, AssignmentSubmission  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="清理残留测试作业（默认 dry-run）")
    parser.add_argument("--course-id", type=int, default=8, help="目标课程 id（默认 8）")
    parser.add_argument("--titles", nargs="+", default=["测试", "text"],
                        help="要清理的作业标题（精确匹配，默认：测试 text）")
    parser.add_argument("--apply", action="store_true", help="真正执行删除；缺省只预览")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        targets = (db.query(Assignment)
                   .filter(Assignment.course_id == args.course_id,
                           Assignment.title.in_(args.titles))
                   .order_by(Assignment.id)
                   .all())
        if not targets:
            print(f"课程 {args.course_id} 中未找到标题为 {args.titles} 的作业，无需清理。")
            return

        print(f"命中 {len(targets)} 条作业（课程 {args.course_id}）：")
        plan = []
        for a in targets:
            subs = (db.query(AssignmentSubmission)
                    .filter(AssignmentSubmission.assignment_id == a.id).count())
            plan.append((a.id, subs))
            print(f"  作业 id={a.id} 标题={a.title!r} status={a.status} "
                  f"created_at={a.created_at} 提交记录 {subs} 条")

        if not args.apply:
            print("\n[dry-run] 未做任何删除。确认无误后加 --apply 执行。")
            return

        total_subs = 0
        for aid, _ in plan:
            total_subs += (db.query(AssignmentSubmission)
                           .filter(AssignmentSubmission.assignment_id == aid)
                           .delete(synchronize_session=False))
            db.query(Assignment).filter(Assignment.id == aid).delete(synchronize_session=False)
        db.commit()
        print(f"\n[apply] 已删除作业 {len(plan)} 条、连带提交记录 {total_subs} 条。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
