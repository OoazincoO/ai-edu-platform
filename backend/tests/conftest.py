"""pytest 公共夹具：独立临时 SQLite 库 + TestClient + 三角色令牌。

每个测试会话用一个全新的临时库（走应用自己的 startup 建表+种子），
与演示库 edu.db 完全隔离；不配置 LLM_API_KEY，AI 走规则降级路径。
"""
import os
import sys
import tempfile

# 必须在导入 app 之前定下环境：数据库指向临时文件、清掉真实 Key、放行本地代理
_TMP = tempfile.mkdtemp(prefix="edu-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ.pop("LLM_API_KEY", None)
os.environ["NOTIFY_SCHEDULER"] = "0"  # 测试环境关掉提醒定时线程，避免干扰
os.environ["NO_PROXY"] = "localhost,127.0.0.1"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def admin_token(client):
    return login(client, "admin", "admin123")


@pytest.fixture(scope="session")
def teacher_token(client):
    return login(client, "teacher", "teacher123")


@pytest.fixture(scope="session")
def student_token(client):
    return login(client, "student", "student123")


@pytest.fixture()
def new_student(client):
    """注册一个全新学生账号并返回 (token, user_id)，用户名带随机后缀避免撞名。"""
    import uuid
    name = "t_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register",
                    json={"username": name, "password": "test1234", "nickname": "测试学生"})
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    return login(client, name, "test1234"), uid, name
