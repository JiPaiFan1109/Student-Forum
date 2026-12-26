"""Fictional records for the independent --demo database. Never copy real users."""

import secrets
from datetime import timedelta

from sqlalchemy import select

from . import db
from .main.keyextract import refresh_keywords
from .models import (
    Announcement,
    Bookmark,
    Comment,
    Follow,
    LAFPost,
    Post,
    PostLike,
    Role,
    User,
    now,
)

DEMO_EMAILS = {"student": "reader@example.invalid", "admin": "editor@example.invalid"}
PEOPLE = [
    ("林小满", "计算机学院", "喜欢骑行，正在做一份校园自习地图。"),
    ("校园编辑部", "社区志愿者", "维护板块与公告，欢迎提供意见。"),
    ("许远", "图书馆志愿者", "在书架和球场之间来回跑。"),
    ("苏木", "软件工程", "记录做项目时遇到的小问题。"),
    ("小北", "摄影社", "傍晚六点，在操场等日落。"),
    ("周予安", "建筑学院", "做模型，也修旧物。"),
    ("阿澈", "理学部", "喜欢数学和乐队排练。"),
    ("温言", "人文社科", "读书会发起人。"),
    ("南风", "信息学部", "游泳，偶尔跑长距离。"),
    ("陈曦", "机械工程", "周二下午在创客空间值班。"),
]
# author, category, age in minutes, opening count, title, Markdown
DISCUSSIONS = [
    (
        2,
        9,
        18,
        128,
        "图书馆自习，哪一层的插座最多？",
        "这周在图书馆转了几圈，整理了几处适合带电脑自习的座位。三层靠窗的长桌采光好，四层东侧的插座更密。大家还有推荐的位置吗？\n\n"
        "### 我记录的三个区域\n\n- 三层南侧长桌，午后光线比较好。\n- 四层东侧，适合带电脑和充电器。\n- 一层入口旁，适合短时间查资料。\n\n如果遇到插座损坏，请交给服务台处理。",
    ),
    (
        3,
        2,
        48,
        96,
        "课程项目复盘：从一张混乱的表到三张关系表",
        "做选课系统时，我一开始把课程、学生和成绩都塞进同一张表，改一次课名就要更新几十行。拆出选课记录后，终于把重复选课的问题也解决了。\n\n"
        "给每条选课记录设置学生和课程的联合唯一约束。\n\n```sql\nUNIQUE (student_id, course_id)\n```\n\n大家如何记录重修和不同学期的成绩？",
    ),
    (
        4,
        6,
        126,
        82,
        "周六傍晚，沿着校园中轴线拍一组秋日色彩",
        "摄影社本周的主题是光影。下午四点半在图书馆南门集合，沿银杏路走到操场。手机和相机都可以，欢迎第一次参加的同学。",
    ),
    (
        6,
        7,
        215,
        75,
        "线性代数复习小组还缺两位同学",
        "想找两位同学一起复习特征值和矩阵对角化。打算每周在图书馆讨论两次，每次轮流讲一道题。",
    ),
    (
        0,
        9,
        390,
        56,
        "自习地图第一版整理好了，来补充几处安静的角落吧",
        "我按照开放时间、插座数量和安静程度整理了图书馆之外的自习空间。欢迎留下你常去的楼层和大概时段。",
    ),
    (
        5,
        12,
        1500,
        48,
        "转一套建筑制图工具，含三角板和圆规",
        "上学期制图课用过一套，刻度清楚，圆规带备用笔芯。可以在图书馆门口当面查看，想要的同学请在下面留言。",
    ),
    (
        7,
        1,
        1920,
        94,
        "读书会选书：如果从一部短篇开始，你会带哪一本？",
        "周五晚的读书会打算从短篇小说开始，每人分享一小段自己的阅读体验。我想带《边城》，也想看看大家的书单。",
    ),
    (
        8,
        6,
        3000,
        45,
        "操场夜跑，三公里和五公里分两组出发",
        "这周三晚上七点在操场看台集合，按平时习惯分组跑。结束后一起做拉伸，欢迎留言约同伴。",
    ),
    (
        9,
        2,
        3460,
        72,
        "第一次做 3D 打印，怎么安排支撑结构？",
        "在创客空间打印了两个外壳，弧面留下了一些支撑痕迹。试过换打印方向，想交流一下建模阶段可以做的调整。",
    ),
    (
        2,
        13,
        4500,
        181,
        "图书馆旧书交换日的志愿者分工",
        "交换日分成图书登记、分类上架和现场引导三个小组。请参加这次活动的志愿者提前看一下分工，有需要调整的时段可以回复。",
    ),
    (
        0,
        7,
        5800,
        123,
        "给数据结构实验留一份能复现的测试记录",
        "写完链表和栈的实验之后，我给每个函数补了空输入、单元素和重复元素三组测试。第二次改动时，这份测试记录帮我发现了边界错误。",
    ),
    (
        6,
        1,
        7400,
        62,
        "校乐队排练室的谱架借用流程",
        "上周开始负责乐队排练室的值班，整理了一下谱架和节拍器的借用流程。先检查编号，再填领用表。",
    ),
    (
        3,
        2,
        8510,
        113,
        "校园项目里如何给 SQLite 准备一套演示数据？",
        "最近把课程项目的演示库与日常开发库分开了。演示只放虚构的账号和帖子，初始化可以重复运行。",
    ),
    (
        4,
        9,
        12100,
        69,
        "图书馆到西门，哪条路的树荫最多？",
        "午休去西门取快递，绕过体育馆走小路多花两分钟，但大部分路都有树荫。欢迎补充其他路线。",
    ),
]


