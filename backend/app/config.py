"""配置模块：集中读取环境变量，给出数据库连接串与 JWT 相关配置。

本文件是 FastAPI + SQLAlchemy 后端（端口 8001）的全局配置入口，系统
包含 admin / teacher / student 三种角色，AI 功能经 llm_client 调用
大模型、失败时回退规则模拟。本模块不做任何业务逻辑，只提供常量：
DATABASE_URL 决定用 SQLite（默认）还是 MySQL，JWT_SECRET 与
JWT_EXPIRE_MINUTES 决定登录令牌的签名密钥与有效期。
"""
import os

# 开发默认 SQLite 零配置；生产/课堂 MySQL8 时设置环境变量，例如:
# DATABASE_URL=mysql+pymysql://user:pass@127.0.0.1:3306/edu_ai?charset=utf8mb4
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./edu.db")
# JWT 签名密钥：开发环境用默认值即可，生产环境必须通过环境变量换成强随机值，否则任何人都能伪造令牌
DEFAULT_JWT_SECRET = "dev-secret-change-me"
JWT_SECRET = os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)
# 是否仍在用公开默认值：main.py 启动时据此打印醒目警告（审计#4）
JWT_SECRET_IS_DEFAULT = JWT_SECRET == DEFAULT_JWT_SECRET
# JWT 有效期（分钟），默认 720 分钟即 12 小时；从环境变量读入后转 int，供 security.create_token 计算过期时间
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
