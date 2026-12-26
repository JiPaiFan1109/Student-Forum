from urllib.parse import urlsplit

from flask import (
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import db
from ..models import User, now
from . import auth
from .email import send_confirmation
from .forms import LoginForm, RegistrationForm


def safe_next():
    target = request.args.get("next", "")
    if (
        target.startswith("/")
        and not target.startswith("//")
        and "\\" not in target
        and not any(ord(c) < 32 for c in target)
        and not urlsplit(target).netloc
    ):
        return target
    return url_for("main.index")


def sign_in(user, remember=False):
    session.clear()
    login_user(user, remember=remember)
    user.last_seen = now()
    db.session.commit()


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.scalar(select(User).filter_by(email=form.email.data.lower()))
        if user and user.verify_password(form.password.data):
            sign_in(user, form.remember_me.data)
            if not user.confirmed:
                return redirect(url_for(".unconfirmed"))
            return redirect(safe_next())
        flash("邮箱或密码不正确。", "warning")
    return render_template("login.html", form=form)


@auth.post("/demo/<role>")
def demo_login(role):
    if not current_app.config["DEMO"] or role not in ("student", "admin"):
        abort(404)
    from ..seed import DEMO_EMAILS

    user = db.one_or_404(
        select(User).filter_by(email=DEMO_EMAILS[role], confirmed=True)
    )
    sign_in(user)
    return redirect(url_for("main.administrator") if role == "admin" else safe_next())


@auth.post("/logout")
@login_required
def logout():
    logout_user()
    session.pop("recent_reads", None)
    return redirect(url_for("main.index"))


@auth.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(
            email=form.email.data.lower(),
            username=form.username.data,
            password=form.password.data,
        )
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("昵称或邮箱已被使用，请换一个或直接登录。", "warning")
        else:
            sign_in(user)
            send_confirmation(user)
            return redirect(url_for(".unconfirmed"))
    return render_template("register.html", form=form)


@auth.get("/unconfirmed")
@login_required
def unconfirmed():
    if current_user.confirmed:
        return redirect(url_for("main.index"))
    token = (
        current_user.generate_confirmation_token()
        if current_app.config["MAIL_SUPPRESS_SEND"]
        else None
    )
    return render_template("unconfirmed.html", token=token, from_email=False)


@auth.route("/confirm/<token>", methods=["GET", "POST"])
@login_required
def confirm(token):
    if current_user.confirmed:
        return redirect(url_for("main.index"))
    if not current_user.valid_confirmation(token):
        flash("确认链接无效、已过期或不属于当前账号。", "warning")
        return redirect(url_for(".unconfirmed"))
    if request.method == "GET":
        return render_template("unconfirmed.html", token=token, from_email=True)
    current_user.confirmed = True
    db.session.commit()
    flash("邮箱已确认，可以参与校园讨论了。", "success")
    return redirect(url_for("main.index"))


@auth.post("/confirm")
@login_required
def resend_confirmation():
    if not current_user.confirmed:
        send_confirmation(current_user)
    return redirect(url_for(".unconfirmed"))
