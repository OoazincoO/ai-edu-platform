"""应用入口模块：创建 FastAPI 应用、挂载全部路由并在启动时建表与灌种子数据。

本文件是 FastAPI + SQLAlchemy 后端（端口 8001）的启动入口：导入各业务
路由（认证、课程、职位、后台、AI、通知、社区）统一注册到 app 上；
启动事件中按 models 定义自动建表（默认 SQLite），再调用 seed 写入
演示数据（种子数据幂等，见 seed.py）。系统包含 admin / teacher /
student 三种角色，AI 功能经 llm_client 调用大模型、失败时回退规则模拟。
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import os
import threading
import time

from .config import JWT_SECRET_IS_DEFAULT
from .database import Base, SessionLocal, engine
from .migrate import ensure_schema
from .models import User
from .routers import (admin, ai, auth, community, courses, jobs, notifications,
                      practice, redeem, teaching, uploads)
from .routers.notifications import generate_notifications_for_user
from .seed import seed

app = FastAPI(title="智慧教育平台 + AI 学习助手", version="0.2.0")

# 集中挂载各业务路由：每个路由模块自带前缀与权限校验，这里只做注册，不做逻辑
for r in (auth, courses, jobs, admin, ai, notifications, community, uploads, teaching, redeem):
    app.include_router(r.router)
app.include_router(practice.router)
app.include_router(practice.course_router)
app.include_router(uploads.practice_router)  # POST /api/uploads/practice 须先于下方静态挂载注册

# 上传文件静态服务：backend/uploads 挂到 /api/uploads（在 /api 命名空间内，生产环境走既有转发，不用改 nginx）
UPLOAD_ROOT = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/api/uploads", StaticFiles(directory=str(UPLOAD_ROOT)), name="uploads")


@app.on_event("startup")
def on_startup():
    """应用启动钩子：先建表，再灌种子数据。

    create_all 只创建尚不存在的表，不会改动已有表结构；seed 内部会
    判断用户表是否为空，为空才写入，因此重复启动不会重复灌数据。
    这里手动开一个会话给 seed 用，用完在 finally 中关闭，避免泄漏。
    """
    # 安全警告（审计#4）：JWT 密钥仍是代码内置默认值时，任何人都能按公开
    # 默认值伪造 admin 令牌——启动日志必须把这件事喊出来，而不是静默带病运行
    if JWT_SECRET_IS_DEFAULT:
        print("=" * 70)
        print("⚠ 安全警告：JWT_SECRET 仍为代码内置默认值，任何人可伪造登录令牌！")
        print("⚠ 正式部署前请设置环境变量 JWT_SECRET 为强随机字符串。")
        print("=" * 70)
    Base.metadata.create_all(bind=engine)
    ensure_schema()  # 给旧库补齐后续迭代新增的列（create_all 不会给已有表加列）
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()
    _start_notification_scheduler()


def _notification_scan_once():
    """对全体启用用户跑一次提醒生成扫描（生成函数内部去重，重复扫描不刷屏）。"""
    db = SessionLocal()
    try:
        for u in db.query(User).filter(User.status == 1).all():
            generate_notifications_for_user(db, u)
    finally:
        db.close()


def _start_notification_scheduler():
    """学习提醒定时扫描线程（审计#25，此前全仓没有任何调度，提醒只能手动触发）。

    轻量实现：守护线程每 NOTIFY_SCAN_INTERVAL_MIN 分钟（默认 30）扫一遍
    全体用户；启动后先等 30 秒再首扫，避开启动高峰。设环境变量
    NOTIFY_SCHEDULER=0 可关闭（如测试环境）。单轮异常只吞掉不退出线程。
    """
    if os.getenv("NOTIFY_SCHEDULER", "1") == "0":
        return
    try:
        interval = max(1, int(os.getenv("NOTIFY_SCAN_INTERVAL_MIN", "30"))) * 60
    except ValueError:
        interval = 30 * 60

    def loop():
        time.sleep(30)
        while True:
            try:
                _notification_scan_once()
            except Exception:
                pass
            time.sleep(interval)

    threading.Thread(target=loop, daemon=True, name="notify-scheduler").start()


@app.get("/")
def root():
    """根路径探活兼导航：返回服务名、文档地址与状态，不查数据库。"""
    return {"name": "智慧教育平台后端", "docs": "/docs", "status": "ok"}


@app.get("/health")
def health():
    """健康检查接口：供部署/监控探活用，固定返回 ok，不查数据库。"""
    return {"status": "ok"}
