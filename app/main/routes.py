"""Public discussions, category feeds, follows and saved posts."""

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
from flask_login import current_user
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from wtforms import SelectChoice

from .. import db
from ..decorators import admin_required, permission_required
from ..models import (
    Announcement,
    Bookmark,
    Category,
    Comment,
    Follow,
    LAFPost,
    Permission,
    Post,
    PostLike,
    User,
    now,
)
from . import main
from .forms import (
    AnnouncementForm,
    CommentForm,
    EditProfileForm,
    LostAndFoundForm,
    PostForm,
)
from .keyextract import refresh_keywords
from .media import picture_response, store_picture
from .queries import (
    categories,
    hot,
    inbox,
    paginate,
    prepare_posts,
    recommended,
    sidebar,
)


def record(model, key):
    if not 0 < key <= 2**31 - 1:
        abort(404)
    return db.get_or_404(model, key)


def student(username):
    return db.one_or_404(select(User).filter_by(username=username, confirmed=True))


def query_text():
    return request.args.get("q", "").strip()[:80]


def target_state():
    if request.form.get("active") not in {"1", "0"}:
        abort(400)
    return request.form["active"] == "1"


def set_link(model, enabled=None, **keys):
    """Use an explicit desired state, so a repeated request is safe."""
    if enabled is None:
        enabled = target_state()
    row = db.session.scalar(select(model).filter_by(**keys))
    if enabled and row is None:
        db.session.add(model(**keys))
    elif not enabled and row is not None:
        db.session.delete(row)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if not enabled or not db.session.scalar(select(model).filter_by(**keys)):
            raise


@main.app_template_global()
def page_url(page):
    args = {
        key: request.args[key]
        for key in ("category", "sort", "status", "kind", "hidden", "q")
        if key in request.args
    }
    return url_for(request.endpoint, **request.view_args, **args, page=page)


@main.app_context_processor
def common():
    unread = False
    if (
        current_user.is_authenticated
        and current_user.confirmed
        and db.session.is_active
    ):
        stmt = inbox(current_user).with_only_columns(Comment.id)
        if current_user.inbox_read_at is not None:
            stmt = stmt.where(Comment.timestamp > current_user.inbox_read_at)
        unread = db.session.scalar(stmt.limit(1)) is not None
    return {"unread": unread}


def feed(kind):
    query = query_text()
    category_id = request.args.get("category", 0, type=int)
    if category_id:
        record(Category, category_id)
    personal = False
    stmt = select(Post)
    if kind == "followed":
        stmt = current_user.followed_posts
    elif kind == "bookmarks":
        stmt = stmt.join(Bookmark, Bookmark.post_id == Post.id).where(
            Bookmark.user_id == current_user.id
        )
        stmt = stmt.order_by(Bookmark.timestamp.desc())
    elif kind == "recommended":
        stmt, personal = recommended(current_user)
    if query:
        stmt = stmt.where(
            Post.title.icontains(query, autoescape=True)
            | Post.body.icontains(query, autoescape=True)
        )
    if category_id:
        stmt = stmt.where(Post.category_id == category_id)
    if kind == "hot":
        stmt = hot(stmt)
    else:
        stmt = stmt.order_by(Post.timestamp.desc(), Post.id.desc())
    posts = paginate(stmt)
    prepare_posts(posts.items)
    return render_template(
        "index.html",
        posts=posts,
        kind=kind,
        q=query,
        category_id=category_id,
        personal=personal,
        **sidebar(),
    )


@main.get("/")
def index():
    return feed("hot" if request.args.get("sort") == "hot" else "latest")


@main.get("/all")
def show_all():
    return redirect(url_for(".index"))


@main.get("/followed")
@permission_required(Permission.FOLLOW)
def show_followed():
    return feed("followed")


@main.get("/bookmarks")
@permission_required(Permission.COMMENT)
def bookmarks():
    return feed("bookmarks")


@main.get("/recommended")
@permission_required(Permission.COMMENT)
def suggestions():
    return feed("recommended")


@main.get("/inbox")
@permission_required(Permission.COMMENT)
def messages():
    return render_template(
        "activity.html", entries=paginate(inbox(current_user)), profile=None
    )


@main.post("/inbox/read")
@permission_required(Permission.COMMENT)
def mark_read():
    current_user.inbox_read_at = now()
    db.session.commit()
    return redirect(url_for(".messages"))


def compose(item=None):
    form = PostForm(obj=item)
    form.category_id.choices = [SelectChoice(str(c.id), c.name) for c in categories()]
    if form.validate_on_submit():
        if item is None:
            item = Post(author_id=current_user.id)
            db.session.add(item)
        else:
            item.edited_at = now()
        item.category_id = form.category_id.data
        item.title = form.title.data
        item.body = form.body.data
        refresh_keywords(item)
        db.session.commit()
        return redirect(url_for(".post", id=item.id))
    return render_template("edit_post.html", form=form, item=item)


@main.route("/new", methods=["GET", "POST"])
@permission_required(Permission.WRITE)
def create_post():
    return compose()


