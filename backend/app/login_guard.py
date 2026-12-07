"""登录失败限流（防暴力破解）：进程内计数，单机部署够用。

口径：同一「用户名 + 来源 IP」在 LOGIN_WINDOW_SECONDS（默认 10 分钟）
内失败 LOGIN_MAX_FAILURES（默认 5）次，锁定 LOGIN_LOCK_SECONDS
（默认 10 分钟），期间登录接口直接返回 429（密码正确也不放行）；
登录成功立即清零该组合的失败计数。

状态只存内存：服务重启即清零（可接受——重启本身也打断爆破节奏）；
多实例部署时需换 Redis 等共享存储，与终端会话有状态属同类问题。
"""
import threading
import time

from .config import (LOGIN_LOCK_SECONDS, LOGIN_MAX_FAILURES,
                     LOGIN_WINDOW_SECONDS)

_lock = threading.Lock()
_failures: dict[str, list[float]] = {}  # key -> 失败时刻（monotonic）列表
_locked_until: dict[str, float] = {}    # key -> 锁定截止（monotonic）


def _key(username: str, ip: str) -> str:
    return f"{username.strip().lower()}|{ip}"


def locked_seconds(username: str, ip: str) -> int:
    """已锁定返回剩余秒数，未锁定返回 0。"""
    key = _key(username, ip)
    now = time.monotonic()
    with _lock:
        until = _locked_until.get(key, 0.0)
        if until > now:
            return int(until - now) + 1
        _locked_until.pop(key, None)
        return 0


def record_failure(username: str, ip: str) -> None:
    """记一次失败；窗口内累计达上限即锁定并清空计数。"""
    key = _key(username, ip)
    now = time.monotonic()
    with _lock:
        recent = [t for t in _failures.get(key, [])
                  if now - t < LOGIN_WINDOW_SECONDS]
        recent.append(now)
        if len(recent) >= LOGIN_MAX_FAILURES:
            _locked_until[key] = now + LOGIN_LOCK_SECONDS
            _failures.pop(key, None)
        else:
            _failures[key] = recent


def record_success(username: str, ip: str) -> None:
    """登录成功：清零该组合的失败计数与锁定状态。"""
    key = _key(username, ip)
    with _lock:
        _failures.pop(key, None)
        _locked_until.pop(key, None)


def reset() -> None:
    """清空全部状态（测试用）。"""
    with _lock:
        _failures.clear()
        _locked_until.clear()
