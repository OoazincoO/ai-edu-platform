"""学习提醒（站内通知）— 阶段 E。

生成逻辑由 generate_notifications_for_user() 实现（与触发方式解耦）。
触发方式（审计#25 后）：①后端启动的定时线程周期扫描全体用户（main.py）；
②用户查通知列表时自动为本人扫描一次；③手动接口 POST /generate 保留。
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Course, Favorite, LearnRecord, Notification, User
from ..schemas import NotificationOut
from ..security import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["学习提醒"])

# 学习停滞判定阈值：学习记录超过 7 天未更新且未学完，才生成停滞提醒
STALE_DAYS = 7


def _add_if_new(db: Session, user_id: int, type_: str, title: str, content: str,
                created: list, related_type: str = None, related_id: int = None):
    """同类（同 type+title）未读通知已存在则去重跳过。

    辅助函数（非接口）：新建一条通知并追加到 created 收集列表。
    去重口径只看「未读」的同类通知——用户读过之后，下次扫描仍可再次提醒。
    这里只 flush 不 commit，事务由调用方 generate_notifications_for_user 统一提交。
    related_type/related_id 记录关联课程/职位，前端点击通知可直接跳转（审计#25）。
    """
    exists = (db.query(Notification)
              .filter(Notification.user_id == user_id,
                      Notification.type == type_,
                      Notification.title == title,
                      Notification.is_read == False)  # noqa: E712
              .first())
    if exists:
        return
    n = Notification(user_id=user_id, type=type_, title=title, content=content,
                     related_type=related_type, related_id=related_id)
    db.add(n)
    db.flush()
    created.append(n)


def generate_notifications_for_user(db: Session, user: User) -> list:
    """扫描单个用户的学习/收藏数据，生成提醒通知，返回本次新建的通知列表。

    规则：
    1. 学习计划停滞：学习记录 ≥7 天未更新且未学完（progress<100）→「计划到期」类提醒。
    2. 收藏课程更新：收藏的课程在收藏之后被编辑过（以 Course.updated_at
       晚于收藏时间判定；审计#25 修正——此前用 created_at 代理，课程必然
       先于收藏存在，该规则永不成立）→「课程更新」类提醒。
    3. 同方向新课：与收藏课程同技术方向（direction，缺失时退到 tech_system）、
       在收藏之后上架的新课程 →「课程更新」类新课推荐提醒。
    同类未读通知去重，不重复生成；通知均带关联课程 id 供点击跳转。
    """
    now = datetime.now()
    created: list = []

    # 1. 学习停滞
    stale_before = now - timedelta(days=STALE_DAYS)
    records = (db.query(LearnRecord)
               .filter(LearnRecord.user_id == user.id,
                       LearnRecord.progress < 100,
                       LearnRecord.updated_at <= stale_before)
               .all())
    for rec in records:
        course = rec.course
        if not course:
            continue
        days = (now - rec.updated_at).days if rec.updated_at else STALE_DAYS
        _add_if_new(
            db, user.id, "计划到期",
            f"学习计划停滞提醒：《{course.title}》",
            f"你学习的《{course.title}》已 {days} 天没有更新进度，当前进度 "
            f"{int(rec.progress)}%。建议今天抽 20 分钟继续学习，避免计划停滞。",
            created, related_type="course", related_id=course.id)

    # 2 & 3. 收藏课程更新 / 同方向新课
    favs = (db.query(Favorite)
            .filter(Favorite.user_id == user.id, Favorite.target_type == "course")
            .all())
    for fav in favs:
        course = db.get(Course, fav.target_id)
        if not course:
            continue
        if course.updated_at and fav.created_at and course.updated_at > fav.created_at:
            _add_if_new(
                db, user.id, "课程更新",
                f"收藏课程更新提醒：《{course.title}》",
                f"你收藏的《{course.title}》在你收藏之后有内容更新，去看看新章节吧。",
                created, related_type="course", related_id=course.id)
        # 同方向新课（收藏之后上架）
        q = db.query(Course).filter(Course.status == 1, Course.id != course.id)
        if course.direction:
            q = q.filter(Course.direction == course.direction)
        elif course.tech_system:
            q = q.filter(Course.tech_system == course.tech_system)
        else:
            continue
        if fav.created_at:
            q = q.filter(Course.created_at > fav.created_at)
        for new_course in q.order_by(Course.created_at.desc()).limit(3).all():
            _add_if_new(
                db, user.id, "课程更新",
                f"新课推荐：《{new_course.title}》",
                f"与你收藏的《{course.title}》同方向的新课《{new_course.title}》已上架，"
                f"讲师 {new_course.teacher.name if new_course.teacher else ''}，去了解一下吧。",
                created, related_type="course", related_id=new_course.id)

    db.commit()
    for n in created:
        db.refresh(n)
    return created


@router.get("", response_model=dict)
def my_notifications(page: int = Query(1, ge=1),
                     size: int = Query(20, ge=1, le=100),
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """我的通知：分页列表（最新在前）+ 未读数。

    接口：GET /api/notifications
    权限：需登录；数据范围严格限定当前用户（按 user_id 过滤）。
    自动触发（审计#25）：查列表前先为当前用户跑一次生成扫描（已有去重，
    不会刷屏）——此前只能手动点「扫描」才生成，提醒名不副实；此外后端
    启动后还有定时线程对全体用户周期扫描（见 main.py）。
    参数：page/size 分页。返回：{"total", "page", "size",
    "unread_count", "items"}，未读数基于同一查询追加 is_read=False 过滤统计。
    """
    generate_notifications_for_user(db, user)
    q = db.query(Notification).filter(Notification.user_id == user.id)
    total = q.count()
    unread = q.filter(Notification.is_read == False).count()  # noqa: E712
    items = (q.order_by(Notification.created_at.desc(), Notification.id.desc())
             .offset((page - 1) * size).limit(size).all())
    return {"total": total, "page": page, "size": size, "unread_count": unread,
            "items": [NotificationOut.model_validate(n) for n in items]}


@router.post("/generate", response_model=dict)
def generate(user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """手动触发一次提醒扫描（模拟定时任务）。

    接口：POST /api/notifications/generate
    权限：需登录；只扫描当前用户自己的学习/收藏数据。
    生产环境：用 APScheduler / cron 定时遍历用户调用
    generate_notifications_for_user(db, user) 即可，逻辑与本接口完全共用。
    返回：{"created": 本次新建条数, "unread_count": 当前未读总数,
    "items": 本次新建的通知列表}。
    """
    created = generate_notifications_for_user(db, user)
    unread = (db.query(Notification)
              .filter(Notification.user_id == user.id,
                      Notification.is_read == False)  # noqa: E712
              .count())
    return {"created": len(created), "unread_count": unread,
            "items": [NotificationOut.model_validate(n) for n in created]}


# 接口：PUT /api/notifications/read-all —— 需登录
@router.put("/read-all", response_model=dict)
def read_all(user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """把当前用户的全部未读通知一次性标为已读。

    权限：需登录；更新范围限定当前用户且仅未读记录（批量 update，
    synchronize_session=False 走 SQL 层更新）。返回实际更新条数与
    unread_count=0。注意本路由须声明在 /{notification_id}/read 之前，
    避免 "read-all" 被当成 notification_id 匹配。
    """
    updated = (db.query(Notification)
               .filter(Notification.user_id == user.id,
                       Notification.is_read == False)  # noqa: E712
               .update({"is_read": True}, synchronize_session=False))
    db.commit()
    return {"updated": updated, "unread_count": 0}


# 接口：PUT /api/notifications/{notification_id}/read —— 需登录
@router.put("/{notification_id}/read", response_model=NotificationOut)
def read_one(notification_id: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """把单条通知标为已读。

    权限：需登录，且通知必须属于当前用户——他人的通知与不存在统一
    返回 404，不泄露通知是否存在。返回：更新后的 NotificationOut。
    """
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(status_code=404, detail="通知不存在")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return n
