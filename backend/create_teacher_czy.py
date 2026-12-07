"""为讲师陈志远创建专属教师账号（幂等，可重复运行）。

背景：种子数据里陈志远（讲师表第一位、《AI工程师认证冲刺》等课程的
讲师）绑定的是通用演示账号 teacher。本脚本为他建一个专属账号
chenzhiyuan（教师角色），并把讲师档案的绑定转到新账号——转绑后旧
teacher 账号仍可登录，但不再对应陈志远的讲师档案、管不了他名下课程。

初始密码由脚本随机生成并只在运行时打印一次，请运行人当场记下。
用法（在服务器 backend 目录、用服务 venv 的 python 运行）：
    /root/pythonAIpractice-edu-agent/backend/.venv/bin/python create_teacher_czy.py
"""
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import SessionLocal  # noqa: E402
from app.migrate import ensure_schema  # noqa: E402
from app.models import Teacher, User  # noqa: E402
from app.security import hash_password  # noqa: E402

USERNAME = "chenzhiyuan"


def gen_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "Czy" + "".join(secrets.choice(alphabet) for _ in range(7))


def main() -> int:
    ensure_schema()
    db = SessionLocal()
    try:
        teacher = db.query(Teacher).filter(Teacher.name == "陈志远").first()
        if teacher is None:
            print("未找到讲师「陈志远」，请先确认种子数据已初始化。")
            return 1
        user = db.query(User).filter(User.username == USERNAME).first()
        if user is None:
            pw = gen_password()
            user = User(username=USERNAME, password_hash=hash_password(pw),
                        nickname="陈志远", role="teacher",
                        major="计算机科学与技术")
            db.add(user)
            db.flush()
            print(f"已创建账号：用户名 {USERNAME} / 初始密码 {pw}（只显示这一次，请记下）")
        else:
            print(f"账号 {USERNAME} 已存在（id={user.id}，角色 {user.role}），未改密码。")
        if teacher.user_id != user.id:
            old = teacher.user_id
            teacher.user_id = user.id
            print(f"讲师档案绑定已更新：user_id {old} -> {user.id}")
        else:
            print("讲师档案已绑定该账号，无需变更。")
        db.commit()
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
