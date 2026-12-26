"""Administrator metrics use the same stored posts and visibility rules as the feed."""

import json
from datetime import datetime, time, timedelta

from flask import abort, jsonify, redirect, render_template, request, url_for
from pyecharts import options as opts
from pyecharts.charts import Bar, Line
from sqlalchemy import func, select

from .. import db
from ..decorators import admin_required, permission_required
from ..models import Category, Comment, LAFPost, Permission, Post, User, now
from . import main
from .forms import AnnouncementForm
from .queries import paginate

CAMPUS_OFFSET = timedelta(hours=8)


def count(model, *where):
    return db.session.scalar(select(func.count()).select_from(model).where(*where))


def stats():
    today = (now() + CAMPUS_OFFSET).date()
    start = today - timedelta(days=6)
    since = datetime.combine(start, time.min) - CAMPUS_OFFSET
    days = [start + timedelta(days=i) for i in range(7)]

    def series(model, *where):
        # This project uses SQLite. Bucket by campus day, including days without events.
        day = func.date(model.timestamp, "+8 hours")
        rows = db.session.execute(
            select(day, func.count(model.id))
            .where(model.timestamp >= since, *where)
            .group_by(day)
        ).all()
        values = dict(rows)
        return [values.get(d.isoformat(), 0) for d in days]

    groups = db.session.execute(
        select(Category.name, func.count(Post.id))
        .outerjoin(Post, Post.category_id == Category.id)
        .group_by(Category.id)
        .order_by(func.count(Post.id).desc(), Category.position)
    ).all()
    return {
        "students": count(User, User.confirmed.is_(True)),
        "posts": count(Post),
        "comments": count(Comment, Comment.disabled.is_(False)),
        "open": count(LAFPost, LAFPost.resolved.is_(False)),
        "resolved": count(LAFPost, LAFPost.resolved.is_(True)),
        "days": [d.strftime("%m/%d") for d in days],
        "daily_posts": series(Post),
        "daily_comments": series(Comment, Comment.disabled.is_(False)),
        "categories": [row[0] for row in groups],
        "distribution": [row[1] for row in groups],
    }


def chart_options(data):
    line = Line().add_xaxis(data["days"])
    for name, field in (("帖子", "daily_posts"), ("回复", "daily_comments")):
        line.add_yaxis(
            name,
            data[field],
            is_smooth=False,
            symbol="circle",
            symbol_size=6,
            label_opts=opts.LabelOpts(is_show=False),
            linestyle_opts=opts.LineStyleOpts(width=3),
        )
    bars = (
        Bar()
        .add_xaxis(data["categories"][::-1])
        .add_yaxis(
            "帖子",
            data["distribution"][::-1],
            category_gap="48%",
            itemstyle_opts=opts.ItemStyleOpts(border_radius=[0, 4, 4, 0]),
            label_opts=opts.LabelOpts(position="right"),
        )
    )
    bars.reversal_axis()
    options = []
    for index, chart in enumerate((line, bars)):
        obj = json.loads(chart.dump_options_with_quotes())
        obj.update(
            color=["#235ed6", "#159478"],
            animation=False,
            grid={
                "top": 46 if not index else 6,
                "left": 8,
                "right": 28,
                "bottom": 12,
                "containLabel": True,
            },
            tooltip={"trigger": "axis", "renderMode": "richText", "confine": True},
            legend={"show": index == 0, "right": 8, "top": 2},
        )
        obj["xAxis"][0].update(
            axisTick={"show": False},
            axisLine={"show": False},
            axisLabel={"color": "#566780"},
        )
        obj["yAxis"][0].update(
            axisTick={"show": False},
            axisLine={"show": False},
            axisLabel={"color": "#566780"},
        )
        obj["xAxis" if index else "yAxis"][0].update(
            type="value",
            minInterval=1,
            splitLine={"lineStyle": {"type": "dashed", "color": "#e3eaf4"}},
        )
        options.append(obj)
    return options


@main.get("/administrator")
@admin_required
def administrator():
    data = stats()
    return render_template(
        "administrator.html",
        data=data,
        options=chart_options(data),
        form=AnnouncementForm(),
    )


@main.get("/administrator2")
@main.get("/administrator3")
@admin_required
def legacy_admin():
    return redirect(url_for(".administrator"))


@main.get("/admin/stats")
@admin_required
def statistics():
    return jsonify(stats())


@main.get("/moderate")
@permission_required(Permission.MODERATE)
def moderate():
    hidden = request.args.get("hidden") == "1"
    stmt = select(Comment).filter_by(disabled=hidden).order_by(Comment.id.desc())
    return render_template("moderate.html", entries=paginate(stmt), hidden=hidden)


@main.post("/moderate/<int:id>")
@permission_required(Permission.MODERATE)
def moderate_comment(id):
    active = request.form.get("hidden")
    if active not in {"1", "0"} or not 0 < id <= 2**31 - 1:
        abort(400)
    comment = db.get_or_404(Comment, id)
    comment.disabled = active == "1"
    db.session.commit()
    return redirect(url_for(".moderate", hidden=int(comment.disabled)))
