"""认证与用户自助模块（路由前缀 /api/auth）。

负责账号的注册、登录（签发访问令牌）、查看当前登录用户、
修改个人资料与已登录状态下修改密码。公开注册固定为 student 角色，
teacher/admin 账号只能由管理员在后台（/api/admin）创建或调整。
包含接口：POST /register、POST /login、GET /me、
PUT /profile、PUT /password。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import LoginIn, PasswordIn, ProfileIn, RegisterIn, UserOut
from ..security import (create_token, get_current_user, hash_password,
                        verify_password)

router = APIRouter(prefix="/api/auth", tags=["认证/用户"])


# 接口：POST /api/auth/register —— 公开接口，无需登录
@router.post("/register", response_model=UserOut)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    """公开注册默认 student 角色；teacher/admin 账号由管理员在后台创建/调整。

    权限：公开（无需登录）。
    参数：body 为 RegisterIn（用户名、密码及可选的昵称/专业/邮箱/电话）。
    返回：新建用户的 UserOut；用户名已被占用时返回 400。
    """
    # 先查重：用户名唯一，已存在直接拒绝，避免重复账号
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    # 密码只存哈希不存明文；角色写死 student，防止注册时自助提权为 teacher/admin
    u = User(
        username=body.username,
        password_hash=hash_password(body.password),
        nickname=body.nickname or body.username,
        major=body.major, email=body.email, phone=body.phone,
        role="student",
    )
    db.add(u)
    db.commit()
    db.refresh(u)  # 回读数据库生成的 id 等字段后再返回
    return u


# 接口：POST /api/auth/login —— 公开接口，无需登录
@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    """用户登录并签发访问令牌。

    权限：公开（无需登录）。
    参数：body 为 LoginIn（用户名、密码）。
    返回：access_token（令牌）、token_type=bearer 及当前用户信息 UserOut。
    用户不存在或密码错误统一返回 401（不区分是哪种，避免暴露账号是否存在）；
    账号被禁用（status != 1）返回 403。
    """
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    # 密码校验通过后再查禁用状态，禁用账号即使密码正确也不发令牌
    if user.status != 1:
        raise HTTPException(status_code=403, detail="账号已禁用")
    return {"access_token": create_token(user), "token_type": "bearer",
            "user": UserOut.model_validate(user)}


# 接口：GET /api/auth/me —— 需登录
@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    """获取当前登录用户的信息。

    权限：需登录（get_current_user 已按令牌解析出当前用户）。
    返回：当前用户的 UserOut。
    """
    return user


# 接口：PUT /api/auth/profile —— 需登录，只能改自己的资料
@router.put("/profile", response_model=UserOut)
def update_profile(body: ProfileIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """个人信息修改：昵称 / 头像 URL / 专业 / 邮箱 / 电话。

    权限：需登录；操作对象固定为当前登录用户本人（user 来自令牌解析），
    不接受指定他人 id，从根本上避免越权改他人资料。
    参数：body 为 ProfileIn；只更新非 None 的字段（局部更新语义）。
    返回：更新后的 UserOut。
    """
    # 逐字段判空再赋值：没传的字段保持原值，不会被覆盖成空
    for f in ("nickname", "avatar_url", "major", "email", "phone"):
        v = getattr(body, f)
        if v is not None:
            setattr(user, f, v)
    db.commit()
    db.refresh(user)
    return user


# 接口：PUT /api/auth/password —— 需登录，改自己的密码
@router.put("/password")
def change_password(body: PasswordIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """密码重置（已登录改密）。管理员重置见 /api/admin/users/{id}/reset-password。
    TODO: 邮件找回（未登录）需接入邮件服务后实现：发送重置链接/验证码 -> 校验 -> 改密。

    权限：需登录；参数 body 为 PasswordIn（原密码、新密码）。
    必须先校验原密码正确才允许改，防止令牌被盗后直接改密锁死账号；
    原密码错误返回 400。成功返回 {"msg": "密码已修改"}。
    """
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    user.password_hash = hash_password(body.new_password)
    # 令牌版本 +1：改密前签发的全部旧令牌立即失效（审计#1）
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    return {"msg": "密码已修改"}
