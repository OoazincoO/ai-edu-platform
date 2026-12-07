"""认证与用户自助模块（路由前缀 /api/auth）。

负责账号的注册、登录（签发访问令牌）、查看当前登录用户、
修改个人资料与已登录状态下修改密码。公开注册固定为 student 角色，
teacher/admin 账号只能由管理员在后台（/api/admin）创建或调整。
包含接口：POST /register、POST /login、GET /me、
PUT /profile、PUT /password、POST /teacher-application（教师身份申请）、
POST /password-reset/request 与 POST /password-reset/confirm（邮件找回密码）。
"""
from datetime import datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import login_guard, mailer, password_reset
from ..config import JWT_SECRET
from ..database import get_db
from ..models import User
from ..schemas import (LoginIn, PasswordIn, PasswordResetConfirmIn,
                       PasswordResetRequestIn, ProfileIn, RegisterIn,
                       TeacherApplyIn, UserOut)
from ..security import (_token_version_ok, create_token, get_current_user,
                        hash_password, oauth2_scheme, verify_password)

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
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    """用户登录并签发访问令牌。

    权限：公开（无需登录）。
    参数：body 为 LoginIn（用户名、密码）。
    返回：access_token（令牌）、token_type=bearer 及当前用户信息 UserOut。
    用户不存在或密码错误统一返回 401（不区分是哪种，避免暴露账号是否存在）；
    账号被禁用（status != 1）返回 403。
    防暴力破解：同一用户名+来源 IP 短时间多次失败会触发临时锁定，
    锁定期间一律返回 429（见 app/login_guard.py）。
    """
    ip = request.client.host if request.client else "unknown"
    remain = login_guard.locked_seconds(body.username, ip)
    if remain:
        minutes = -(-remain // 60)  # 向上取整到分钟
        raise HTTPException(
            status_code=429,
            detail=f"登录失败次数过多，该账号已临时锁定，请 {minutes} 分钟后再试")
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        login_guard.record_failure(body.username, ip)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    # 密码校验通过后再查禁用状态，禁用账号即使密码正确也不发令牌
    if user.status != 1:
        raise HTTPException(status_code=403, detail="账号已禁用")
    login_guard.record_success(body.username, ip)
    return {"access_token": create_token(user), "token_type": "bearer",
            "user": UserOut.model_validate(user)}


# 接口：POST /api/auth/password-reset/request —— 公开接口，申请邮件找回验证码
@router.post("/password-reset/request")
def password_reset_request(body: PasswordResetRequestIn,
                           db: Session = Depends(get_db)):
    """邮件找回密码第一步：校验用户名+注册邮箱后把 6 位验证码发到邮箱。

    权限：公开（无需登录）。
    防账号枚举：邮件功能已开通时，无论账号不存在、邮箱对不上还是正处于
    发送冷却/上限，都返回同一句 {"message": "如账号与邮箱匹配，验证码已
    发送，请查收"}；只有用户存在、邮箱大小写不敏感匹配、且未触发
    password_reset 的冷却与上限时才真正签发并发送（app/password_reset.py）。
    发信失败则把刚签发的码作废，不留半成品。
    邮件功能未开通（未配置 SMTP 账号/授权码）返回 503，提示联系管理员重置。
    """
    if not mailer.mail_enabled():
        raise HTTPException(status_code=503,
                            detail="邮件找回暂未开通，请联系管理员重置")
    user = db.query(User).filter(User.username == body.username).first()
    if (user and user.email
            and user.email.strip().lower() == body.email.strip().lower()
            and password_reset.can_send(body.username)):
        code = password_reset.issue(body.username)
        if not mailer.send_reset_code(user.email, code):
            password_reset.invalidate(body.username)
    return {"message": "如账号与邮箱匹配，验证码已发送，请查收"}


# 接口：POST /api/auth/password-reset/confirm —— 公开接口，凭验证码重置密码
@router.post("/password-reset/confirm")
def password_reset_confirm(body: PasswordResetConfirmIn, request: Request,
                           db: Session = Depends(get_db)):
    """邮件找回密码第二步：凭验证码设置新密码。

    权限：公开（无需登录）。
    校验：邮箱须与账号注册邮箱大小写不敏感匹配，且验证码通过
    password_reset.verify（哈希匹配、15 分钟内、失败未超 5 次）；任一
    不满足统一返回 400「验证码错误或已过期」，不区分是哪一步错。
    成功：更新密码哈希、令牌版本 +1（重置前签发的旧令牌立即失效，与
    已登录改密同口径，审计#1）、验证码已被 verify 消费不可复用，并清掉
    该用户在当前来源 IP 上的登录失败计数，免得刚重置完又被旧锁定挡住。
    """
    user = db.query(User).filter(User.username == body.username).first()
    email_ok = bool(user and user.email
                    and user.email.strip().lower()
                    == body.email.strip().lower())
    if not email_ok or not password_reset.verify(body.username, body.code):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    user.password_hash = hash_password(body.new_password)
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    ip = request.client.host if request.client else "unknown"
    login_guard.record_success(body.username, ip)
    return {"message": "密码已重置，请用新密码登录"}


# 续期宽限：令牌过期后 7 天内仍可凭旧令牌换新（滑动续期，审计#2）；
# 超过宽限必须重新登录，避免一张泄露的旧令牌被无限续命
_REFRESH_GRACE_SECONDS = 7 * 24 * 3600


# 接口：POST /api/auth/refresh —— 凭现有令牌换发新令牌（滑动续期）
@router.post("/refresh")
def refresh(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    """滑动续期：签名与令牌版本校验通过即可换新令牌，不要求旧令牌未过期。

    权限：凭 Bearer 令牌本身（可已过期，但须在 7 天宽限内）。
    校验：签名必须有效、用户存在且未禁用、tv 与当前 token_version 一致
    （改密/重置过的旧令牌不给续期）；过期超过宽限期返回 401 要求重新登录。
    返回：与登录同结构的 {access_token, token_type, user}。
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"],
                             options={"verify_exp": False})
        user = db.get(User, int(payload["sub"]))
    except Exception:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    if not user or user.status != 1 or not _token_version_ok(payload, user):
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    exp = payload.get("exp") or 0
    if datetime.utcnow().timestamp() - exp > _REFRESH_GRACE_SECONDS:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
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


# 接口：POST /api/auth/teacher-application —— 需登录，仅学生可提交
@router.post("/teacher-application", response_model=UserOut)
def apply_teacher(body: TeacherApplyIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """学生申请教师身份：只登记申请（状态置 pending），不直接改角色。

    权限：需登录且当前角色为 student（teacher/admin 无需申请）。
    生效路径：管理员在后台「教师申请」页审核（/api/admin/teacher-applications），
    通过后角色才变更为 teacher 并自动生成讲师档案，结果以站内通知告知申请人。
    重复提交拦截：已有一条待审核申请时返回 400；被拒绝后可重新申请。
    返回：更新后的 UserOut（含 role_apply_status=pending）。
    """
    if user.role != "student":
        raise HTTPException(status_code=400, detail="只有学生可以申请教师身份")
    if user.role_apply_status == "pending":
        raise HTTPException(status_code=400, detail="已有一条待审核的申请，请等待管理员审核")
    user.role_apply_status = "pending"
    user.role_apply_reason = body.reason.strip()
    user.role_apply_at = datetime.now()
    db.commit()
    db.refresh(user)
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
    """密码重置（已登录改密）。管理员重置见 /api/admin/users/{id}/reset-password；
    未登录的邮件找回见 /password-reset/request 与 /password-reset/confirm。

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
