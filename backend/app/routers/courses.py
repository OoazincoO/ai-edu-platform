"""课程模块（路由前缀 /api/courses）。

负责课程的浏览与管理全流程：课程列表多维筛选/搜索/排序/分页、
筛选项取值、课程详情（含目录、讲师、评论及当前用户的收藏与学习状态）、
课程增删改（teacher/admin，删除仅 admin）、收藏切换、
开始学习/选课（免费课直接建学习记录，付费课先建待支付订单）、
模拟支付、学习进度更新与课程评论（评论后重算课程平均分）。
另含「我的」系列：我的学习记录、我的订单、我的收藏课程。
"""
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (ChapterCompletion, Comment, Course, CourseBroadcast,
                      CourseChapter, CourseOrder, Favorite, LearnRecord,
                      Notification, Teacher, User)
from ..schemas import (BroadcastIn, ChapterOut, CommentIn, CommentOut, CourseIn,
                       CourseOut, LearnRecordOut, OrderOut, ProgressIn)
from ..security import get_current_user, get_optional_user, require_roles

router = APIRouter(prefix="/api/courses", tags=["课程"])
# 权限依赖快捷方式：课程的写操作（新建/修改）放行教师与管理员
teacher_or_admin = require_roles("teacher", "admin")


def course_out(c: Course) -> CourseOut:
    """辅助函数：把 Course 模型转成对外输出结构，并补上讲师姓名。

    CourseOut 本身没有讲师姓名（只有 teacher_id），前端列表/详情需要展示
    讲师名，故在此从关联对象 c.teacher 上取值回填；无讲师时为 None。
    """
    out = CourseOut.model_validate(c)
    out.teacher_name = c.teacher.name if c.teacher else None
    return out


def get_course_or_404(db: Session, course_id: int) -> Course:
    """辅助函数：按 id 取课程，取不到统一抛 404「课程不存在」。

    供详情、修改、收藏、选课等多个接口复用，保证不存在时的报错口径一致。
    """
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(status_code=404, detail="课程不存在")
    return c


def my_teacher_profile(db: Session, user: User) -> Optional[Teacher]:
    """辅助函数：取登录账号绑定的讲师档案（Teacher.user_id 关联），未绑定返回 None。

    教师的课程归属都以讲师档案 id 为准（Course.teacher_id 指向讲师表），
    学员名单、归属校验等教师数据范围逻辑共用此函数定位「我名下的课」。
    """
    if user.role != "teacher":
        return None
    return db.query(Teacher).filter(Teacher.user_id == user.id).first()


def normalize_enroll(body: CourseIn):
    """报名方式一致性（建课/改课共用）：按 enroll_mode 归一 is_free/price。

    open 不收费 → is_free=True, price=0；redeem 课程兑换 → is_free=False,
    price=0（凭码报名，不走支付）；paid 收费 → is_free=False, price 取表单
    价格且必须 >0。enroll_mode 未传时按 is_free 推导，兼容旧调用方。
    返回 (enroll_mode, is_free, price)。
    """
    mode = body.enroll_mode or ("open" if body.is_free else "paid")
    if mode == "open":
        return mode, True, 0.0
    if mode == "redeem":
        return mode, False, 0.0
    if not body.price or body.price <= 0:
        raise HTTPException(status_code=400, detail="收费课程的价格必须大于 0")
    return mode, False, float(body.price)


def assert_course_owner(db: Session, user: User, course: Course):
    """教师归属校验：teacher 只能操作自己名下课程，非本人课程 403（审计#20）。

    admin 不受限。教师账号未绑定讲师档案时一律视为无归属、拒绝。
    """
    if user.role != "teacher":
        return
    profile = my_teacher_profile(db, user)
    if not profile or course.teacher_id != profile.id:
        raise HTTPException(status_code=403, detail="只能操作自己名下的课程")


