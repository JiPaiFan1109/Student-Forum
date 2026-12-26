"""Forum records. Store UTC once, format local campus time at display time."""

from datetime import UTC, datetime

import nh3
from flask import current_app
from flask_login import AnonymousUserMixin, UserMixin
from itsdangerous import BadData, URLSafeTimedSerializer
from markdown import markdown
from sqlalchemy import CheckConstraint, select
from sqlalchemy.orm import validates
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, login_manager


def now():
    return datetime.now(UTC).replace(tzinfo=None)


def render_markdown(value):
    html = markdown(value, extensions=["fenced_code", "sane_lists"])
    return nh3.clean(
        html,
        tags={
            "a",
            "abbr",
            "b",
            "blockquote",
            "br",
            "code",
            "em",
            "i",
            "li",
            "ol",
            "pre",
            "strong",
            "ul",
            "h1",
            "h2",
            "h3",
            "p",
            "hr",
        },
        attributes={"a": {"href", "title"}, "abbr": {"title"}},
        url_schemes={"https", "http"},
        link_rel="nofollow noopener noreferrer",
    )


class Timestamp:
    timestamp = db.Column(db.DateTime, index=True, default=now, nullable=False)


@login_manager.user_loader
def load_user(user_id):
    if not user_id.isdecimal() or len(user_id) > 18:
        return None
    return db.session.get(User, int(user_id))


class Permission:
    FOLLOW = 1
    COMMENT = 2
    WRITE = 4
    MODERATE = 8
    ADMIN = 16


class Role(db.Model):
    __tablename__ = "roles"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    default = db.Column(db.Boolean, default=False, nullable=False)
    permissions = db.Column(db.Integer, default=0, nullable=False)

    def has_permission(self, perm):
        return (self.permissions or 0) & perm == perm

    @staticmethod
    def insert_roles():
        student = Permission.FOLLOW | Permission.COMMENT | Permission.WRITE
        moderator = student | Permission.MODERATE
        roles = {
            "User": student,
            "Moderator": moderator,
            "Administrator": moderator | Permission.ADMIN,
        }
        # Don't silently rewrite existing privileges on restart.
        existing = set(db.session.scalars(select(Role.name)))
        for name, rights in roles.items():
            if name not in existing:
                db.session.add(
                    Role(name=name, default=name == "User", permissions=rights)
                )
        db.session.commit()


class AnonymousUser(AnonymousUserMixin):
    confirmed = False

    def can(self, _permission):
        return False

    def is_administrator(self):
        return False


login_manager.anonymous_user = AnonymousUser


class Follow(Timestamp, db.Model):
    __tablename__ = "follows"
    __table_args__ = (
        CheckConstraint("follower_id <> followed_id", name="no_self_follow"),
    )
    follower_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    followed_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), primary_key=True, index=True
    )


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    username = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    role = db.relationship("Role", lazy="joined")
    confirmed = db.Column(db.Boolean, default=False, nullable=False)
    real_avatar = db.Column(db.String(80))
    about_me = db.Column(db.Text, default="", nullable=False)
    institute = db.Column(db.String(80), default="", nullable=False)
    member_since = db.Column(db.DateTime, default=now, nullable=False)
    last_seen = db.Column(db.DateTime)
    confirmation_sent = db.Column(db.DateTime)
    inbox_read_at = db.Column(db.DateTime)

    def __init__(self, **kwargs):
        if "role" not in kwargs and "role_id" not in kwargs:
            kwargs["role"] = db.session.scalar(select(Role).filter_by(name="User"))
        super().__init__(**kwargs)

    def can(self, perm):
        return bool(self.confirmed and self.role and self.role.has_permission(perm))

    def is_administrator(self):
        return self.can(Permission.ADMIN)

    def _serializer(self):
        return URLSafeTimedSerializer(
            current_app.secret_key, salt="forum.registration.v1"
        )

    def generate_confirmation_token(self):
        return self._serializer().dumps(self.id)

    def valid_confirmation(self, token):
        try:
            user_id = self._serializer().loads(
                token, max_age=current_app.config["CONFIRM_MAX_AGE"]
            )
        except BadData:
            return False
        return not self.confirmed and user_id == self.id

    @property
    def password(self):
        raise AttributeError("password is write-only")

    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)

    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_following(self, user):
        return db.session.get(Follow, (self.id, user.id)) is not None

    def is_followed_by(self, user):
        return db.session.get(Follow, (user.id, self.id)) is not None

    @property
    def followed_posts(self):
        return (
            select(Post)
            .join(Follow, Follow.followed_id == Post.author_id)
            .where(Follow.follower_id == self.id)
        )


