"""实习就业模块（路由前缀 /api/jobs）。

负责职位（实习岗位）的浏览与管理：职位列表筛选/搜索/分页、
职位分类取值、职位详情（含当前用户的收藏与申请状态）、
职位增删改（teacher/admin，删除仅 admin）、收藏切换与在线投递申请。
另含「我的」系列：我的申请记录、我的收藏职位。
申请的后台审核不在本模块，见 /api/admin/applications。
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Favorite, Job, JobApplication, User
from ..schemas import ApplicationOut, ApplyIn, JobIn, JobOut
from ..security import get_current_user, get_optional_user, require_roles

router = APIRouter(prefix="/api/jobs", tags=["实习就业"])
# 权限依赖快捷方式：职位的写操作（新建/修改）放行教师与管理员
teacher_or_admin = require_roles("teacher", "admin")


def get_job_or_404(db: Session, job_id: int) -> Job:
    """辅助函数：按 id 取职位，取不到统一抛 404「职位不存在」，供多个接口复用。"""
    j = db.get(Job, job_id)
    if not j:
        raise HTTPException(status_code=404, detail="职位不存在")
    return j


def assert_job_owner(user: User, job: Job):
    """教师归属校验：teacher 只能操作自己发布的职位（created_by），非本人 403（审计#20）。

    admin 不受限；历史职位 created_by 为空时视为无归属，教师不可操作。
    """
    if user.role == "teacher" and job.created_by != user.id:
        raise HTTPException(status_code=403, detail="只能操作自己发布的职位")


def application_out(a: JobApplication) -> ApplicationOut:
    """辅助函数：把职位申请转成输出结构，并回填职位标题与公司名。

    申请记录本身只存 job_id，前端展示需要职位名/公司名，故从关联对象
    a.job 上取值；职位已被删除时为 None。本函数也被 admin 模块导入复用。
    """
    out = ApplicationOut.model_validate(a)
    out.job_title = a.job.title if a.job else None
    out.company_name = a.job.company_name if a.job else None
    return out


@router.get("", response_model=dict)
def list_jobs(
    category: Optional[str] = None,
    keyword: Optional[str] = None,
    city: Optional[str] = None,
    sort_by: str = Query("created_at", pattern="^(created_at)$"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    include_offline: bool = False,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    """职位列表：按分类/城市筛选，按岗位名/公司名关键词搜索。

    接口：GET /api/jobs
    权限：公开（登录与否均可；登录信息仅用于判断能否看下架职位）。
    参数：category 分类、city 城市、keyword 关键词（岗位名/公司名）、
    page/size 分页；include_offline 仅对 admin/teacher 生效。
    返回：{"total", "page", "size", "items"}，items 为 JobOut 列表。
    """
    q = db.query(Job)
    # 数据范围控制：默认只看上架职位（status==1）；
    # 只有 admin/teacher 且显式传 include_offline=true 时才放行下架职位
    if not (include_offline and user and user.role in ("admin", "teacher")):
        q = q.filter(Job.status == 1)
    if category:
        q = q.filter(Job.category == category)
    if city:
        q = q.filter(Job.city == city)
    if keyword:
        q = q.filter(or_(Job.title.like(f"%{keyword}%"),
                         Job.company_name.like(f"%{keyword}%")))
    total = q.count()
    items = (q.order_by(Job.created_at.desc())
             .offset((page - 1) * size).limit(size).all())
    return {"total": total, "page": page, "size": size,
            "items": [JobOut.model_validate(j) for j in items]}


# 接口：GET /api/jobs/categories —— 公开
@router.get("/categories")
def job_categories(db: Session = Depends(get_db)):
    """职位分类取值列表（供前端筛选下拉使用）。

    权限：公开。取值来自数据库现有职位的分类去重，不写死枚举。
    返回：{"categories": [...]}。
    """
    rows = db.query(Job.category).distinct().all()
    return {"categories": sorted({r[0] for r in rows if r[0]})}


# 接口：GET /api/jobs/my/applications —— 需登录
@router.get("/my/applications", response_model=list[ApplicationOut])
def my_applications(user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """我的职位申请记录（按申请时间倒序）。

    权限：需登录；数据范围严格限定为当前用户自己的申请
    （按 user_id 过滤），不会看到他人的申请。
    返回：ApplicationOut 列表（含职位标题、公司名与审核状态）。
    """
    apps = (db.query(JobApplication).filter(JobApplication.user_id == user.id)
            .order_by(JobApplication.created_at.desc()).all())
    return [application_out(a) for a in apps]


# 接口：GET /api/jobs/my/favorites —— 需登录
@router.get("/my/favorites", response_model=list[JobOut])
def my_favorite_jobs(user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """我收藏的职位列表（按收藏时间倒序）。

    权限：需登录；只查当前用户 target_type="job" 的收藏记录，
    再逐条取职位；职位已被删除的收藏会被过滤掉，不返回空壳。
    返回：JobOut 列表。
    """
    favs = (db.query(Favorite)
            .filter(Favorite.user_id == user.id, Favorite.target_type == "job")
            .order_by(Favorite.created_at.desc()).all())
    return [j for j in (db.get(Job, f.target_id) for f in favs) if j]


# 接口：GET /api/jobs/{job_id} —— 公开，登录后附带个人状态
@router.get("/{job_id}")
def job_detail(job_id: int, db: Session = Depends(get_db),
               user: Optional[User] = Depends(get_optional_user)):
    """职位详情。

    权限：公开。未登录时只返回职位本身，is_favorite=False、
    my_application=None；登录后额外查当前用户对该职位的收藏状态
    与本人申请记录（数据范围限定当前用户）。
    返回：{"job": JobOut, "is_favorite": bool, "my_application": ApplicationOut|None}；
    职位不存在返回 404。
    """
    j = get_job_or_404(db, job_id)
    result = {"job": JobOut.model_validate(j), "is_favorite": False,
              "my_application": None}
    if user:
        result["is_favorite"] = db.query(Favorite).filter(
            Favorite.user_id == user.id, Favorite.target_type == "job",
            Favorite.target_id == job_id).first() is not None
        app = db.query(JobApplication).filter(
            JobApplication.user_id == user.id,
            JobApplication.job_id == job_id).first()
        if app:
            result["my_application"] = application_out(app)
    return result


# 接口：POST /api/jobs —— teacher 或 admin
@router.post("")
def create_job(body: JobIn, db: Session = Depends(get_db),
               user: User = Depends(teacher_or_admin)):
    """新建职位。

    权限：teacher 或 admin。参数：body 为 JobIn（职位全部字段）。
    发布者记为当前账号（created_by），作为教师归属校验与申请审核范围的依据（审计#20）。
    判重（审计#28）：同公司同名职位已存在则 400，防连点重复建职位。
    返回：新建职位的 JobOut。
    """
    if db.query(Job).filter(Job.title == body.title,
                            Job.company_name == body.company_name).first():
        raise HTTPException(status_code=400,
                            detail=f"「{body.company_name}」已存在同名职位"
                                   f"「{body.title}」，请勿重复创建")
    j = Job(**body.model_dump(), created_by=user.id)
    db.add(j)
    db.commit()
    db.refresh(j)
    return JobOut.model_validate(j)


# 接口：PUT /api/jobs/{job_id} —— teacher 或 admin
@router.put("/{job_id}")
def update_job(job_id: int, body: JobIn, db: Session = Depends(get_db),
               user: User = Depends(teacher_or_admin)):
    """修改职位（按请求体字段整体覆盖）。

    权限：teacher 或 admin；teacher 只能改自己发布的职位（审计#20）。
    返回：更新后的 JobOut；职位不存在返回 404，非本人职位返回 403。
    """
    j = get_job_or_404(db, job_id)
    assert_job_owner(user, j)
    for f, v in body.model_dump().items():
        setattr(j, f, v)
    db.commit()
    db.refresh(j)
    return JobOut.model_validate(j)


# 接口：DELETE /api/jobs/{job_id} —— 仅 admin（比新建/修改更严，教师不能删）
@router.delete("/{job_id}")
def delete_job(job_id: int, db: Session = Depends(get_db),
               _: User = Depends(require_roles("admin"))):
    """删除职位。

    权限：仅管理员。返回：{"msg": "已删除"}；职位不存在返回 404。
    """
    j = get_job_or_404(db, job_id)
    db.delete(j)
    db.commit()
    return {"msg": "已删除"}


# 接口：POST /api/jobs/{job_id}/favorite —— 需登录
@router.post("/{job_id}/favorite")
def favorite_job(job_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """收藏/取消收藏切换（toggle）：已收藏则取消，未收藏则新增。

    权限：需登录；收藏记录归属当前用户。职位不存在返回 404。
    返回：{"is_favorite": bool, "msg": ...} 表示切换后的状态。
    """
    get_job_or_404(db, job_id)
    fav = db.query(Favorite).filter(
        Favorite.user_id == user.id, Favorite.target_type == "job",
        Favorite.target_id == job_id).first()
    if fav:
        db.delete(fav)
        db.commit()
        return {"is_favorite": False, "msg": "已取消收藏"}
    db.add(Favorite(user_id=user.id, target_type="job", target_id=job_id))
    db.commit()
    return {"is_favorite": True, "msg": "已收藏（感兴趣）"}


@router.post("/{job_id}/apply", response_model=ApplicationOut)
def apply_job(job_id: int, body: ApplyIn,
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """在线申请：简历以文本和/或文件 URL 提交。

    接口：POST /api/jobs/{job_id}/apply
    权限：需登录；申请记录归属当前用户。
    校验顺序：职位须上架（下架 400）→ 简历文本与链接至少给一个（都空 400）。
    重复投递口径（审计#22，此前「一投定终身」）：已有申请处于待审核/待定/
    通过时拒绝重复投递（400）；已被「拒绝」的申请允许重新投递——用新简历
    覆盖原记录、状态回到待审核、清空旧评语（唯一约束不变，历史以最新为准）。
    返回：申请的 ApplicationOut。
    """
    j = get_job_or_404(db, job_id)
    if j.status != 1:
        raise HTTPException(status_code=400, detail="职位已下架")
    if getattr(j, "source", "local") != "local":
        raise HTTPException(status_code=400, detail="该岗位为实时同步岗位，请通过原文链接投递")
    if not (body.resume_text or body.resume_url):
        raise HTTPException(status_code=400, detail="请提交简历文本或简历链接")
    existing = db.query(JobApplication).filter(
        JobApplication.user_id == user.id,
        JobApplication.job_id == job_id).first()
    if existing:
        if existing.status != "拒绝":
            raise HTTPException(status_code=400, detail="已申请过该职位，请勿重复申请")
        # 被拒后重新投递：覆盖简历并重置审核状态
        existing.resume_text = body.resume_text
        existing.resume_url = body.resume_url
        existing.status = "待审核"
        existing.review_remark = None
        db.commit()
        db.refresh(existing)
        return application_out(existing)
    a = JobApplication(user_id=user.id, job_id=job_id,
                       resume_text=body.resume_text, resume_url=body.resume_url)
    db.add(a)
    db.commit()
    db.refresh(a)
    return application_out(a)


# 接口：PUT /api/jobs/applications/{app_id}/resume —— 需登录（改自己的简历）
@router.put("/applications/{app_id}/resume", response_model=ApplicationOut)
def update_resume(app_id: int, body: ApplyIn,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """修改自己申请的简历（审计#22：此前简历写错一个字也只能等死）。

    权限：需登录且申请归属当前用户（他人申请按 404 处理）。
    可改时机：申请处于待审核/待定时；已通过/已拒绝的不能直接改——
    已拒绝的请走重新投递（apply 接口），已通过的流程已结束。
    简历文本与链接至少保留一个非空。返回更新后的 ApplicationOut。
    """
    a = db.get(JobApplication, app_id)
    if not a or a.user_id != user.id:
        raise HTTPException(status_code=404, detail="申请不存在")
    if a.status not in ("待审核", "待定"):
        raise HTTPException(
            status_code=400,
            detail=f"申请已「{a.status}」，不能直接修改简历"
                   + ("，可重新投递" if a.status == "拒绝" else ""))
    if not (body.resume_text or body.resume_url):
        raise HTTPException(status_code=400, detail="请提交简历文本或简历链接")
    a.resume_text = body.resume_text
    a.resume_url = body.resume_url
    db.commit()
    db.refresh(a)
    return application_out(a)
