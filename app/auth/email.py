from flask import current_app, flash, render_template, url_for
from flask_mail import Message

from .. import db, mail
from ..models import now


def send_confirmation(user):
    if current_app.config["MAIL_SUPPRESS_SEND"]:
        return
    if user.confirmation_sent and (now() - user.confirmation_sent).total_seconds() < 60:
        flash("刚刚已申请确认邮件，请一分钟后再试。", "warning")
        return
    path = url_for("auth.confirm", token=user.generate_confirmation_token())
    link = current_app.config["PUBLIC_URL"] + path
    message = Message(
        "确认你的校园论坛邮箱",
        recipients=[user.email],
        body=render_template("confirm.txt", user=user, link=link),
    )
    try:
        mail.send(message)
    except (OSError, ValueError):
        # Never expose transport exceptions or recipient addresses in a web response.
        flash("邮件暂时发送失败，请稍后重新申请。", "warning")
        return
    user.confirmation_sent = now()
    db.session.commit()
    flash("确认邮件已发送，请检查收件箱。", "success")
