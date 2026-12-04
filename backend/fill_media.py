# -*- coding: utf-8 -*-
"""一次性数据填充：给已有课程的每个章节挂上演示视频与课程讲义地址。

视频与讲义文件随前端发布（frontend/public/videos、frontend/public/docs），
构建后由站点根路径 /videos/...、/docs/... 提供；本脚本只负责把地址写进
edu_course_chapter 的 video_url / doc_url 两列。

编号规则与 seed.py 一致：课程按 id 升序编号 n（从 1 起），章节按 sort：
  video_url = /videos/c{n}-ch{sort}.mp4
  doc_url   = /docs/c{n}-ch{sort}.html（讲义一章一份，与章节一一对应）
只覆盖空值或本脚本托管路径（/videos/、/docs/ 开头），讲师后来手工填写的
外部地址不会被冲掉，可安全重复运行。

用法（服务器后端目录）：.venv/bin/python fill_media.py
"""
from app.database import SessionLocal
from app.migrate import ensure_schema
from app.models import Course, CourseChapter


def _managed(value):
    return value is None or value.startswith("/videos/") or value.startswith("/docs/")


def main():
    ensure_schema()  # 先补齐历史迁移列，脚本可独立于服务启动运行
    db = SessionLocal()
    updated = skipped = 0
    courses = db.query(Course).order_by(Course.id).all()
    for n, course in enumerate(courses, 1):
        chapters = (db.query(CourseChapter)
                    .filter(CourseChapter.course_id == course.id)
                    .order_by(CourseChapter.sort).all())
        for ch in chapters:
            if _managed(ch.video_url) and _managed(ch.doc_url):
                ch.video_url = f"/videos/c{n}-ch{ch.sort}.mp4"
                ch.doc_url = f"/docs/c{n}-ch{ch.sort}.html"
                updated += 1
            else:
                skipped += 1
    db.commit()
    print(f"done: {updated} chapters updated, {skipped} skipped "
          f"(manual urls kept), {len(courses)} courses total")
    db.close()


if __name__ == "__main__":
    main()
