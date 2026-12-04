"""后台管理模块（路由前缀 /api/admin）。

面向管理员（部分接口放行 teacher）的运营管理接口，涵盖：
讲师管理（增删改查）、用户管理（筛选/改资料与角色/重置密码）、
课程上下架、课程订单管理（按状态筛选与改状态）、职位上下架、
职位申请审核（通过/拒绝/待定）。
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (Course, CourseOrder, Job, JobApplication, LearnRecord,
                    Notification, Teacher, User)
from ..schemas import (ApplicationOut, OrderOut, OrderStatusIn,
                       ResetPasswordIn, ReviewIn, ShelfIn, TeacherIn,
                       TeacherOut, UserAdminIn, UserOut)
from ..security import hash_password, require_roles
from .courses import assert_course_owner
from .jobs import application_out, assert_job_owner

router = APIRouter(prefix="/api/admin", tags=["后台管理"])
# 权限依赖快捷方式：仅管理员可用的接口统一挂 admin_only，避免逐个接口重复写角色列表
admin_only = require_roles("admin")


# ---- 讲师管理 ----
# 接口：GET /api/admin/teachers —— 需登录，admin 或 teacher
@router.get("/teachers", response_model=list[TeacherOut])
def list_teachers(db: Session = Depends(get_db),
                  _: User = Depends(require_roles("admin", "teacher"))):
    """讲师列表：返回全部讲师（无分页）。

    权限：admin 或 teacher（教师端也要选讲师，故放行 teacher）。
    返回：TeacherOut 列表。
    """
    return db.query(Teacher).all()


# 接口：POST /api/admin/teachers —— 仅管理员
@router.post("/teachers", response_model=TeacherOut)
def create_teacher(body: TeacherIn, db: Session = Depends(get_db),
                   _: User = Depends(admin_only)):
    """新建讲师。

    权限：仅管理员。
    参数：body 为 TeacherIn（讲师资料）。
    判重（审计#28）：同名讲师已存在则 400，避免连点建出重复档案。
    返回：新建讲师的 TeacherOut。
    """
    if db.query(Teacher).filter(Teacher.name == body.name).first():
        raise HTTPException(status_code=400,
                            detail=f"已存在同名讲师「{body.name}」，请勿重复创建")
    t = Teacher(**body.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


# 接口：PUT /api/admin/teachers/{teacher_id} —— 仅管理员
@router.put("/teachers/{teacher_id}", response_model=TeacherOut)
def update_teacher(teacher_id: int, body: TeacherIn, db: Session = Depends(get_db),
                   _: User = Depends(admin_only)):
    """修改讲师资料（按请求体字段整体覆盖）。

    权限：仅管理员。
    参数：路径参数 teacher_id；body 为 TeacherIn。
    返回：更新后的 TeacherOut；讲师不存在返回 404。
    """
    t = db.get(Teacher, teacher_id)
    if not t:
        raise HTTPException(status_code=404, detail="讲师不存在")
    for f, v in body.model_dump().items():
        setattr(t, f, v)
    db.commit()
    db.refresh(t)
    return t


# 接口：DELETE /api/admin/teachers/{teacher_id} —— 仅管理员
@router.delete("/teachers/{teacher_id}")
def delete_teacher(teacher_id: int, db: Session = Depends(get_db),
                   _: User = Depends(admin_only)):
    """删除讲师。

    权限：仅管理员。
    返回：{"msg": "已删除"}；讲师不存在返回 404；
    名下仍有课程时返回 400 拒绝删除（避免课程失去讲师关联）。
    """
    t = db.get(Teacher, teacher_id)
    if not t:
        raise HTTPException(status_code=404, detail="讲师不存在")
    # 删除前先查关联：有课程挂在这位讲师名下就不许删
    if db.query(Course).filter(Course.teacher_id == teacher_id).first():
        raise HTTPException(status_code=400, detail="该讲师名下有课程，不能删除")
    db.delete(t)
    db.commit()
    return {"msg": "已删除"}


# ---- 用户管理 ----
# 接口：GET /api/admin/users —— 仅管理员（服务端分页，审计#29）
@router.get("/users")
def list_users(role: Optional[str] = None, keyword: Optional[str] = None,
               page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """用户列表（服务端分页）：可按角色筛选、按用户名/昵称关键词模糊搜索。

    权限：仅管理员。
    参数：role 可选角色过滤；keyword 可选关键词；page/size 分页
    （此前无分页整表返回，数据量大时前端一次渲染不动，审计#29）。
    返回：{"total", "page", "size", "items": [UserOut]}。
    """
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    if keyword:
        q = q.filter(User.username.like(f"%{keyword}%") |
                     User.nickname.like(f"%{keyword}%"))
    total = q.count()
    users = q.order_by(User.id).offset((page - 1) * size).limit(size).all()
    return {"total": total, "page": page, "size": size,
            "items": [UserOut.model_validate(u) for u in users]}


# 接口：PUT /api/admin/users/{user_id} —— 仅管理员
@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserAdminIn, db: Session = Depends(get_db),
                admin: User = Depends(admin_only)):
    """管理员修改用户资料，可改昵称/专业/角色/状态（启禁用）/邮箱/电话。

    权限：仅管理员（改角色与禁用账号是管理员专属能力，与 auth 的自助改资料区分）。
    参数：路径参数 user_id；body 为 UserAdminIn，只更新非 None 的字段。
    自保校验（审计#26，此前全无，admin 一次手滑把自己降权+禁用就能锁死全站）：
    - 不能修改自己的 role/status；
    - 不能让系统失去最后一个启用的管理员（降权或禁用最后一名 admin 时拒绝）。
    返回：更新后的 UserOut；用户不存在 404，角色不合法/触发自保返回 400。
    """
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="用户不存在")
    # 角色是权限体系的根，写入前必须白名单校验，防止脏数据造出未知角色
    if body.role not in ("student", "teacher", "admin"):
        raise HTTPException(status_code=400, detail="角色不合法")
    if user_id == admin.id and (body.role != admin.role or body.status != admin.status):
        raise HTTPException(status_code=400, detail="不能修改自己的角色或状态")
    demoting = body.role != "admin" or body.status != 1
    if u.role == "admin" and u.status == 1 and demoting:
        others = (db.query(User).filter(User.role == "admin", User.status == 1,
                                        User.id != u.id).count())
        if others == 0:
            raise HTTPException(status_code=400,
                                detail="系统至少保留一名启用的管理员")
    for f in ("nickname", "major", "role", "status", "email", "phone"):
        v = getattr(body, f)
        if v is not None:
            setattr(u, f, v)
    db.commit()
    db.refresh(u)
    return u


# 接口：POST /api/admin/users/{user_id}/reset-password —— 仅管理员
@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, body: ResetPasswordIn,
                   db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """管理员重置密码（忘记密码的兜底通道）。
    TODO: 邮件找回自助流程后续接入邮件服务后补。

    权限：仅管理员。与 auth 的自助改密不同，这里不需要校验原密码，
    是用户彻底忘记密码时的兜底通道。新密码同样只存哈希。
    返回：{"msg": "密码已重置"}；用户不存在返回 404。
    """
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="用户不存在")
    u.password_hash = hash_password(body.new_password)
    # 令牌版本 +1：重置后该用户此前签发的令牌全部失效（审计#1）
    u.token_version = (u.token_version or 0) + 1
    db.commit()
    return {"msg": "密码已重置"}


# ---- 课程上下架 ----
# 接口：GET /api/admin/teacher-applications —— 仅管理员（教师身份申请列表，服务端分页）
@router.get("/teacher-applications")
def list_teacher_applications(status: str = "pending",
                              page: int = Query(1, ge=1),
                              size: int = Query(20, ge=1, le=100),
                              db: Session = Depends(get_db),
                              _: User = Depends(require_roles("admin"))):
    """按申请状态列出教师身份申请，默认只看待审核（pending）。

    参数：status 可取 pending/approved/rejected，非法值返回 400；
    page/size 分页（与用户列表同一约定）。
    返回：{"total", "page", "size", "items": [UserOut]}，按申请时间倒序，
    最新申请排在最前。
    """
    if status not in ("pending", "approved", "rejected"):
        raise HTTPException(status_code=400, detail="status 只能是 pending/approved/rejected")
    q = db.query(User).filter(User.role_apply_status == status)
    total = q.count()
    users = (q.order_by(User.role_apply_at.desc(), User.id.desc())
             .offset((page - 1) * size).limit(size).all())
    return {"total": total, "page": page, "size": size,
            "items": [UserOut.model_validate(u) for u in users]}


# 接口：PUT /api/admin/teacher-applications/{user_id}/review —— 仅管理员
@router.put("/teacher-applications/{user_id}/review", response_model=UserOut)
def review_teacher_application(user_id: int, body: ReviewIn,
                               db: Session = Depends(get_db),
                               _: User = Depends(require_roles("admin"))):
    """审核一条教师身份申请：通过 → 角色改 teacher 并自动建讲师档案；拒绝 → 记录结论。

    参数：body 为 ReviewIn（status 只接受 通过/拒绝，review_remark 可选）。
    终态保护：只有 pending 的申请可审核，已处理过的重复提交返回 400。
    通过时若该用户尚无绑定的讲师档案，自动以昵称（缺省用用户名）建一份，
    保证新教师登录后能立刻建课；同名档案已存在时以「昵称（用户名）」避让。
    通知联动：无论通过或拒绝，都给申请人写一条「系统」站内通知（含审核备注）。
    返回：更新后的 UserOut；用户不存在 404。
    """
    if body.status not in ("通过", "拒绝"):
        raise HTTPException(status_code=400, detail="审核结论只能是 通过 或 拒绝")
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="用户不存在")
    if u.role_apply_status != "pending":
        raise HTTPException(status_code=400, detail="该申请已审核处理，不能重复审核")
    remark = (body.review_remark or "").strip()
    if body.status == "通过":
        u.role = "teacher"
        u.role_apply_status = "approved"
        if not db.query(Teacher).filter(Teacher.user_id == u.id).first():
            name = u.nickname or u.username
            if db.query(Teacher).filter(Teacher.name == name).first():
                name = f"{name}（{u.username}）"
            db.add(Teacher(name=name, user_id=u.id))
        title = "教师身份申请已通过"
        content = "恭喜，您的教师身份申请已审核通过，现在起可以创建课程了。"
    else:
        u.role_apply_status = "rejected"
        title = "教师身份申请未通过"
        content = "很抱歉，您的教师身份申请本次未获通过，可完善资料后重新申请。"
    if remark:
        content += f"管理员备注：{remark}"
    db.add(Notification(user_id=u.id, type="系统", title=title, content=content))
    db.commit()
    db.refresh(u)
    return u


# 接口：PUT /api/admin/courses/{course_id}/shelf —— admin 或 teacher
@router.put("/courses/{course_id}/shelf")
def shelf_course(course_id: int, body: ShelfIn, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("admin", "teacher"))):
    """课程上架/下架：把课程 status 置为 1（上架）或 0（下架）。

    权限：admin 或 teacher；teacher 只能上下架自己名下课程（审计#20）。
    参数：body 为 ShelfIn（status 布尔值）。
    状态流转说明：下架后普通用户在课程列表/详情侧不可见（列表默认只查
    status==1），但数据不删除，可随时重新上架。
    返回：{"msg", "status"}；课程不存在返回 404，非本人课程返回 403。
    """
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(status_code=404, detail="课程不存在")
    assert_course_owner(db, user, c)
    c.status = 1 if body.status else 0
    db.commit()
    return {"msg": "已上架" if c.status else "已下架", "status": c.status}


# ---- 订单管理 ----
# 接口：GET /api/admin/orders —— 仅管理员（服务端分页，审计#29）
@router.get("/orders")
def list_orders(status: Optional[str] = None,
                page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                db: Session = Depends(get_db),
                _: User = Depends(admin_only)):
    """全部课程订单列表（按下单时间倒序，服务端分页），可按订单状态筛选。

    权限：仅管理员（这里看的是全站订单，与学生端「我的订单」区分）。
    参数：status 可选，取值为待支付/已支付/已取消/已退款之一；page/size 分页。
    返回：{"total", "page", "size", "items": [OrderOut]}，每条回填课程标题。
    """
    q = db.query(CourseOrder)
    if status:
        q = q.filter(CourseOrder.status == status)
    total = q.count()
    out = []
    for o in (q.order_by(CourseOrder.created_at.desc())
              .offset((page - 1) * size).limit(size).all()):
        x = OrderOut.model_validate(o)
        x.course_title = o.course.title if o.course else None
        out.append(x)
    return {"total": total, "page": page, "size": size, "items": out}


# 订单合法流转表（审计#10）：终态（已取消/已退款）不可再流转，
# 待支付不能直跳已退款——此前自由下拉改状态导致「退款了照样学、付了钱没课」
_ORDER_TRANSITIONS = {
    "待支付": {"已支付", "已取消"},
    "已支付": {"已退款"},
    "已取消": set(),
    "已退款": set(),
}


# 接口：PUT /api/admin/orders/{order_id} —— 仅管理员
@router.put("/orders/{order_id}", response_model=OrderOut)
def update_order(order_id: int, body: OrderStatusIn, db: Session = Depends(get_db),
                 _: User = Depends(admin_only)):
    """管理员修改订单状态，并联动学习记录（审计#10）。

    权限：仅管理员。参数：body 为 OrderStatusIn。
    流转规则：按 _ORDER_TRANSITIONS 白名单校验，非法流转 400；
    改为同一状态视为无操作直接返回。
    联动：→已支付时补建学习记录（或解冻已冻结记录）并补 paid_at；
    已支付→已退款时把学习记录冻结（进度保留、不可继续学习/评论），
    课程在学人数同步回退。此前只改状态字段，两套账完全脱节。
    返回：更新后的 OrderOut（含课程标题）；订单不存在 404。
    """
    o = db.get(CourseOrder, order_id)
    if not o:
        raise HTTPException(status_code=404, detail="订单不存在")
    if body.status not in _ORDER_TRANSITIONS:
        raise HTTPException(status_code=400, detail="订单状态不合法")
    if body.status == o.status:
        x = OrderOut.model_validate(o)
        x.course_title = o.course.title if o.course else None
        return x
    if body.status not in _ORDER_TRANSITIONS[o.status]:
        raise HTTPException(
            status_code=400,
            detail=f"订单状态不能从「{o.status}」直接变为「{body.status}」")
    old = o.status
    o.status = body.status
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == o.user_id,
        LearnRecord.course_id == o.course_id).first()
    course = db.get(Course, o.course_id)
    if body.status == "已支付":
        o.paid_at = o.paid_at or datetime.now()
        if not rec:
            db.add(LearnRecord(user_id=o.user_id, course_id=o.course_id))
            if course:
                course.learner_count += 1
        elif rec.status == "已冻结":
            rec.status = "学习中"  # 重新支付成功，解冻原有进度
    elif body.status == "已退款" and old == "已支付":
        if rec and rec.status != "已冻结":
            rec.status = "已冻结"
            if course:
                course.learner_count = max(0, course.learner_count - 1)
    db.commit()
    db.refresh(o)
    x = OrderOut.model_validate(o)
    x.course_title = o.course.title if o.course else None
    return x


# ---- 职位上下架 ----
# 接口：PUT /api/admin/jobs/{job_id}/shelf —— admin 或 teacher
@router.put("/jobs/{job_id}/shelf")
def shelf_job(job_id: int, body: ShelfIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles("admin", "teacher"))):
    """职位上架/下架：把职位 status 置为 1（上架）或 0（下架）。

    权限：admin 或 teacher；teacher 只能上下架自己发布的职位（审计#20）。
    参数：body 为 ShelfIn（status 布尔值）。
    下架后职位列表默认不可见，且不可再投递（投递接口会校验 status）。
    返回：{"msg", "status"}；职位不存在返回 404，非本人职位返回 403。
    """
    j = db.get(Job, job_id)
    if not j:
        raise HTTPException(status_code=404, detail="职位不存在")
    assert_job_owner(user, j)
    j.status = 1 if body.status else 0
    db.commit()
    return {"msg": "已上架" if j.status else "已下架", "status": j.status}


# ---- 职位申请审核 ----
def _assert_application_scope(db: Session, user: User, job_id: int):
    """教师审核范围校验：teacher 只能审核投递到自己发布职位的申请（审计#20）。"""
    if user.role != "teacher":
        return
    job = db.get(Job, job_id)
    if not job or job.created_by != user.id:
        raise HTTPException(status_code=403, detail="只能审核投递到自己职位的申请")


