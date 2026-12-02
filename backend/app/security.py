"""安全与鉴权模块：密码哈希、JWT 签发/校验与角色权限依赖。

本文件是 FastAPI + SQLAlchemy 后端（端口 8001）的鉴权中枢：密码用
标准库 PBKDF2-HMAC-SHA256 加盐哈希存储，登录后签发 JWT，路由通过
get_current_user / get_optional_user 解析当前用户，再用 require_roles
按 admin / teacher / student 三种角色做权限校验。AI 功能经 llm_client
调用大模型、失败时回退规则模拟，与本模块无直接关系。
"""
import hashlib
import hmac
import os
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import JWT_EXPIRE_MINUTES, JWT_SECRET
from .database import get_db
from .models import User

# 强制登录版：请求未带 Bearer Token 时 FastAPI 自动返回 401
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
# 可选登录版：auto_error=False 表示不带 Token 也不报错，交给 get_optional_user 返回 None，供游客可访问的接口使用
oauth2_optional = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


# ---- 密码哈希（标准库 pbkdf2，避免额外依赖，与项目1同款）----
def hash_password(password: str) -> str:
    """把明文密码哈希为可入库的字符串。

    参数：password 为用户明文密码。
    返回值：形如 ``pbkdf2$盐的十六进制$派生密钥的十六进制`` 的字符串。
    每次调用都生成随机盐，因此同一密码两次哈希结果不同，可防彩虹表；
    迭代 120000 次是为了抬高暴力破解成本。
    """
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """校验明文密码与入库哈希是否匹配。

    参数：password 为本次登录输入的明文，stored 为 hash_password 存入的值。
    返回值：匹配返回 True；不匹配或 stored 格式损坏返回 False（不抛异常，
    避免登录接口因脏数据 500）。用 compare_digest 做恒定时间比较，防时序攻击。
    """
    try:
        _, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 120_000)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


# ---- JWT ----
def create_token(user: User) -> str:
    """为已登录用户签发 JWT。

    参数：user 为登录校验通过的用户 ORM 对象。
    返回值：HS256 签名的 JWT 字符串。载荷只放 id（sub）、用户名与角色，
    不放密码等敏感信息；exp 由 JWT_EXPIRE_MINUTES 决定，过期后需重新登录。
    """
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        # 令牌版本号（审计#1）：改密/重置密码时用户行 token_version +1，
        # 此前签发的令牌因 tv 不匹配被 get_current_user 拒绝，立即失效
        "tv": user.token_version or 0,
        "exp": datetime.utcnow() + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def _token_version_ok(payload: dict, user: User) -> bool:
    """校验令牌载荷里的 tv 与用户当前 token_version 是否一致。"""
    return int(payload.get("tv") or 0) == int(user.token_version or 0)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """FastAPI 依赖：解析 JWT 并返回当前登录用户（强制登录接口用）。

    参数：token 由 oauth2_scheme 从 Authorization 头提取，db 为请求会话。
    返回值：状态正常的 User 对象。
    异常：令牌无效/过期、用户不存在或 status != 1（已禁用）时统一抛 401，
    不区分具体原因，避免向外部泄露账号状态细节。
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except Exception:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    if not user or user.status != 1:
        raise HTTPException(status_code=401, detail="账号不存在或已禁用")
    # 令牌版本不一致 = 密码已被修改/重置过，这张旧令牌作废（审计#1）
    if not _token_version_ok(payload, user):
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user


def get_optional_user(token: Optional[str] = Depends(oauth2_optional),
                      db: Session = Depends(get_db)) -> Optional[User]:
    """游客可访问接口用：带了有效 token 就返回用户，否则返回 None。"""
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
        if not user or user.status != 1 or not _token_version_ok(payload, user):
            return None
        return user
    except Exception:
        return None


def require_roles(*roles):
    """生成一个角色权限校验依赖（依赖工厂）。

    参数：*roles 为允许访问的角色名，如 require_roles("admin", "teacher")。
    返回值：可直接用于 Depends 的 checker 函数；它先经 get_current_user
    确保已登录，再判断角色是否在白名单内，不在则抛 403（已登录但无权限，
    与未登录的 401 区分）。校验通过时返回当前用户，路由可直接复用。
    """
    def checker(user: User = Depends(get_current_user)):
        """实际执行校验的内层依赖：角色命中白名单返回用户，否则抛 403。"""
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="无权限执行此操作")
        return user

    return checker