@router.get("", response_model=dict)
def list_courses(
    category: Optional[str] = None,
    kind: Optional[str] = None,
    tech_system: Optional[str] = None,
    direction: Optional[str] = None,
    level: Optional[str] = None,
    is_free: Optional[bool] = None,
    keyword: Optional[str] = None,
    sort_by: str = Query("created_at", pattern="^(created_at|learner_count|rating)$"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    include_offline: bool = False,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    """课程列表：多维筛选 + 排序（上架时间/报名人数/评分）+ 搜索（课程名/讲师名）。
    默认只看上架课程；admin/teacher 带 include_offline=true 可看全部。

    接口：GET /api/courses
    权限：公开（登录与否均可；登录信息仅用于判断能否看下架课程）。
    参数：category/tech_system/direction/level/is_free 多维筛选，keyword 按
    课程名或讲师名模糊搜索，sort_by 排序字段，page/size 分页。
    返回：{"total", "page", "size", "items"}，items 为 CourseOut 列表。
    """
    q = db.query(Course)
    # 数据范围控制：普通访客/学生只能看上架课程（status==1）；
    # 只有 admin/teacher 且显式传 include_offline=true 时才放行下架课程
    if not (include_offline and user and user.role in ("admin", "teacher")):
        q = q.filter(Course.status == 1)
    if category:
        q = q.filter(Course.category == category)
    if kind:
        q = q.filter(Course.kind == kind)
    if tech_system:
        q = q.filter(Course.tech_system == tech_system)
    if direction:
        q = q.filter(Course.direction == direction)
    if level:
        q = q.filter(Course.level == level)
    if is_free is not None:
        q = q.filter(Course.is_free == is_free)
    if keyword:
        q = q.outerjoin(Teacher).filter(
            or_(Course.title.like(f"%{keyword}%"), Teacher.name.like(f"%{keyword}%")))
    total = q.count()
    col = {"created_at": Course.created_at, "learner_count": Course.learner_count,
           "rating": Course.rating}[sort_by]
    items = (q.order_by(col.desc())
             .offset((page - 1) * size).limit(size).all())
    return {"total": total, "page": page, "size": size,
            "items": [course_out(c) for c in items]}


# 接口：GET /api/courses/filters —— 公开
@router.get("/filters")
def course_filters(db: Session = Depends(get_db)):
    """前端筛选下拉用：已有的体系/方向/等级取值。

    权限：公开。返回值全部来自数据库现有课程的去重取值，
    保证下拉选项与实际数据一致，不写死枚举。
    返回：{"categories", "tech_systems", "directions", "levels"} 四组取值列表。
    """
    # 内部小工具：取某列的全部不重复非空值并排序
    def vals(col):
        return sorted({r[0] for r in db.query(col).distinct().all() if r[0]})
    return {
        "categories": vals(Course.category),
        "tech_systems": vals(Course.tech_system),
        "directions": vals(Course.direction),
        "levels": vals(Course.level),
    }


# 接口：GET /api/courses/my/learning —— 需登录
@router.get("/my/learning", response_model=list[LearnRecordOut])
def my_learning(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """我的学习记录（按最近学习时间倒序）。

    权限：需登录；数据范围严格限定当前用户（按 user_id 过滤）。
    返回：LearnRecordOut 列表，额外回填课程标题 course_title。
    """
    recs = (db.query(LearnRecord).filter(LearnRecord.user_id == user.id)
            .order_by(LearnRecord.updated_at.desc()).all())
    out = []
    for r in recs:
        o = LearnRecordOut.model_validate(r)
        o.course_title = r.course.title if r.course else None
        o.teacher_name = r.course.teacher.name if r.course and r.course.teacher else None
        o.cover_url = r.course.cover_url if r.course else None
        out.append(o)
    return out


# 接口：GET /api/courses/my/orders —— 需登录
@router.get("/my/orders", response_model=list[OrderOut])
def my_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """我的课程订单（按下单时间倒序）。

    权限：需登录；数据范围严格限定当前用户（按 user_id 过滤）。
    返回：OrderOut 列表，额外回填课程标题 course_title。
    """
    orders = (db.query(CourseOrder).filter(CourseOrder.user_id == user.id)
              .order_by(CourseOrder.created_at.desc()).all())
    out = []
    for o in orders:
        x = OrderOut.model_validate(o)
        x.course_title = o.course.title if o.course else None
        out.append(x)
    return out


# 接口：GET /api/courses/my/favorites —— 需登录
@router.get("/my/favorites", response_model=list[CourseOut])
def my_favorite_courses(user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """我收藏的课程列表（按收藏时间倒序）。

    权限：需登录；只查当前用户 target_type="course" 的收藏，
    再逐条取课程；课程已被删除的收藏会被过滤掉。
    返回：CourseOut 列表。
    """
    favs = (db.query(Favorite)
            .filter(Favorite.user_id == user.id, Favorite.target_type == "course")
            .order_by(Favorite.created_at.desc()).all())
    return [course_out(c) for c in
            (db.get(Course, f.target_id) for f in favs) if c]


@router.get("/{course_id}")
def course_detail(course_id: int, db: Session = Depends(get_db),
                  user: Optional[User] = Depends(get_optional_user)):
    """课程详情：简介/目录/讲师/评分与评论列表 + 当前用户收藏与学习状态。

    接口：GET /api/courses/{course_id}
    权限：上架课程公开；登录后（可选登录态）额外返回当前用户对本课的收藏状态
    is_favorite 与学习记录 learn_record（数据范围限定当前用户）。下架课程只对
    管理员、本课讲师与已有学习记录的学生可见，其余访问统一按不存在处理，
    避免凭直达链接继续查看已下架课程的目录与内容地址。
    返回：{"course", "teacher", "chapters", "comments",
    "is_favorite", "learn_record"}；课程不存在或下架后无权查看返回 404。
    付费课程未购时额外返回 content_locked=true 且章节的视频/文档地址为空。
    teacher.user_id 是前端判断“本课讲师本人”的依据（教师工具/广播入口），
    必须随详情一并下发。
    """
    c = get_course_or_404(db, course_id)
    if c.status != 1:
        is_owner = bool(user and c.teacher and c.teacher.user_id == user.id)
        is_enrolled = bool(user and db.query(LearnRecord).filter(
            LearnRecord.user_id == user.id,
            LearnRecord.course_id == course_id).first())
        if not (user and (user.role == "admin" or is_owner or is_enrolled)):
            raise HTTPException(status_code=404, detail="课程不存在")
    comments = (db.query(Comment).filter(Comment.course_id == course_id)
                .order_by(Comment.created_at.desc()).all())
    comment_out = []
    for cm in comments:
        o = CommentOut.model_validate(cm)
        o.nickname = cm.user.nickname or cm.user.username if cm.user else None
        comment_out.append(o)
    result = {
        "course": course_out(c),
        "teacher": ({"id": c.teacher.id, "user_id": c.teacher.user_id,
                     "name": c.teacher.name, "title": c.teacher.title,
                     "org": c.teacher.org, "bio": c.teacher.bio,
                     "avatar_url": c.teacher.avatar_url} if c.teacher else None),
        "chapters": [ChapterOut.model_validate(ch) for ch in c.chapters],
        "comments": comment_out,
        "is_favorite": False,
        "learn_record": None,
    }
    if user:
        result["is_favorite"] = db.query(Favorite).filter(
            Favorite.user_id == user.id, Favorite.target_type == "course",
            Favorite.target_id == course_id).first() is not None
        rec = db.query(LearnRecord).filter(
            LearnRecord.user_id == user.id,
            LearnRecord.course_id == course_id).first()
        if rec:
            result["learn_record"] = LearnRecordOut.model_validate(rec)
        # 已学完的章节 id 列表：详情页据此打「已完成」标记（审计#6）
        result["completed_chapter_ids"] = [
            cc.chapter_id for cc in db.query(ChapterCompletion).filter(
                ChapterCompletion.user_id == user.id,
                ChapterCompletion.course_id == course_id).all()]
    else:
        result["completed_chapter_ids"] = []
    # 付费未购锁定：付费课程在付费成功（生成学习记录）前，章节内容不下发——
    # 视频/文档地址一律抹掉，前端只看得到目录标题；管理员与本课讲师不受限。
    locked = False
    if not c.is_free:
        if user is None:
            locked = True
        elif user.role == "admin" or (c.teacher and c.teacher.user_id == user.id):
            locked = False
        else:
            locked = result["learn_record"] is None
    if locked:
        for ch_out in result["chapters"]:
            ch_out.video_url = None
            ch_out.doc_url = None
    result["content_locked"] = locked
    return result


# 接口：GET /api/courses/{course_id}/learners —— teacher（限本人课程）或 admin
@router.get("/{course_id}/learners")
def course_learners(course_id: int, user: User = Depends(teacher_or_admin),
                    db: Session = Depends(get_db)):
    """课程学员名单（审计#19，此前全站没有此接口，教师看不到谁选了自己的课）。

    权限：teacher 或 admin；teacher 只能看自己名下课程（归属校验复用
    assert_course_owner），admin 不限。
    返回：{"course_id", "course_title", "total", "items"}，items 含学员
    昵称/账号/进度/学习时长/状态/最近学习时间，按最近学习倒序。
    """
    c = get_course_or_404(db, course_id)
    assert_course_owner(db, user, c)
    recs = (db.query(LearnRecord).filter(LearnRecord.course_id == course_id)
            .order_by(LearnRecord.updated_at.desc()).all())
    items = []
    for r in recs:
        stu = db.get(User, r.user_id)
        items.append({
            "user_id": r.user_id,
            "username": stu.username if stu else None,
            "nickname": (stu.nickname or stu.username) if stu else None,
            "progress": r.progress, "study_minutes": r.study_minutes,
            "status": r.status, "last_chapter_id": r.last_chapter_id,
            "updated_at": r.updated_at,
        })
    return {"course_id": course_id, "course_title": c.title,
            "total": len(items), "items": items}


def broadcast_out(db: Session, b: CourseBroadcast) -> dict:
    """广播记录输出：附已读数（按通知行 broadcast_id + is_read 统计）。"""
    read_count = (db.query(Notification)
                  .filter(Notification.broadcast_id == b.id,
                          Notification.is_read == True)  # noqa: E712
                  .count())
    return {
        "id": b.id, "course_id": b.course_id, "teacher_id": b.teacher_id,
        "teacher_name": _student_display(db, b.teacher_id),
        "title": b.title, "content": b.content,
        "recipient_count": b.recipient_count, "read_count": read_count,
        "created_at": b.created_at,
    }


def _student_display(db: Session, user_id: int):
    u = db.get(User, user_id)
    return (u.nickname or u.username) if u else None


# 接口：POST /api/courses/{course_id}/broadcast —— 本课教师或 admin
@router.post("/{course_id}/broadcast", response_model=dict)
def send_broadcast(course_id: int, body: BroadcastIn,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """课程广播：给本课全部有学习记录的学生各发一条站内通知。

    权限：学生 403；教师限自己名下课程（assert_course_owner），admin 不限。
    通知 type=课程广播、related 指向本课（点击跳课程详情）；广播本身落
    CourseBroadcast 留痕（含接收人数），通知行以 broadcast_id 指回以便
    统计已读。本课暂无学生时 recipient_count=0，仍算发送成功。
    """
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能发送课程广播")
    c = get_course_or_404(db, course_id)
    assert_course_owner(db, user, c)
    b = CourseBroadcast(course_id=c.id, teacher_id=user.id, title=body.title,
                        content=body.content, recipient_count=0)
    db.add(b)
    db.flush()  # 先拿到广播 id，通知行要以 broadcast_id 指回
    uids = [r.user_id for r in db.query(LearnRecord).filter(
        LearnRecord.course_id == c.id)]
    for uid in uids:
        db.add(Notification(user_id=uid, type="课程广播", title=body.title,
                            content=body.content, broadcast_id=b.id,
                            related_type="course", related_id=c.id))
    b.recipient_count = len(uids)
    db.commit()
    db.refresh(b)
    return broadcast_out(db, b)


# 接口：GET /api/courses/{course_id}/broadcasts —— 本课教师或 admin
@router.get("/{course_id}/broadcasts", response_model=dict)
def list_broadcasts(course_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """本课广播历史（倒序）：含接收人数与已读数。权限同发送接口。"""
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能查看课程广播记录")
    c = get_course_or_404(db, course_id)
    assert_course_owner(db, user, c)
    rows = (db.query(CourseBroadcast).filter(CourseBroadcast.course_id == c.id)
            .order_by(CourseBroadcast.created_at.desc(),
                      CourseBroadcast.id.desc()).all())
    return {"course_id": c.id, "total": len(rows),
            "items": [broadcast_out(db, b) for b in rows]}


# 接口：POST /api/courses —— teacher 或 admin
@router.post("")
def create_course(body: CourseIn, db: Session = Depends(get_db),
                  user: User = Depends(teacher_or_admin)):
    """新建课程（含章节目录）。

    权限：teacher 或 admin。参数：body 为 CourseIn（含 chapters 章节列表）。
    讲师必须真实存在（teacher_id 无效返回 400）；免费课价格强制归零，
    避免「免费但带价」的脏数据。
    归属（审计#20）：teacher 只能以自己绑定的讲师档案名义建课，
    不能替别的讲师建课；admin 不限。返回：新建课程的 CourseOut。
    """
    if not db.get(Teacher, body.teacher_id):
        raise HTTPException(status_code=400, detail="讲师不存在")
    # 判重（审计#28）：同名课程已存在则拒绝，防连点/误操作建出重复课程
    if db.query(Course).filter(Course.title == body.title).first():
        raise HTTPException(status_code=400,
                            detail=f"已存在同名课程《{body.title}》，请勿重复创建")
    if user.role == "teacher":
        profile = my_teacher_profile(db, user)
        if not profile:
            raise HTTPException(status_code=403, detail="教师账号未绑定讲师档案")
        if body.teacher_id != profile.id:
            raise HTTPException(status_code=403, detail="教师只能为自己名下建课")
    enroll_mode, is_free, price = normalize_enroll(body)
    c = Course(
        title=body.title, category=body.category, tech_system=body.tech_system,
        direction=body.direction, level=body.level, kind=body.kind,
        enroll_mode=enroll_mode, is_free=is_free, price=price,
        cover_url=body.cover_url,
        intro=body.intro, teacher_id=body.teacher_id,
    )
    db.add(c)
    # 先 flush 拿到课程自增 id，章节要靠这个 id 关联；课程与章节最后一次 commit 同事务落库
    db.flush()
    for ch in body.chapters:
        db.add(CourseChapter(course_id=c.id, title=ch.title, sort=ch.sort,
                             duration_minutes=ch.duration_minutes,
                             video_url=ch.video_url, doc_url=ch.doc_url))
    db.commit()
    db.refresh(c)
    return course_out(c)


# 接口：PUT /api/courses/{course_id} —— teacher 或 admin
@router.put("/{course_id}")
def update_course(course_id: int, body: CourseIn, db: Session = Depends(get_db),
                  user: User = Depends(teacher_or_admin)):
    """修改课程基本信息；显式传了 chapters 时按全量目录更新（审计#5 重做）。

    权限：teacher 或 admin。免费课价格同样强制归零。
    归属（审计#20）：teacher 只能改自己名下课程，且不能把讲师改成别人；
    admin 不限（改讲师前校验目标讲师存在）。
    章节更新策略（原「整表替换」已废弃，它会让章节 id 全变、学生续学定位悬空）：
    - 请求体没带 chapters 字段 → 完全不动目录；
    - 带了 chapters → 视为期望的全量目录：带 id 的章节原地更新（id 保留），
      无 id 的新建，不在列表里的旧章节才删除；
    - 缩减保护：新目录不足旧目录一半且未带 confirm_shrink → 400 拒绝，
      防止「编辑时没回填、随手保存」把整门课目录静默清空；
    - 删除章节后，学习记录里指向已删章节的 last_chapter_id 一律置空修正。
    返回：更新后的 CourseOut；课程不存在 404，讲师不存在 400。
    """
    c = get_course_or_404(db, course_id)
    assert_course_owner(db, user, c)
    if user.role == "teacher" and body.teacher_id != c.teacher_id:
        raise HTTPException(status_code=403, detail="教师不能变更课程讲师")
    if not db.get(Teacher, body.teacher_id):
        raise HTTPException(status_code=400, detail="讲师不存在")
    for f in ("title", "category", "tech_system", "direction", "level",
              "kind", "cover_url", "intro", "teacher_id"):
        setattr(c, f, getattr(body, f))
    c.enroll_mode, c.is_free, c.price = normalize_enroll(body)
    if "chapters" in body.model_fields_set:
        old_chapters = list(c.chapters)
        # 缩减保护：先于任何写操作判断，拒绝时整单不落库
        if (len(old_chapters) >= 2 and len(body.chapters) < len(old_chapters) / 2
                and not body.confirm_shrink):
            raise HTTPException(
                status_code=400,
                detail=f"章节将从 {len(old_chapters)} 章减少到 {len(body.chapters)} 章"
                       "（超过一半），已拒绝保存；如确需删除请确认后重试")
        existing = {ch.id: ch for ch in old_chapters}
        keep_ids = set()
        for ch in body.chapters:
            if ch.id and ch.id in existing:
                obj = existing[ch.id]
                obj.title, obj.sort, obj.duration_minutes = (
                    ch.title, ch.sort, ch.duration_minutes)
                obj.video_url, obj.doc_url = ch.video_url, ch.doc_url
                keep_ids.add(ch.id)
            else:
                db.add(CourseChapter(course_id=c.id, title=ch.title, sort=ch.sort,
                                     duration_minutes=ch.duration_minutes,
                                     video_url=ch.video_url, doc_url=ch.doc_url))
        removed_ids = [oid for oid in existing if oid not in keep_ids]
        if removed_ids:
            # 先清引用再删章节：MySQL 强制外键约束，引用没清就删会触发 1451；
            # SQLite 默认不强制外键所以旧顺序没暴露，切换 MySQL 后必须先清
            (db.query(LearnRecord)
             .filter(LearnRecord.course_id == c.id,
                     LearnRecord.last_chapter_id.in_(removed_ids))
             .update({LearnRecord.last_chapter_id: None},
                     synchronize_session=False))
            (db.query(ChapterCompletion)
             .filter(ChapterCompletion.course_id == c.id,
                     ChapterCompletion.chapter_id.in_(removed_ids))
             .delete(synchronize_session=False))
            db.flush()
        for oid, obj in existing.items():
            if oid not in keep_ids:
                db.delete(obj)
        db.flush()
        # 修正悬空定位：last_chapter_id 指向已删章节的学习记录置空
        valid_ids = {ch.id for ch in db.query(CourseChapter)
                     .filter(CourseChapter.course_id == c.id).all()}
        for rec in (db.query(LearnRecord)
                    .filter(LearnRecord.course_id == c.id,
                            LearnRecord.last_chapter_id.isnot(None)).all()):
            if rec.last_chapter_id not in valid_ids:
                rec.last_chapter_id = None
    db.commit()
    db.refresh(c)
    return course_out(c)


# 接口：DELETE /api/courses/{course_id} —— 仅 admin（教师可改不可删）
@router.delete("/{course_id}")
def delete_course(course_id: int, db: Session = Depends(get_db),
                  _: User = Depends(require_roles("admin"))):
    """删除课程。

    权限：仅管理员。
    关联校验（审计#27，此前零校验，与删讲师的口径正好相反）：有学习记录
    或订单的课程拒绝删除并提示改用下架——否则学生「我的学习」会留下
    课程名为空的孤儿记录、订单/评论成悬空数据。无学习/订单时才真删，
    并顺手清理该课的评论与收藏（章节由级联删除处理）。
    返回：{"msg": "已删除"}；课程不存在 404，有关联数据 400。
    """
    c = get_course_or_404(db, course_id)
    learns = db.query(LearnRecord).filter(
        LearnRecord.course_id == course_id).count()
    orders = db.query(CourseOrder).filter(
        CourseOrder.course_id == course_id).count()
    if learns or orders:
        raise HTTPException(
            status_code=400,
            detail=f"该课程已有 {learns} 条学习记录、{orders} 条订单，不能删除，请改用下架")
    db.query(Comment).filter(Comment.course_id == course_id).delete(
        synchronize_session=False)
    db.query(Favorite).filter(Favorite.target_type == "course",
                              Favorite.target_id == course_id).delete(
        synchronize_session=False)
    db.delete(c)
    db.commit()
    return {"msg": "已删除"}


# 接口：POST /api/courses/{course_id}/favorite —— 需登录
@router.post("/{course_id}/favorite")
def favorite_course(course_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """收藏/取消收藏切换（toggle）：已收藏则取消，未收藏则新增。

    权限：需登录；收藏记录归属当前用户。课程不存在返回 404。
    返回：{"is_favorite": bool, "msg": ...} 表示切换后的状态。
    """
    get_course_or_404(db, course_id)
    fav = db.query(Favorite).filter(
        Favorite.user_id == user.id, Favorite.target_type == "course",
        Favorite.target_id == course_id).first()
    if fav:
        db.delete(fav)
        db.commit()
        return {"is_favorite": False, "msg": "已取消收藏"}
    db.add(Favorite(user_id=user.id, target_type="course", target_id=course_id))
    db.commit()
    return {"is_favorite": True, "msg": "已收藏"}


@router.post("/{course_id}/start")
def start_learning(course_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """开始学习/选课：免费课直接生成学习记录；付费课生成待支付订单，
    支付完成（模拟支付接口）后再生成学习记录。重复开始返回已有记录/订单。

    接口：POST /api/courses/{course_id}/start
    权限：需登录；学习记录/订单均归属当前用户。
    状态与去重：课程已下架返回 400；已有学习记录直接返回（幂等，不重复建）；
    付费课已有待支付订单时复用该订单，不重复下单。
    返回：{"type": "learning", "learn_record": ...} 或
    {"type": "order", "order": ..., "msg": ...}，前端按 type 分流。
    """
    c = get_course_or_404(db, course_id)
    if c.status != 1:
        raise HTTPException(status_code=400, detail="课程已下架")
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == user.id, LearnRecord.course_id == course_id).first()
    if rec:
        return {"type": "learning", "learn_record": LearnRecordOut.model_validate(rec)}
    if c.enroll_mode == "redeem":
        raise HTTPException(status_code=400,
                            detail="该课程为兑换码课程，请在课程详情页输入老师提供的兑换码报名")
    if c.is_free:
        rec = LearnRecord(user_id=user.id, course_id=course_id)
        c.learner_count += 1
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return {"type": "learning", "learn_record": LearnRecordOut.model_validate(rec)}
    order = db.query(CourseOrder).filter(
        CourseOrder.user_id == user.id, CourseOrder.course_id == course_id,
        CourseOrder.status == "待支付").first()
    if not order:
        order = CourseOrder(
            order_no="EDU" + datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4].upper(),
            user_id=user.id, course_id=course_id, amount=c.price)
        db.add(order)
        db.commit()
        db.refresh(order)
    return {"type": "order", "order": OrderOut.model_validate(order),
            "msg": "付费课程，请先完成支付"}


@router.post("/orders/{order_id}/pay")
def pay_order(order_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """模拟支付：置订单已支付并生成学习记录（真实支付渠道接入后替换此处）。

    接口：POST /api/courses/orders/{order_id}/pay
    权限：需登录，且订单必须属于当前用户——他人的订单一律按 404 处理，
    不泄露订单是否存在。状态流转：待支付 → 已支付，同时生成学习记录并
    给课程报名人数 +1；已支付订单重复调用直接返回（幂等）；
    已取消/已退款等其他状态返回 400 不可支付。
    """
    order = db.get(CourseOrder, order_id)
    # 归属校验与不存在合并处理：不是自己的订单与不存在统一 404
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status == "已支付":
        return {"msg": "订单已支付"}
    if order.status != "待支付":
        raise HTTPException(status_code=400, detail=f"订单状态为{order.status}，不可支付")
    order.status = "已支付"
    order.paid_at = datetime.now()
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == user.id,
        LearnRecord.course_id == order.course_id).first()
    if not rec:
        db.add(LearnRecord(user_id=user.id, course_id=order.course_id))
        course = db.get(Course, order.course_id)
        if course:
            course.learner_count += 1
    elif rec.status == "已冻结":
        rec.status = "学习中"  # 曾被退款冻结的记录，重新支付后解冻（审计#10）
    db.commit()
    return {"msg": "支付成功，已开始学习"}


def _get_my_record(db: Session, user: User, course_id: int) -> LearnRecord:
    """辅助函数：取当前用户在某课程的学习记录，没有返回 404；已冻结（订单退款/取消）返回 400。"""
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == user.id, LearnRecord.course_id == course_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="尚未开始学习该课程")
    if rec.status == "已冻结":
        raise HTTPException(status_code=400, detail="该课程订单已退款/取消，学习记录已冻结")
    return rec


def _recompute_progress(db: Session, rec: LearnRecord):
    """按章节完成数折算进度（审计#6）：progress = 已完成章数 / 总章数 × 100。

    无章节的课程不折算（保留原进度）；状态随进度流转：满 100 为「已完成」。
    """
    total = db.query(CourseChapter).filter(
        CourseChapter.course_id == rec.course_id).count()
    if total:
        done = db.query(ChapterCompletion).filter(
            ChapterCompletion.user_id == rec.user_id,
            ChapterCompletion.course_id == rec.course_id).count()
        rec.progress = round(done / total * 100, 1)
    rec.status = "已完成" if rec.progress >= 100 else "学习中"


# 接口：POST /api/courses/{course_id}/chapters/{chapter_id}/complete —— 需登录
@router.post("/{course_id}/chapters/{chapter_id}/complete",
             response_model=LearnRecordOut)
def complete_chapter(course_id: int, chapter_id: int,
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """学完一章：落完成记录并由服务端折算进度（审计#6 的进度主入口）。

    权限：需登录且已有学习记录。章节必须属于本课程（否则 404）。
    幂等：重复完成同一章不重复计数、不重复累加时长。首次完成时：
    累计学习时长 += 章节时长，last_chapter_id 推进到本章（供续学定位），
    进度按完成占比重算。返回更新后的学习记录。
    """
    rec = _get_my_record(db, user, course_id)
    ch = db.get(CourseChapter, chapter_id)
    if not ch or ch.course_id != course_id:
        raise HTTPException(status_code=404, detail="章节不存在")
    done = db.query(ChapterCompletion).filter(
        ChapterCompletion.user_id == user.id,
        ChapterCompletion.course_id == course_id,
        ChapterCompletion.chapter_id == chapter_id).first()
    if not done:
        db.add(ChapterCompletion(user_id=user.id, course_id=course_id,
                                 chapter_id=chapter_id))
        rec.study_minutes += ch.duration_minutes or 0
        rec.last_chapter_id = chapter_id
        db.flush()
        _recompute_progress(db, rec)
    db.commit()
    db.refresh(rec)
    return rec


# 接口：PUT /api/courses/{course_id}/progress —— 需登录
@router.put("/{course_id}/progress", response_model=LearnRecordOut)
def update_progress(course_id: int, body: ProgressIn,
                    user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """更新学习进度（兼容入口；主入口已改为章节完成驱动，见 complete 接口）。

    权限：需登录；只更新当前用户自己的学习记录（查不到记录返回 404，
    表示尚未选课）。参数：body 为 ProgressIn（progress 0-100、
    可选 last_chapter_id 最近学到的章节、可选 study_minutes 本次新增时长）。
    可信度校验（审计#6，此前全部缺失）：进度只增不减（倒退 400）；
    last_chapter_id 必须属于本课程章节（写不存在的 id 返回 400）；
    study_minutes 由 schema 保证为正且单次 ≤600，增量累加。
    返回：更新后的 LearnRecordOut。
    """
    rec = _get_my_record(db, user, course_id)
    if body.progress < rec.progress:
        raise HTTPException(status_code=400, detail="学习进度不能倒退")
    if body.last_chapter_id is not None:
        ch = db.get(CourseChapter, body.last_chapter_id)
        if not ch or ch.course_id != course_id:
            raise HTTPException(status_code=400, detail="章节不属于本课程")
        rec.last_chapter_id = body.last_chapter_id
    rec.progress = body.progress
    if body.study_minutes:
        rec.study_minutes += body.study_minutes
    rec.status = "已完成" if body.progress >= 100 else "学习中"
    db.commit()
    db.refresh(rec)
    return rec


# 接口：POST /api/courses/{course_id}/comments —— 需登录
@router.post("/{course_id}/comments", response_model=CommentOut)
def post_comment(course_id: int, body: CommentIn,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """发表课程评论并打分。

    权限：需登录，且必须已选本课（有学习记录）才能评论（审计#8：此前
    未选课可评论、无限重复评论，一票就能把课程评分打穿）。
    一人一课一评：同一用户再次提交视为更新自己的旧评论，不新增。
    参数：body 为 CommentIn（rating 1-5 由 schema 保证，content 内容）。
    评分计算：评论落库后立即重算该课程全部评论的平均分（保留 1 位小数）
    回写到课程 rating 字段，列表/详情展示的评分因此始终是最新均值。
    返回：评论的 CommentOut（回填评论人昵称）；课程不存在 404，未选课 400。
    """
    c = get_course_or_404(db, course_id)
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == user.id, LearnRecord.course_id == course_id).first()
    if not rec:
        raise HTTPException(status_code=400, detail="请先开始学习本课程再评论")
    if rec.status == "已冻结":
        raise HTTPException(status_code=400, detail="该课程订单已退款/取消，暂不能评论")
    cm = db.query(Comment).filter(
        Comment.user_id == user.id, Comment.course_id == course_id).first()
    if cm:
        cm.rating, cm.content = body.rating, body.content  # 一人一评：更新旧评论
    else:
        cm = Comment(user_id=user.id, course_id=course_id,
                     rating=body.rating, content=body.content)
        db.add(cm)
    # 先 flush 让新评论进入本次查询范围，再全量重算平均分（与提交同事务）
    db.flush()
    ratings = [r[0] for r in db.query(Comment.rating)
               .filter(Comment.course_id == course_id).all()]
    c.rating = round(sum(ratings) / len(ratings), 1) if ratings else 0
    db.commit()
    db.refresh(cm)
    out = CommentOut.model_validate(cm)
    out.nickname = user.nickname or user.username
    return out
