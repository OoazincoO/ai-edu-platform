"""邮件发送（找回密码验证码）：标准库 smtplib 走 SMTP over SSL。

配置在调用时从 app.config 动态读取（不在 import 期写死）：部署改环境
变量重启即生效，测试也可 monkeypatch config 属性直接开关功能。
SMTP_USER / SMTP_PASS 任一未配置即视为「邮件找回未开通」：
mail_enabled() 返回 False，找回接口返回 503 提示联系管理员重置，
不假装发送成功。SMTP_PASS 应填邮箱服务商的「客户端授权密码」
（163 在邮箱设置中生成），绝不能把真实凭据写进代码或仓库。
"""
import logging
import smtplib
from email.header import Header
from email.mime.text import MIMEText

from . import config

logger = logging.getLogger(__name__)


def mail_enabled() -> bool:
    """邮件功能是否已开通：SMTP 账号与授权密码都配置了才算。"""
    return bool(config.SMTP_USER and config.SMTP_PASS)


def send_reset_code(email: str, code: str) -> bool:
    """把找回密码验证码发到指定邮箱：成功返回 True，任何异常返回 False。

    异常只记日志、不外抛：接口层据此把刚签发的验证码作废，并照旧回
    防枚举的通用话术，不让外部从响应差异猜出发送环节出了问题。
    """
    if not mail_enabled():
        return False
    sender = config.SMTP_FROM or config.SMTP_USER
    msg = MIMEText(
        f"您正在找回智课方舟账号的密码，验证码为：{code}\n\n"
        "验证码 15 分钟内有效，请勿告诉他人。\n"
        "如非本人操作，请忽略本邮件。",
        "plain", "utf-8")
    msg["Subject"] = Header("智课方舟 · 找回密码验证码", "utf-8")
    msg["From"] = sender
    msg["To"] = email
    try:
        with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT,
                              timeout=15) as smtp:
            smtp.login(config.SMTP_USER, config.SMTP_PASS)
            smtp.sendmail(sender, [email], msg.as_string())
        return True
    except Exception:
        logger.exception("找回密码验证码邮件发送失败：%s", email)
        return False
