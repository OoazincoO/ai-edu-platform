"""学习社区（问答帖）— 阶段 E。帖子与回复共用 edu_qa_post 表：
parent_id 为空 = 主帖；parent_id = 主帖 id = 回复。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Course, PostLike, QAPost, User
from ..schemas import QAPostEditIn, QAPostIn, QAPostOut, QAReplyIn
from ..security import get_current_user, get_optional_user

router = APIRouter(prefix="/api/community", tags=["学习社区"])


def post_out(db: Session, p: QAPost, with_replies_count: bool = True,
             viewer: Optional[User] = None) -> QAPostOut:
    """辅助函数：把帖子/回复转成输出结构，回填发帖人昵称与关联课程标题。

    with_replies_count 为 True 时额外统计该帖的回复数（多一次计数查询）；
    详情里逐条输出回复时传 False，避免每条回复都白跑一次无用统计。
    点赞（审计#24）：like_count 统计点赞数，viewer 不为空时回填
    liked_by_me 表示当前登录用户是否已赞。
    """
    out = QAPostOut.model_validate(p)
    out.nickname = (p.user.nickname or p.user.username) if p.user else None
    out.course_title = p.course.title if p.course else None
    if with_replies_count:
        out.reply_count = (db.query(QAPost)
                           .filter(QAPost.parent_id == p.id).count())
    out.like_count = db.query(PostLike).filter(PostLike.post_id == p.id).count()
    if viewer:
        out.liked_by_me = db.query(PostLike).filter(
            PostLike.post_id == p.id, PostLike.user_id == viewer.id).first() is not None
    return out


def get_post_or_404(db: Session, post_id: int) -> QAPost:
    """辅助函数：按 id 取帖子（主帖或回复），取不到统一抛 404「帖子不存在」。"""
    p = db.get(QAPost, post_id)
    if not p:
        raise HTTPException(status_code=404, detail="帖子不存在")
    return p


@router.get("/posts", response_model=dict)
def list_posts(course_id: Optional[int] = None,
               keyword: Optional[str] = None,
               page: int = Query(1, ge=1),
               size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db),
               user: Optional[User] = Depends(get_optional_user)):
    """社区帖子列表（仅主帖）：支持 course_id 过滤与标题/内容关键词搜索。

    接口：GET /api/community/posts
    权限：公开（get_optional_user，登录与否均可浏览；登录信息本接口未实际使用）。
    参数：course_id 可选按课程过滤；keyword 对标题/内容模糊搜索；
    page/size 分页（size 最大 100）。
    返回：{"total", "page", "size", "items"}，items 为带回复数的 QAPostOut。
    """
    # 列表只展示主帖：parent_id 为空才是主帖，非空的是回复，不能混进列表
    q = db.query(QAPost).filter(QAPost.parent_id.is_(None))
    if course_id is not None:
        q = q.filter(QAPost.course_id == course_id)
    if keyword:
        q = q.filter(or_(QAPost.title.like(f"%{keyword}%"),
                         QAPost.content.like(f"%{keyword}%")))
    total = q.count()
    items = (q.order_by(QAPost.created_at.desc(), QAPost.id.desc())
             .offset((page - 1) * size).limit(size).all())
    return {"total": total, "page": page, "size": size,
            "items": [post_out(db, p, viewer=user) for p in items]}


# 接口：POST /api/community/posts —— 需登录
@router.post("/posts", response_model=QAPostOut)
def create_post(body: QAPostIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """发布主帖。

    权限：需登录，发帖人即当前用户。
    参数：body 为 QAPostIn（标题、内容，可选关联课程 course_id）。
    返回：新建主帖的 QAPostOut；标题/内容为空返回 400，
    关联课程不存在返回 400。
    """
    if not body.title.strip() or not body.content.strip():
        raise HTTPException(status_code=400, detail="标题和内容不能为空")
    # 关联课程是可选的，但一旦传了就必须真实存在，避免帖子挂到无效课程上
    if body.course_id is not None and not db.get(Course, body.course_id):
        raise HTTPException(status_code=400, detail="关联课程不存在")
    p = QAPost(user_id=user.id, course_id=body.course_id,
               title=body.title.strip(), content=body.content.strip())
    db.add(p)
    db.commit()
    db.refresh(p)
    return post_out(db, p)


@router.get("/posts/{post_id}", response_model=dict)
def post_detail(post_id: int, db: Session = Depends(get_db),
                user: Optional[User] = Depends(get_optional_user)):
    """帖子详情：主帖 + 全部回复（按时间正序）。传入回复 id 时自动定位其主帖。

    接口：GET /api/community/posts/{post_id}
    权限：公开（可选登录态，本接口未使用登录信息）。
    返回：{"post": 主帖 QAPostOut, "replies": [回复 QAPostOut...]}；
    帖子不存在返回 404。
    """
    p = get_post_or_404(db, post_id)
    root = db.get(QAPost, p.parent_id) if p.parent_id else p
    replies = (db.query(QAPost).filter(QAPost.parent_id == root.id)
               .order_by(QAPost.created_at.asc(), QAPost.id.asc()).all())
    return {"post": post_out(db, root, viewer=user),
            "replies": [post_out(db, r, with_replies_count=False, viewer=user)
                        for r in replies]}


# 接口：POST /api/community/posts/{post_id}/reply —— 需登录
@router.post("/posts/{post_id}/reply", response_model=QAPostOut)
def reply_post(post_id: int, body: QAReplyIn,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    """回复帖子。

    权限：需登录。参数：路径参数 post_id（可以是主帖 id，也可以是某条
    回复的 id）；body 为 QAReplyIn（回复内容）。
    返回：新建回复的 QAPostOut；内容为空返回 400，帖子不存在返回 404。
    """
    if not body.content.strip():
        raise HTTPException(status_code=400, detail="回复内容不能为空")
    p = get_post_or_404(db, post_id)
    root_id = p.parent_id or p.id  # 回复一律挂到主帖下，保持一层结构
    r = QAPost(user_id=user.id,
               course_id=p.course_id,
               parent_id=root_id, title=None, content=body.content.strip())
    db.add(r)
    db.commit()
    db.refresh(r)
    return post_out(db, r, with_replies_count=False)


# 接口：POST /api/community/posts/{post_id}/like —— 需登录（点赞切换，审计#24）
@router.post("/posts/{post_id}/like", response_model=dict)
def like_post(post_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """点赞/取消点赞切换（toggle）：已赞则取消，未赞则新增（一人一帖一赞）。

    权限：需登录。帖子不存在 404。返回 {"liked": bool, "like_count": int}。
    """
    get_post_or_404(db, post_id)
    like = db.query(PostLike).filter(
        PostLike.post_id == post_id, PostLike.user_id == user.id).first()
    if like:
        db.delete(like)
        liked = False
    else:
        db.add(PostLike(post_id=post_id, user_id=user.id))
        liked = True
    db.commit()
    count = db.query(PostLike).filter(PostLike.post_id == post_id).count()
    return {"liked": liked, "like_count": count}


# 接口：PUT /api/community/posts/{post_id} —— 需登录（编辑自己的帖子，审计#24）
@router.put("/posts/{post_id}", response_model=QAPostOut)
def edit_post(post_id: int, body: QAPostEditIn,
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """编辑自己的帖子/回复：主帖可改标题与内容，回复只改内容。

    权限：需登录且必须是作者本人（管理员可删不可代改他人内容）。
    内容为空 400，非作者 403，帖子不存在 404。返回更新后的 QAPostOut。
    """
    p = get_post_or_404(db, post_id)
    if p.user_id != user.id:
        raise HTTPException(status_code=403, detail="只能编辑自己的帖子")
    if not body.content.strip():
        raise HTTPException(status_code=400, detail="内容不能为空")
    if p.parent_id is None:
        if body.title is not None:
            if not body.title.strip():
                raise HTTPException(status_code=400, detail="标题不能为空")
            p.title = body.title.strip()
    p.content = body.content.strip()
    db.commit()
    db.refresh(p)
    return post_out(db, p, viewer=user)


@router.delete("/posts/{post_id}", response_model=dict)
def delete_post(post_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """删除帖子/回复：作者本人可删，管理员可删任意帖（社区治理，审计#24）；
    删主帖时其回复与相关点赞一并删除；普通用户删他人帖子 403。

    接口：DELETE /api/community/posts/{post_id}
    返回：{"msg": "已删除"}。
    """
    p = get_post_or_404(db, post_id)
    # 归属/治理校验：作者本人或管理员才可删
    if p.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="只能删除自己的帖子")
    if p.parent_id is None:
        reply_ids = [r.id for r in db.query(QAPost.id).filter(
            QAPost.parent_id == p.id).all()]
        db.query(PostLike).filter(
            PostLike.post_id.in_([p.id] + reply_ids)).delete(
            synchronize_session=False)
        db.query(QAPost).filter(QAPost.parent_id == p.id).delete(
            synchronize_session=False)
    else:
        db.query(PostLike).filter(PostLike.post_id == p.id).delete(
            synchronize_session=False)
    db.delete(p)
    db.commit()
    return {"msg": "已删除"}
