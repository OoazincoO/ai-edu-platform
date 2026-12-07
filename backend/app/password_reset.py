"""邮件找回密码：验证码的签发与校验（进程内存储，单机部署够用）。

口径：验证码为 6 位数字，只存 sha256(用户名小写+验证码) 哈希、不存明文；
15 分钟过期；同一枚验证码最多校验失败 5 次，超限即作废（防暴力猜码）；
校验成功即消费、不可复用。发送侧防滥用：同一用户名 60 秒内不重发
（冷却），同一用户名每小时最多发送 5 次。

状态只存内存：服务重启即全部失效（用户重新申请一次即可，代价可接受）；
多实例部署时需换 Redis 等共享存储，与 login_guard 属同类问题。
"""
import hashlib
import hmac
import secrets
import threading
import time

CODE_TTL_SECONDS = 15 * 60        # 验证码有效期：15 分钟
MAX_ATTEMPTS = 5                  # 同一枚验证码最多校验失败次数，超限作废
RESEND_COOLDOWN_SECONDS = 60      # 同一用户名两次发送的最小间隔
SEND_WINDOW_SECONDS = 3600        # 发送次数统计窗口：1 小时
MAX_SENDS_PER_WINDOW = 5          # 窗口内最多发送次数

_lock = threading.Lock()
_codes: dict[str, dict] = {}             # key -> {hash, expires_at, attempts}
_send_log: dict[str, list[float]] = {}   # key -> 发送时刻（monotonic）列表


def _key(username: str) -> str:
    return username.strip().lower()


def _hash(username: str, code: str) -> str:
    return hashlib.sha256((_key(username) + code).encode()).hexdigest()


def can_send(username: str) -> bool:
    """是否允许再发一枚：未处于 60 秒冷却、且未达每小时发送上限。"""
    key = _key(username)
    now = time.monotonic()
    with _lock:
        recent = [t for t in _send_log.get(key, [])
                  if now - t < SEND_WINDOW_SECONDS]
        _send_log[key] = recent
        if recent and now - recent[-1] < RESEND_COOLDOWN_SECONDS:
            return False
        return len(recent) < MAX_SENDS_PER_WINDOW


def issue(username: str) -> str:
    """生成并登记一枚新验证码（覆盖该用户上一枚），返回明文码仅供当场发信。"""
    code = f"{secrets.randbelow(1_000_000):06d}"
    key = _key(username)
    now = time.monotonic()
    with _lock:
        _codes[key] = {"hash": _hash(username, code),
                       "expires_at": now + CODE_TTL_SECONDS,
                       "attempts": 0}
        recent = [t for t in _send_log.get(key, [])
                  if now - t < SEND_WINDOW_SECONDS]
        recent.append(now)
        _send_log[key] = recent
    return code


def verify(username: str, code: str) -> bool:
    """校验验证码：哈希匹配、未过期、未超尝试上限三者都满足才通过。

    通过即消费（删除），不可复用；失败累计 attempts，达上限即作废；
    已过期的码顺手清掉。用 compare_digest 做恒定时间比较，防时序攻击。
    """
    key = _key(username)
    now = time.monotonic()
    with _lock:
        rec = _codes.get(key)
        if rec is None:
            return False
        if now >= rec["expires_at"]:
            _codes.pop(key, None)
            return False
        if hmac.compare_digest(rec["hash"], _hash(username, code)):
            _codes.pop(key, None)
            return True
        rec["attempts"] += 1
        if rec["attempts"] >= MAX_ATTEMPTS:
            _codes.pop(key, None)
        return False


def invalidate(username: str) -> None:
    """作废某用户当前验证码（发信失败时调用，不留无主的半成品码）。"""
    with _lock:
        _codes.pop(_key(username), None)


def reset() -> None:
    """清空全部状态（测试用）。"""
    with _lock:
        _codes.clear()
        _send_log.clear()
