"""Read models shared by the forum feed and moderation screens."""

from collections import Counter
from datetime import timedelta

from flask import current_app, request
from flask_login import current_user
from sqlalchemy import func, select, union_all
from sqlalchemy.orm import aliased, joinedload

from .. import db
from ..models import (
    Announcement,
    Bookmark,
    Category,
    Comment,
    LAFPost,
    Post,
    PostLike,
    now,
)


def paginate(statement, size=None):
    page = max(1, min(request.args.get("page", 1, type=int), 100000))
    return db.paginate(
        statement,
        page=page,
        per_page=size or current_app.config["PAGE_SIZE"],
        error_out=False,
    )


def categories():
    return db.session.scalars(select(Category).order_by(Category.position)).all()


def recent_topics():
    # Each term counts once per post, and only terms already present in public posts qualify.
    rows = db.session.execute(
        select(Post.keyA, Post.keyB, Post.keyC, Post.keyD, Post.keyE)
        .where(Post.timestamp >= now() - timedelta(days=7))
        .order_by(Post.timestamp.desc(), Post.id.desc())
        .limit(250)
    )
    counter = Counter()
    for row in rows:
        counter.update(dict.fromkeys((term for term in row if term), 1))
    return counter.most_common(6)


def sidebar():
    return dict(
        categories=categories(),
        notice=db.session.scalar(
            select(Announcement).order_by(Announcement.id.desc()).limit(1)
        ),
        topics=recent_topics(),
        open_items=db.session.scalars(
            select(LAFPost)
            .filter_by(resolved=False)
            .order_by(LAFPost.timestamp.desc(), LAFPost.id.desc())
            .limit(2)
        ).all(),
    )


def _counts(key, ids, *conditions):
    return dict(
        db.session.execute(
            select(key, func.count()).where(key.in_(ids), *conditions).group_by(key)
        ).all()
    )


def prepare_posts(posts):
    """Load the counts and viewer flags in bulk, independent of page length."""
    if not posts:
        return
    ids = [p.id for p in posts]
    likes = _counts(PostLike.post_id, ids)
    replies = _counts(Comment.post_id, ids, Comment.disabled.is_(False))
    liked = set()
    saved = set()
    if current_user.is_authenticated:
        for model, group in ((PostLike, liked), (Bookmark, saved)):
            group.update(
                db.session.scalars(
                    select(model.post_id).where(
                        model.user_id == current_user.id, model.post_id.in_(ids)
                    )
                )
            )
    for post in posts:
        post.n_likes = likes.get(post.id, 0)
        post.n_comments = replies.get(post.id, 0)
        post.liked = post.id in liked
        post.saved = post.id in saved


def hot(statement):
    start = now() - timedelta(days=7)
    likes = (
        select(PostLike.post_id, func.count().label("n"))
        .where(PostLike.timestamp >= start)
        .group_by(PostLike.post_id)
        .subquery()
    )
    replies = (
        select(Comment.post_id, func.count().label("n"))
        .where(
            Comment.timestamp >= start,
            Comment.disabled.is_(False),
            Comment.post_id.is_not(None),
        )
        .group_by(Comment.post_id)
        .subquery()
    )
    # Group before joining, so two replies and three likes never become six of each.
    score = func.coalesce(likes.c.n, 0) + 2 * func.coalesce(replies.c.n, 0)
    return (
        statement.outerjoin(likes, Post.id == likes.c.post_id)
        .outerjoin(replies, Post.id == replies.c.post_id)
        .where(score > 0)
        .order_by(score.desc(), Post.timestamp.desc(), Post.id.desc())
    )


def recommended(viewer):
    actions = union_all(
        select(PostLike.post_id).filter_by(user_id=viewer.id),
        select(Bookmark.post_id).filter_by(user_id=viewer.id),
    ).subquery()
    top = db.session.scalars(
        select(Post.category_id)
        .join(actions, Post.id == actions.c.post_id)
        .group_by(Post.category_id)
        .order_by(func.count().desc(), Post.category_id)
        .limit(2)
    ).all()
    stmt = select(Post).where(
        Post.author_id != viewer.id, ~Post.id.in_(select(actions.c.post_id))
    )
    if top:
        stmt = stmt.where(Post.category_id.in_(top))
    return stmt, bool(top)


def inbox(viewer):
    parent = aliased(Comment)
    return (
        select(Comment)
        .outerjoin(Post, Post.id == Comment.post_id)
        .outerjoin(LAFPost, LAFPost.id == Comment.lafpost_id)
        .outerjoin(parent, parent.id == Comment.parent_id)
        .where(
            Comment.disabled.is_(False),
            Comment.author_id != viewer.id,
            (Post.author_id == viewer.id)
            | (LAFPost.author_id == viewer.id)
            | ((parent.author_id == viewer.id) & parent.disabled.is_(False)),
        )
        .options(joinedload(Comment.post), joinedload(Comment.lafpost))
        .order_by(Comment.timestamp.desc(), Comment.id.desc())
    )