def seed_demo():
    if db.session.scalar(select(User.id).limit(1)) is not None:
        return
    clock = now()
    roles = {r.name: r for r in db.session.scalars(select(Role))}
    users = []
    for index, (name, institute, bio) in enumerate(PEOPLE):
        email = (
            [DEMO_EMAILS["student"], DEMO_EMAILS["admin"]][index]
            if index < 2
            else f"member{index}@example.invalid"
        )
        u = User(
            username=name,
            email=email,
            role=roles["Administrator" if index == 1 else "User"],
            password=secrets.token_urlsafe(28),
            confirmed=True,
            about_me=bio,
            institute=institute,
            member_since=clock - timedelta(days=95 - index),
        )
        users.append(u)
    db.session.add_all(users)
    db.session.flush()
    posts = []
    for who, cat, age, reads, title, body in DISCUSSIONS:
        post = Post(
            title=title,
            body=body,
            author_id=users[who].id,
            category_id=cat,
            timestamp=clock - timedelta(minutes=age),
            read_count=reads,
        )
        refresh_keywords(post)
        posts.append(post)
    db.session.add_all(posts)
    db.session.flush()
    for p, people in enumerate(
        [
            [0, 3, 5, 7, 8, 9],
            [2, 4, 5, 6, 8],
            [0, 2, 7, 8],
            [2, 3],
            [2, 4, 7],
            [7],
            [0, 2, 3],
            [2, 7],
            [3],
            [],
            [3, 5, 8],
            [8],
            [0, 4],
            [6],
        ]
    ):
        for i, who in enumerate(people, 1):
            db.session.add(
                PostLike(
                    post_id=posts[p].id,
                    user_id=users[who].id,
                    timestamp=posts[p].timestamp + timedelta(minutes=i),
                )
            )
    for i in (1, 6, 8):
        db.session.add(
            Bookmark(
                user_id=users[0].id,
                post_id=posts[i].id,
                timestamp=clock - timedelta(minutes=i + 4),
            )
        )
    for follower, author in [
        (0, 2),
        (0, 3),
        (0, 7),
        (5, 0),
        (3, 0),
        (7, 0),
        (2, 3),
        (8, 2),
    ]:
        db.session.add(
            Follow(follower_id=users[follower].id, followed_id=users[author].id)
        )
    notes = [
        (0, 0, "我常去四层东侧，有两排座位的插座就在桌面上。", None),
        (0, 2, "谢谢，我把这两排也加进自习地图。", 0),
        (0, 7, "三层北侧靠书架的座位很安静，适合阅读。", None),
        (1, 9, "重修可以加一个开课批次，把唯一约束放在学生和批次上。", None),
        (1, 3, "这样同一门课的不同学期也能区分开了。", 3),
        (2, 8, "想参加手机摄影组，可以带一个小三脚架吗？", None),
        (2, 4, "可以，拍摄时注意给行人留出通道。", 5),
        (3, 5, "我可以负责对角化那一节。", None),
        (4, 2, "教学楼二层中庭还有一排靠墙的自习桌。", None),
        (5, 7, "圆规的收纳盒还在吗？", None),
        (6, 6, "我想带一本科幻短篇集。", None),
        (8, 3, "可以把两个外壳分开打印，多试几种摆放角度。", None),
        (10, 9, "重复元素这组测试帮我发现了排序里的问题。", None),
    ]
    comments = []
    for i, (p, u, body, parent) in enumerate(notes):
        comment = Comment(
            post_id=posts[p].id,
            author_id=users[u].id,
            body=body,
            parent=comments[parent] if parent is not None else None,
            timestamp=posts[p].timestamp + timedelta(minutes=i + 5),
        )
        comments.append(comment)
        db.session.add(comment)
    for i, (who, kind, title, place, details, resolved) in enumerate(
        [
            (
                0,
                "lost",
                "深蓝色帆布笔袋",
                "图书馆三层",
                "内有两支黑色签字笔和一把透明直尺。侧边有一处手缝的小星星。",
                False,
            ),
            (
                5,
                "found",
                "银色保温杯",
                "东区篮球场",
                "在看台第二排捡到，已交到场馆服务台。请说明杯盖颜色后领取。",
                False,
            ),
            (
                4,
                "lost",
                "黑色相机镜头盖",
                "银杏路",
                "拍摄后发现镜头盖不见了，内侧贴有白色标签。",
                False,
            ),
            (
                7,
                "found",
                "折叠伞",
                "第一教学楼",
                "已由失主核对特征后取走，感谢大家帮忙。",
                True,
            ),
        ]
    ):
        item = LAFPost(
            author_id=users[who].id,
            lorf=kind,
            title=title,
            details=details,
            location=place,
            contact=f"邮箱联系 · item{i + 1}@example.invalid",
            resolved=resolved,
            timestamp=clock - timedelta(minutes=35 + 140 * i),
            read_count=18 - 2 * i,
        )
        db.session.add(item)
        if i == 0:
            db.session.add(
                Comment(
                    lafpost=item,
                    author_id=users[2].id,
                    body="服务台今天收到过一个蓝色笔袋，可以带上物品特征去问一下。",
                    timestamp=clock - timedelta(minutes=11),
                )
            )
    db.session.add(
        Announcement(
            title="图书馆周末开放时间调整",
            body="本周六、周日开放时间为 8:00 至 22:00。请在离开前带好个人物品。",
            author_id=users[1].id,
            timestamp=clock - timedelta(hours=6),
        )
    )
    db.session.commit()