class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Unicode(32), unique=True, nullable=False)
    icon = db.Column(db.String(32), nullable=False)
    position = db.Column(db.Integer, nullable=False)

    @staticmethod
    def insert_categories():
        # Retain the corresponding numeric IDs from the original BJUT forum.
        categories = [
            (7, "课程学习", "book-open"),
            (9, "校园生活", "house"),
            (2, "技术交流", "monitor"),
            (6, "社团活动", "users"),
            (12, "二手闲置", "backpack"),
            (1, "影音娱乐", "camera"),
            (13, "校园资讯", "landmark"),
        ]
        known = set(db.session.scalars(select(Category.id)))
        for pos, (key, name, icon) in enumerate(categories):
            if key not in known:
                db.session.add(Category(id=key, name=name, icon=icon, position=pos))
        db.session.commit()


class Post(Timestamp, db.Model):
    __tablename__ = "posts"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    body = db.Column(db.Text, nullable=False)
    body_html = db.Column(db.Text, nullable=False)
    author_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), index=True, nullable=False
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id"), index=True, nullable=False
    )
    author = db.relationship("User", lazy="joined")
    category = db.relationship("Category", lazy="joined")
    read_count = db.Column(db.Integer, default=0, nullable=False)
    edited_at = db.Column(db.DateTime)
    keyA = db.Column(db.String(32))
    keyB = db.Column(db.String(32))
    keyC = db.Column(db.String(32))
    keyD = db.Column(db.String(32))
    keyE = db.Column(db.String(32))

    @validates("body")
    def render_body(self, key, value):
        self.body_html = render_markdown(value)
        return value

    @property
    def keywords(self):
        return tuple(
            t for t in (self.keyA, self.keyB, self.keyC, self.keyD, self.keyE) if t
        )


class PostLike(Timestamp, db.Model):
    __tablename__ = "post_likes"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    post_id = db.Column(
        db.Integer, db.ForeignKey("posts.id"), primary_key=True, index=True
    )


class Bookmark(Timestamp, db.Model):
    __tablename__ = "bookmarks"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    post_id = db.Column(
        db.Integer, db.ForeignKey("posts.id"), primary_key=True, index=True
    )


class LAFPost(Timestamp, db.Model):
    __tablename__ = "lafposts"
    __table_args__ = (CheckConstraint("lorf IN ('lost','found')", name="valid_kind"),)
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    details = db.Column(db.Text, nullable=False)
    photo = db.Column(db.String(80))
    lorf = db.Column(db.String(8), nullable=False)
    resolved = db.Column(
        "statue", db.Boolean, default=False, nullable=False, index=True
    )
    location = db.Column(db.String(80), nullable=False)
    contact = db.Column(db.String(150), nullable=False)
    reward = db.Column(db.String(64), default="", nullable=False)
    body_html = db.Column(db.Text, nullable=False)
    author_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    author = db.relationship("User", lazy="joined")
    read_count = db.Column(db.Integer, default=0, nullable=False)

    @validates("details")
    def render_details(self, key, value):
        self.body_html = render_markdown(value)
        return value

    def can_view_contact(self, viewer):
        return viewer.can(Permission.COMMENT) and (
            not self.resolved or viewer.id == self.author_id
        )


class Comment(Timestamp, db.Model):
    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint(
            "(post_id IS NULL) <> (lafpost_id IS NULL)", name="one_comment_target"
        ),
    )
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.Text, nullable=False)
    body_html = db.Column(db.Text, nullable=False)
    disabled = db.Column(db.Boolean, default=False, nullable=False)
    author_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    post_id = db.Column(db.Integer, db.ForeignKey("posts.id"), index=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("comments.id"), index=True)
    lafpost_id = db.Column(db.Integer, db.ForeignKey("lafposts.id"), index=True)
    author = db.relationship("User", lazy="joined")
    parent = db.relationship("Comment", remote_side=[id], backref="replies")
    post = db.relationship("Post", backref="comments")
    lafpost = db.relationship("LAFPost", backref="comments")

    @validates("body")
    def render_body(self, key, value):
        self.body_html = render_markdown(value)
        return value


class Announcement(Timestamp, db.Model):
    __tablename__ = "Announcement"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    body = db.Column(db.Text, nullable=False)
    body_html = db.Column(db.Text, nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    author = db.relationship("User", lazy="joined")

    @validates("body")
    def render_body(self, key, value):
        self.body_html = render_markdown(value)
        return value
