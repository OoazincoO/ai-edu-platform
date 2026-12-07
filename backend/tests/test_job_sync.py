"""实时岗位同步测试：映射入库、重复同步去重、外部岗位禁站内投递、全源失败保底。"""
import pytest

from app.database import SessionLocal
from app.job_sync import sync_jobs


@pytest.fixture()
def db_session(client):
    db = SessionLocal()
    yield db
    db.close()

RAW = {
    "id": 12345,
    "title": "Backend Engineer",
    "company_name": "Acme Cloud",
    "category": "software-dev",
    "candidate_required_location": "Worldwide",
    "salary": "$80k - $100k",
    "description": "<p>Build APIs.</p><p>Own services.</p>",
    "url": "https://remotive.com/remote-jobs/software-dev/backend-12345",
}


def test_sync_creates_mapped_jobs(db_session):
    report = sync_jobs(db_session, feeds={"后端开发": [RAW]})
    assert report["created"] == 1 and report["feeds_ok"] == 1
    from app.models import Job
    job = db_session.query(Job).filter(Job.external_id == "remotive-12345").first()
    assert job is not None
    assert job.source == "remotive"
    assert job.category == "后端开发"
    assert job.city.startswith("远程")
    assert "Build APIs" in job.duties and "<p>" not in job.duties
    assert job.external_url.endswith("backend-12345")
    assert job.synced_at is not None


def test_sync_dedupes_on_second_run(db_session):
    sync_jobs(db_session, feeds={"后端开发": [RAW]})
    report = sync_jobs(db_session, feeds={"后端开发": [RAW]})
    assert report["created"] == 0 and report["updated"] == 1
    from app.models import Job
    assert db_session.query(Job).filter(Job.source == "remotive").count() == 1


def test_apply_external_job_rejected(client, student_token, db_session):
    sync_jobs(db_session, feeds={"后端开发": [RAW]})
    from app.models import Job
    job = db_session.query(Job).filter(Job.source == "remotive").first()
    resp = client.post(f"/api/jobs/{job.id}/apply",
                       json={"resume_text": "我的简历"},
                       headers={"Authorization": f"Bearer {student_token}"})
    assert resp.status_code == 400
    assert "原文链接" in resp.json()["detail"]


def test_sync_all_feeds_fail_keeps_db(db_session, monkeypatch):
    import app.job_sync as js
    monkeypatch.setattr(js, "fetch_feed", lambda params: (_ for _ in ()).throw(RuntimeError("down")))
    before = db_session.query(__import__("app.models", fromlist=["Job"]).Job).count()
    report = js.sync_jobs(db_session)
    assert report["feeds_ok"] == 0
    after = db_session.query(__import__("app.models", fromlist=["Job"]).Job).count()
    assert after == before