@main.route("/edit/<int:id>", methods=["GET", "POST"])
@permission_required(Permission.WRITE)
def edit(id):
    item = record(Post, id)
    if item.author_id != current_user.id:
        abort(403)
    return compose(item)


@main.post("/post/<int:id>/<any(like,bookmark):action>")
@permission_required(Permission.COMMENT)
def react(id, action):
    item = record(Post, id)
    if action == "like" and item.author_id == current_user.id:
        abort(403)
    set_link(
        PostLike if action == "like" else Bookmark, user_id=current_user.id, post_id=id
    )
    if action == "bookmark" and request.accept_mimetypes.best == "application/json":
        return {"saved": target_state()}
    if request.form.get("origin") == "bookmarks":
        return redirect(url_for(".bookmarks"))
    return redirect(url_for(".post", id=id))


def note_read(item):
    if request.method != "GET":
        return
    key = f"{item.__tablename__}:{item.id}"
    recent = session.get("recent_reads", [])
    if key not in recent:
        model = type(item)
        db.session.execute(
            update(model)
            .where(model.id == item.id)
            .values(read_count=model.read_count + 1)
        )
        db.session.commit()
        session["recent_reads"] = [*recent[-59:], key]


def discussion(item):
    lost = isinstance(item, LAFPost)
    target = Comment.lafpost_id if lost else Comment.post_id
    belongs = target == item.id
    roots = select(Comment).where(belongs, Comment.parent_id.is_(None))
    form = CommentForm()
    if request.method == "POST":
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        if not current_user.confirmed:
            return redirect(url_for("auth.unconfirmed"))
        if not current_user.can(Permission.COMMENT):
            abort(403)
        if form.validate_on_submit():
            parent_id = None
            raw = request.form.get("parent", "")
            if raw:
                if not raw.isascii() or not raw.isdigit() or len(raw) > 10:
                    abort(400)
                # A reply must belong to this exact thread and be a visible root.
                parent = db.session.scalar(
                    roots.where(Comment.id == int(raw), Comment.disabled.is_(False))
                )
                if not parent:
                    abort(400)
                parent_id = parent.id
            reply = Comment(
                author_id=current_user.id,
                body=form.body.data,
                parent_id=parent_id,
                post_id=None if lost else item.id,
                lafpost_id=item.id if lost else None,
            )
            db.session.add(reply)
            db.session.commit()
            return redirect(url_for(".jump", id=reply.id))
    note_read(item)
    page = paginate(roots.order_by(Comment.id), size=15)
    grouped = {comment.id: [] for comment in page.items}
    if grouped:
        children = db.session.scalars(
            select(Comment)
            .where(belongs, Comment.parent_id.in_(grouped))
            .order_by(Comment.id)
        )
        for comment in children:
            grouped[comment.parent_id].append(comment)
    n = db.session.scalar(
        select(func.count(Comment.id)).where(belongs, Comment.disabled.is_(False))
    )
    extra = {}
    if not lost:
        prepare_posts([item])
        extra["related"] = db.session.scalars(
            select(Post)
            .where(Post.category_id == item.category_id, Post.id != item.id)
            .order_by(Post.timestamp.desc(), Post.id.desc())
            .limit(4)
        ).all()
    return render_template(
        "lpost.html" if lost else "post.html",
        item=item,
        form=form,
        roots=page,
        grouped=grouped,
        total=n,
        **extra,
    )


@main.get("/comment/<int:id>")
def jump(id):
    comment = record(Comment, id)
    if comment.disabled and not current_user.can(Permission.MODERATE):
        abort(404)
    target = Comment.post_id if comment.post_id else Comment.lafpost_id
    item_id = comment.post_id or comment.lafpost_id
    root = comment.parent_id or id
    before = db.session.scalar(
        select(func.count(Comment.id)).where(
            target == item_id, Comment.parent_id.is_(None), Comment.id < root
        )
    )
    return redirect(
        url_for(
            ".post" if comment.post_id else ".lpost",
            id=item_id,
            page=before // 15 + 1,
            _anchor=f"c-{id}",
        )
    )


@main.route("/post/<int:id>", methods=["GET", "POST"])
def post(id):
    return discussion(record(Post, id))


@main.route("/lpost/<int:id>", methods=["GET", "POST"])
def lpost(id):
    return discussion(record(LAFPost, id))


@main.get("/lost&found")
def lindex():
    kind = request.args.get("kind", "")
    status = request.args.get("status", "open")
    q = query_text()
    stmt = select(LAFPost)
    if kind in ("lost", "found"):
        stmt = stmt.filter_by(lorf=kind)
    if status != "all":
        stmt = stmt.filter_by(resolved=status == "resolved")
    if q:
        stmt = stmt.where(
            LAFPost.title.icontains(q, autoescape=True)
            | LAFPost.location.icontains(q, autoescape=True)
            | LAFPost.details.icontains(q, autoescape=True)
        )
    results = paginate(stmt.order_by(LAFPost.timestamp.desc(), LAFPost.id.desc()))
    return render_template("lindex.html", items=results, kind=kind, status=status, q=q)