# 接口：GET /api/admin/applications —— admin 或 teacher（教师限本人职位，服务端分页，审计#29）
@router.get("/applications")
def list_applications(status: Optional[str] = None,
                      job_id: Optional[int] = None,
                      page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                      db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin", "teacher"))):
    """职位申请列表（按申请时间倒序，服务端分页），可按审核状态、职位筛选。

    权限：admin 或 teacher。数据范围（审计#20，此前只有 admin 能看，
    教师发布了职位却看不到投递人）：teacher 只看投递到自己发布职位的
    申请，admin 看全部。参数：status、job_id 均为可选过滤条件；page/size 分页。
    返回：{"total", "page", "size", "items": [ApplicationOut]}。
    """
    q = db.query(JobApplication)
    if user.role == "teacher":
        own_job_ids = [j.id for j in db.query(Job.id).filter(
            Job.created_by == user.id).all()]
        q = q.filter(JobApplication.job_id.in_(own_job_ids))
    if status:
        q = q.filter(JobApplication.status == status)
    if job_id:
        q = q.filter(JobApplication.job_id == job_id)
    total = q.count()
    apps = (q.order_by(JobApplication.created_at.desc())
            .offset((page - 1) * size).limit(size).all())
    return {"total": total, "page": page, "size": size,
            "items": [application_out(a) for a in apps]}


# 接口：PUT /api/admin/applications/{app_id}/review —— admin 或 teacher（教师限本人职位）
@router.put("/applications/{app_id}/review", response_model=ApplicationOut)
def review_application(app_id: int, body: ReviewIn, db: Session = Depends(get_db),
                       user: User = Depends(require_roles("admin", "teacher"))):
    """审核一条职位申请：把状态改为通过/拒绝/待定，并记录审核备注。

    权限：admin 或 teacher；teacher 只能审核自己职位的申请（审计#20）。
    参数：body 为 ReviewIn（status、review_remark）。
    终态锁定（审计#23）：通过/拒绝为终审结论，落定后不能再改判
    （此前可无限横跳且无记录）；待审核/待定可继续流转。
    通知联动（审计#23）：结论发生变化时给申请人写一条站内通知
    （类型「就业」，关联到职位可点击跳转），不再让学生自己去列表里刷。
    非法状态返回 400，申请不存在 404，非本人职位 403，终审改判 400。
    返回：审核后的 ApplicationOut。
    """
    # 先校验状态合法性再查记录，非法请求不必落库查询
    if body.status not in ("通过", "拒绝", "待定"):
        raise HTTPException(status_code=400, detail="审核状态须为 通过/拒绝/待定")
    a = db.get(JobApplication, app_id)
    if not a:
        raise HTTPException(status_code=404, detail="申请不存在")
    _assert_application_scope(db, user, a.job_id)
    if a.status in ("通过", "拒绝") and body.status != a.status:
        raise HTTPException(
            status_code=400,
            detail=f"该申请已终审为「{a.status}」，不能再变更结论")
    changed = body.status != a.status
    a.status = body.status
    a.review_remark = body.review_remark
    if changed:
        job = db.get(Job, a.job_id)
        title = f"职位申请审核结果：{job.title if job else '职位'}"
        content = (f"你投递的《{job.title if job else ''} · "
                   f"{job.company_name if job else ''}》审核结果为「{body.status}」。"
                   + (f"审核评语：{body.review_remark}" if body.review_remark else ""))
        db.add(Notification(user_id=a.user_id, type="就业", title=title,
                            content=content, related_type="job",
                            related_id=a.job_id))
    db.commit()
    db.refresh(a)
    return application_out(a)
