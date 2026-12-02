"""数据库连接模块：创建 SQLAlchemy 引擎、会话工厂与模型基类。

本文件是 FastAPI + SQLAlchemy 后端（端口 8001）的数据库基础设施：
engine 按 config.DATABASE_URL 连接数据库（默认 SQLite），SessionLocal
负责按请求创建会话，Base 是 models.py 中所有 ORM 模型的声明基类，
get_db 则作为 FastAPI 依赖为每个请求提供一个会话并在结束后关闭。
系统包含 admin / teacher / student 三种角色，AI 功能经 llm_client
调用大模型、失败时回退规则模拟，与本模块无直接关系。
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DATABASE_URL

# SQLite 默认禁止跨线程复用同一连接，FastAPI 在线程池中处理请求会触发报错，故仅对 SQLite 关闭该检查；MySQL 不需要此参数
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
# 全局唯一的引擎：连接池与方言都由 DATABASE_URL 决定，应用内共享
engine = create_engine(DATABASE_URL, connect_args=connect_args)
# 会话工厂：autoflush/autocommit 均关闭，事务边界由业务代码显式 commit/rollback 控制，避免半成品数据被自动刷入
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
# 所有 ORM 模型的基类，main.py 启动时用 Base.metadata.create_all 按它建表
Base = declarative_base()


def get_db():
    """FastAPI 依赖：为一次请求提供一个数据库会话，请求结束必定关闭。

    用生成器配合 Depends 使用：路由函数拿到会话执行业务，FastAPI 在
    响应返回后恢复执行 finally 关闭会话，防止连接泄漏。
    返回值：通过 yield 产出的 Session 对象（无显式 return）。
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
