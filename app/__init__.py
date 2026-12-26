import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import click
from flask import Flask, render_template, request
from flask_login import LoginManager
from flask_mail import Mail
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import select

from config import settings

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "请先登录，再继续操作。"
csrf = CSRFProtect()
mail = Mail()


def campus_time(value):
    # The database stores naive UTC. Display a fixed campus time in all browsers.
    return (value + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")


def relative_time(value):
    seconds = max(
        0, int((datetime.now(UTC).replace(tzinfo=None) - value).total_seconds())
    )
    if seconds < 60:
        return "刚刚"
    if seconds < 3600:
        return f"{seconds // 60} 分钟前"
    if seconds < 86400:
        return f"{seconds // 3600} 小时前"
    if seconds < 604800:
        return f"{seconds // 86400} 天前"
    return campus_time(value)[:10]


def create_app(config_name="default", overrides=None):
    options = dict(overrides or {})
    app = Flask(__name__, instance_path=options.pop("INSTANCE_PATH", None))
    app.config.from_mapping(settings(config_name))
    app.config.update(options)
    if app.config["DEMO"]:
        if app.config["PRODUCTION"]:
            raise RuntimeError("Demo accounts are disabled in production")
        app.config.update(
            SECRET_KEY=secrets.token_hex(32),
            SESSION_COOKIE_NAME="forum_demo",
            REMEMBER_COOKIE_NAME="forum_demo_remember",
            MAIL_SUPPRESS_SEND=True,
        )
        if not app.testing:
            app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///demo.sqlite"
    else:
        app.config.update(
            SESSION_COOKIE_NAME="forum_session", REMEMBER_COOKIE_NAME="forum_remember"
        )

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)

    # These assets are served locally. Keep a versioned URL so a new build
    # invalidates the cache without revalidating all icons on every page.
    static = Path(app.static_folder)
    versions = {
        asset.relative_to(static).as_posix(): str(asset.stat().st_mtime_ns)
        for asset in static.rglob("*")
        if asset.is_file()
    }

    @app.url_defaults
    def static_version(endpoint, values):
        if endpoint == "static" and values.get("filename") in versions:
            values.setdefault("v", versions[values["filename"]])

    from . import models
    from .auth import auth
    from .main import main

    app.register_blueprint(main)
    app.register_blueprint(auth, url_prefix="/auth")
    app.jinja_env.filters.update(campus_time=campus_time, relative_time=relative_time)
    app.jinja_env.globals.update(Permission=models.Permission)

    @app.after_request
    def page_headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    def problem(error):
        messages = {
            400: "提交内容无效或页面已过期，请返回刷新后再试。",
            403: "你没有权限执行这项操作。",
            404: "找不到这个页面，内容可能已移动。",
            405: "当前操作方式不受支持。",
            413: "请求不能超过 5 MiB，请缩小图片后再试。",
            500: "暂时无法处理这次请求，请稍后再试。",
        }
        return render_template(
            "error.html", status=error.code, explanation=messages[error.code]
        ), error.code

    for code in (400, 403, 404, 405, 413, 500, CSRFError):
        app.register_error_handler(code, problem)

    @app.cli.command("grant-admin")
    @click.argument("email")
    def grant_admin(email):
        """Grant the administrator role to an existing, confirmed account."""
        if app.config["DEMO"]:
            raise click.ClickException("Use the demo dashboard shortcut")
        user = db.session.scalar(
            select(models.User).filter_by(email=email.strip().lower(), confirmed=True)
        )
        if user is None:
            raise click.ClickException("No confirmed account for that email")
        user.role = db.session.scalar(
            select(models.Role).filter_by(name="Administrator")
        )
        db.session.commit()
        click.echo("Administrator role assigned.")

    with app.app_context():
        db.create_all()
        models.Role.insert_roles()
        models.Category.insert_categories()
        if app.config["DEMO"]:
            from .seed import seed_demo

            seed_demo()
    return app
