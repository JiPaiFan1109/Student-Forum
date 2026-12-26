"""Public defaults for an isolated local forum, or explicit SMTP in production."""

import os
import secrets
from urllib.parse import urlsplit


def settings(name="default"):
    if name == "default":
        name = os.getenv("FORUM_ENV", "development")
    if name not in {"development", "testing", "production"}:
        raise ValueError("Unknown FORUM_ENV")
    testing = name == "testing"
    production = name == "production"
    secret = os.getenv("FORUM_SECRET_KEY") if not testing else None
    cfg = dict(
        TESTING=testing,
        PRODUCTION=production,
        SECRET_KEY=secret or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI="sqlite://" if testing else "sqlite:///campus.sqlite",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SEND_FILE_MAX_AGE_DEFAULT=3600,
        MAX_FORM_MEMORY_SIZE=128 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SECURE=production,
        REMEMBER_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_HTTPONLY=True,
        WTF_CSRF_ENABLED=not testing,
        CONFIRM_MAX_AGE=3600,
        MAIL_SUPPRESS_SEND=not production,
        DEMO=False,
        PAGE_SIZE=10,
    )
    if production:
        public = os.getenv("FORUM_PUBLIC_URL", "").rstrip("/")
        origin = urlsplit(public)
        if not secret or len(secret) < 32:
            raise RuntimeError("Set FORUM_SECRET_KEY to a long random value")
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.path
            or origin.query
            or origin.fragment
            or origin.username is not None
        ):
            raise RuntimeError("Set FORUM_PUBLIC_URL to your HTTPS origin")
        if not os.getenv("MAIL_SERVER") or not os.getenv("MAIL_DEFAULT_SENDER"):
            raise RuntimeError("Configure an SMTP server and sender before going live")
        cfg.update(
            PUBLIC_URL=public,
            TRUSTED_HOSTS=[origin.hostname],
            MAIL_SERVER=os.environ["MAIL_SERVER"],
            MAIL_DEFAULT_SENDER=os.environ["MAIL_DEFAULT_SENDER"],
            MAIL_PORT=int(os.getenv("MAIL_PORT", "587")),
            MAIL_USE_TLS=True,
            MAIL_USERNAME=os.getenv("MAIL_USERNAME"),
            MAIL_PASSWORD=os.getenv("MAIL_PASSWORD"),
        )
    return cfg
