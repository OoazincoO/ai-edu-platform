"""课程兑换码（班级邀请码模式，路由挂 /api/courses 下）。

一门 redeem 课程同一时刻只有一个有效码：老师生成新码时旧码立即作废
（replaced），也可手动停用（disabled）；有效期内任意学生凭码兑换报名，
不限人数。兑换成功同步生成学习记录 + 0 元已支付订单 + 兑换记录留痕，
老师端可查本码的兑换名单。权限口径与全站一致：老师只能管自己名下课程。
"""
import secrets
import string
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (Course, CourseOrder, CourseRedeemCode, CourseRedemption,
                      LearnRecord, User)
from ..schemas import RedeemCodeGenerateIn, RedeemIn
from ..security import get_current_user
from .courses import assert_course_owner, get_course_or_404

router = APIRouter(tags=["课程兑换码"])

_ALPHABET = string.ascii_uppercase + string.digits


def _gen_code(db: Session) -> str:
    """生成 10 位大写字母+数字随机码，查库保全局唯一。"""
    for _ in range(20):
        code = "".join(secrets.choice(_ALPHABET) for _ in range(10))
        if not db.query(CourseRedeemCode).filter(CourseRedeemCode.code == code).first():
            return code
    raise HTTPException(status_code=500, detail="兑换码生成失败，请重试")


def _assert_redeem_manager(db: Session, user: User, course: Course):
    """兑换码管理权限：任课老师 / admin；学生与其他老师按归属口径拒绝。"""
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能管理兑换码")
    assert_course_owner(db, user, course)


def _current_code(db: Session, course_id: int):
    return (db.query(CourseRedeemCode)
            .filter(CourseRedeemCode.course_id == course_id,
                    CourseRedeemCode.status == "active")
            .order_by(CourseRedeemCode.id.desc()).first())


def _code_out(c: CourseRedeemCode) -> dict:
    return {"id": c.id, "course_id": c.course_id, "code": c.code,
            "status": c.status, "expires_at": c.expires_at,
            "created_by": c.created_by, "created_at": c.created_at,
            "updated_at": c.updated_at}


@router.post("/api/courses/{course_id}/redeem-code", response_model=dict)
def generate_redeem_code(course_id: int, body: RedeemCodeGenerateIn,
                         user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    """生成/重置本课兑换码：旧的有效码立即作废（replaced），新码生效。"""
    course = get_course_or_404(db, course_id)
    _assert_redeem_manager(db, user, course)
    if course.enroll_mode != "redeem":
        raise HTTPException(status_code=400, detail="该课程不是兑换码课程")
    old = _current_code(db, course_id)
    if old:
        old.status = "replaced"
    code = CourseRedeemCode(course_id=course_id, code=_gen_code(db),
                            status="active", expires_at=body.expires_at,
                            created_by=user.id)
    db.add(code)
    db.commit()
    db.refresh(code)
    return _code_out(code)


@router.get("/api/courses/{course_id}/redeem-code", response_model=dict)
def get_redeem_code(course_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """老师查看当前兑换码与兑换名单（学生/时间）。无码时 current 为 null。"""
    course = get_course_or_404(db, course_id)
    _assert_redeem_manager(db, user, course)
    current = _current_code(db, course_id)
    reds = (db.query(CourseRedemption)
            .filter(CourseRedemption.course_id == course_id)
            .order_by(CourseRedemption.created_at.desc()).all())
    items = [{"id": x.id, "code": x.code, "user_id": x.user_id,
              "student_name": (x.user.nickname or x.user.username) if x.user else None,
              "username": x.user.username if x.user else None,
              "redeemed_at": x.created_at} for x in reds]
    return {"current": _code_out(current) if current else None,
            "redemptions": items, "total_redeemed": len(items)}


@router.post("/api/courses/{course_id}/redeem-code/disable", response_model=dict)
def disable_redeem_code(course_id: int, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """停用当前兑换码（停用后凭此码无法再兑换，已报名的学生不受影响）。"""
    course = get_course_or_404(db, course_id)
    _assert_redeem_manager(db, user, course)
    current = _current_code(db, course_id)
    if not current:
        raise HTTPException(status_code=400, detail="当前没有有效的兑换码")
    current.status = "disabled"
    db.commit()
    db.refresh(current)
    return _code_out(current)


@router.post("/api/courses/redeem", response_model=dict)
def redeem_course(body: RedeemIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """学生凭码兑换报名：校验码状态/有效期 → 建学习记录 + 0 元订单 + 兑换留痕。

    各类失败给明确原因；已报名该课时返回友好提示（不重复建记录）。
    """
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生可以兑换课程")
    code_str = (body.code or "").strip().upper()
    row = db.query(CourseRedeemCode).filter(CourseRedeemCode.code == code_str).first()
    if not row:
        raise HTTPException(status_code=400, detail="兑换码不存在，请核对后重试")
    if row.status == "replaced":
        raise HTTPException(status_code=400, detail="该兑换码已被新兑换码替代，请向老师索取最新兑换码")
    if row.status == "disabled":
        raise HTTPException(status_code=400, detail="该兑换码已被老师停用")
    if row.expires_at and datetime.now() > row.expires_at:
        raise HTTPException(status_code=400, detail="该兑换码已过期，请向老师索取新码")
    course = get_course_or_404(db, row.course_id)
    if course.status != 1:
        raise HTTPException(status_code=400, detail="该课程已下架，暂时无法兑换")
    existing = db.query(LearnRecord).filter(
        LearnRecord.user_id == user.id,
        LearnRecord.course_id == course.id).first()
    if existing:
        return {"msg": "你已报名该课程，可直接开始学习", "already_enrolled": True,
                "course_id": course.id, "course_title": course.title}
    order = CourseOrder(
        order_no="EDU" + datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4].upper(),
        user_id=user.id, course_id=course.id, amount=0, status="已支付",
        paid_at=datetime.now())
    db.add(order)
    db.add(LearnRecord(user_id=user.id, course_id=course.id))
    course.learner_count += 1
    db.flush()
    db.add(CourseRedemption(course_id=course.id, code_id=row.id, code=row.code,
                            user_id=user.id, order_id=order.id))
    db.commit()
    return {"msg": "兑换成功，已报名该课程", "already_enrolled": False,
            "course_id": course.id, "course_title": course.title,
            "pay_method": "redeem_code"}