@main.route("/lost/new", methods=["GET", "POST"])
@permission_required(Permission.WRITE)
def new_lost():
    form = LostAndFoundForm()
    if form.validate_on_submit():
        try:
            photo = store_picture(form.photo, 1440)
        except ValueError as error:
            form.photo.errors.append(str(error))
        else:
            item = LAFPost(
                author_id=current_user.id,
                photo=photo,
                title=form.title.data,
                location=form.location.data,
                details=form.details.data,
                lorf=form.lorf.data,
                contact=form.contact.data,
                reward=form.reward.data,
            )
            db.session.add(item)
            db.session.commit()
            return redirect(url_for(".lpost", id=item.id))
    return render_template("lost_form.html", form=form)


@main.post("/lpost/<int:id>/resolve")
@permission_required(Permission.WRITE)
def resolve(id):
    item = record(LAFPost, id)
    if current_user.id != item.author_id:
        abort(403)
    item.resolved = target_state()
    db.session.commit()
    flash(
        "已标记为办结，联系方式已对其他人隐藏。"
        if item.resolved
        else "已重新开放这条信息。",
        "success",
    )
    return redirect(url_for(".lpost", id=id))


@main.get("/lpost/<int:id>/photo")
def photo(id):
    item = record(LAFPost, id)
    if not item.photo:
        abort(404)
    return picture_response(item.photo)


@main.get("/user/<username>")
def user(username):
    person = student(username)
    posts = paginate(
        select(Post)
        .filter_by(author_id=person.id)
        .order_by(Post.timestamp.desc(), Post.id.desc())
    )
    prepare_posts(posts.items)
    fans = db.session.scalar(
        select(func.count()).select_from(Follow).filter_by(followed_id=person.id)
    )
    follows = db.session.scalar(
        select(func.count()).select_from(Follow).filter_by(follower_id=person.id)
    )
    items = db.session.scalars(
        select(LAFPost)
        .filter_by(author_id=person.id)
        .order_by(LAFPost.id.desc())
        .limit(6)
    ).all()
    return render_template(
        "user.html",
        profile=person,
        posts=posts,
        fans=fans,
        follows=follows,
        items=items,
    )


@main.get("/ucomments/<username>")
def ucomments(username):
    person = student(username)
    stmt = (
        select(Comment)
        .filter_by(author_id=person.id, disabled=False)
        .options(joinedload(Comment.post), joinedload(Comment.lafpost))
        .order_by(Comment.id.desc())
    )
    return render_template("activity.html", profile=person, entries=paginate(stmt))


@main.route("/edit-profile", methods=["GET", "POST"])
@permission_required(Permission.WRITE)
def edit_profile():
    form = EditProfileForm(obj=current_user)
    if form.validate_on_submit():
        try:
            picture = store_picture(form.avatar, 448)
        except ValueError as error:
            form.avatar.errors.append(str(error))
        else:
            if picture:
                current_user.real_avatar = picture
            current_user.institute = form.institute.data
            current_user.about_me = form.about_me.data
            db.session.commit()
            return redirect(url_for(".user", username=current_user.username))
    return render_template("userinfo.html", form=form)


@main.get("/avatar/<int:id>")
def avatar(id):
    person = record(User, id)
    if not person.real_avatar:
        abort(404)
    return picture_response(person.real_avatar)


@main.post("/follow/<username>", defaults={"enabled": True})
@main.post("/unfollow/<username>", defaults={"enabled": False}, endpoint="unfollow")
@permission_required(Permission.FOLLOW)
def follow(username, enabled):
    person = student(username)
    if person.id == current_user.id:
        abort(400)
    set_link(Follow, enabled, follower_id=current_user.id, followed_id=person.id)
    return redirect(url_for(".user", username=person.username))


def follow_list(username, followers):
    person = student(username)
    join_key, filter_key = (
        (Follow.follower_id, Follow.followed_id)
        if followers
        else (Follow.followed_id, Follow.follower_id)
    )
    stmt = (
        select(User)
        .join(Follow, User.id == join_key)
        .where(filter_key == person.id)
        .order_by(Follow.timestamp.desc(), User.id)
    )
    return render_template(
        "followers.html", profile=person, followers=followers, people=paginate(stmt)
    )


@main.get("/followers/<username>")
def followers(username):
    return follow_list(username, True)


@main.get("/followed_by/<username>")
def followed_by(username):
    return follow_list(username, False)


@main.get("/announcement")
def announcement():
    return render_template(
        "announcement.html",
        entries=paginate(select(Announcement).order_by(Announcement.id.desc())),
    )


@main.post("/announcement")
@admin_required
def announce():
    form = AnnouncementForm()
    if form.validate_on_submit():
        db.session.add(
            Announcement(
                author_id=current_user.id, title=form.title.data, body=form.body.data
            )
        )
        db.session.commit()
        return redirect(url_for(".announcement"))
    flash("请填写公告标题和内容，并检查长度。", "warning")
    return redirect(url_for(".administrator", _anchor="publish"))
