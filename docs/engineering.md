# 工程说明

[回到项目首页](../README.md) · [应用工厂](../app/__init__.py) · [数据模型](../app/models.py) · [演示库](../app/seed.py) · [测试目录](../tests)

## 应用如何组织

`create_app` 负责初始化 Flask、数据库和登录会话。`auth` 蓝图管理注册、登录与邮箱确认，`main` 蓝图管理讨论、失物招领、成员关系和管理页面。服务端渲染 Jinja 模板，主页收藏按钮使用 Fetch 做局部更新。浏览器禁用 JavaScript 时，仍可用原生表单完成收藏、发帖、回复等操作。

| 文件 | 要解决的问题 |
| --- | --- |
| [config.py](../config.py) | 区分本机、测试与生产配置，未配置邮件服务或密钥时阻止生产模式启动 |
| [app/auth/routes.py](../app/auth/routes.py) | 验证账号，限制登录后跳转地址，处理注册和确认链接 |
| [app/main/routes.py](../app/main/routes.py) | 处理帖子、评论、失物状态、收藏与关注，检查帖子归属和作者身份 |
| [app/main/queries.py](../app/main/queries.py) | 分页、批量查询互动数、热门排序、推荐板块和未读回复 |
| [app/main/keyextract.py](../app/main/keyextract.py) | 使用本地词典提取公开内容的关键词 |
| [app/main/media.py](../app/main/media.py) | 验证、缩放并重新编码用户上传的照片与头像 |
| [app/main/echarts.py](../app/main/echarts.py) | 管理回复可见性、统计、图表配置和数据表 |

## 数据与操作约束

### 账号和权限

沿用 `Role` 的权限位设计，注册时只分配普通用户角色。角色从数据库加载。邮箱确认前，可以浏览公开内容，无法发帖、提交回复、收藏、关注或读取单独的联系方式字段。

| 操作 | 游客或未确认 | 已确认用户 | 版主 | 管理员 |
| --- | :---: | :---: | :---: | :---: |
| 查看普通帖子和失物描述 | 可以 | 可以 | 可以 | 可以 |
| 发帖、回复、关注、收藏 | — | 可以 | 可以 | 可以 |
| 修改普通帖子、办结或重新开放失物记录 | — | 仅本人 | 仅本人 | 仅本人 |
| 查看办结记录的联系方式 | — | 仅本人 | 仅本人 | 仅本人 |
| 隐藏和恢复回复 | — | — | 可以 | 可以 |
| 发布公告、访问看板与统计 API | — | — | — | 可以 |

密码通过 Werkzeug 的密码哈希接口保存。邮箱确认令牌使用 itsdangerous 签发，绑定用户编号，有效期一小时。打开邮件链接后还要登录对应账号并提交确认表单。确认完成后，再次使用原链接不会重复执行确认。生产模式下成功发送确认邮件后有一分钟重发间隔。

### 关系和讨论

- `Follow`、`PostLike` 和 `Bookmark` 各自使用两个外键组成主键。重复点击“收藏”仍然只有一条关联，取消收藏不会撤销点赞。不能关注自己或给自己的帖子点赞。
- `Comment` 的数据库约束要求普通讨论和失物记录两个外键恰好有一个非空。提交楼中楼回复时，服务器还会核对父评论属于当前内容、可见且位于顶层。顶层每页 15 条，回复链接会定位到父评论所属页。
- 消息箱展示别人对自己帖子、失物记录和顶层回复的可见回应。点击“全部标记为已读”会记录时间。版主隐藏的回复保留在数据库中，公开页显示占位，热门分和看板不再计入。
- 浏览次数在当前会话内对最近 60 条访问记录去重，使用数据库表达式自增。该字段只作浏览提示，不表示独立访客数。

### 热门、推荐和热词

热门榜只展示近七天有有效互动的帖子。点赞和可见回复先各自按帖子编号聚合，再与主表外连接。最终按照 `点赞数 + 2 × 回复数` 排序，同分时优先显示新帖，再用帖子编号稳定排序。列表中的赞和回复数则显示累计总数，二者的时间范围不同。

推荐按用户的现有点赞和收藏统计板块，每个动作计一次。对一篇帖子同时点赞和收藏会贡献两次。选得分最高的至多两个板块，排除自己发的、已赞或已收藏的内容，再按时间排列。没有互动记录时展示其他用户的新帖。

发布或编辑帖子时，将标题重复一次，与正文一起送入 Jieba 的 TF-IDF 提取器。首页在最近七天发布的至多 250 篇公开帖子里统计各关键词覆盖的帖子数，显示前六项。搜索功能按标题和正文匹配，应用不会把用户的输入存入热词表。部署时还要控制服务器访问日志对查询参数的记录。

### 内容、照片与联系方式

Markdown 先转换为 HTML，再通过 nh3 按标签、属性和链接协议清理。头像和物品图片使用 Pillow 解析，仅接收静态 JPEG、PNG 或 WebP。每个请求最多 5 MiB，单张图最多 4 MiB、1200 万像素。头像长边上限 448 像素，物品照片长边上限 1440 像素。服务端将其重新编码为 JPEG，通过对应用户或物品编号访问。

物品照片、正文和回复是公开内容，应用不会自动识别图片中的敏感文字。联系方式单独存储，页面按登录和办结状态决定是否输出。办结只改变显示权限，数据库里的记录仍在。已被他人看到或复制的内容无法追溯收回。

### 统计范围

管理看板使用 SQLite 的日期函数，将 UTC 时间转换到 UTC+8 后按日聚合最近七个自然日，不足的日期补零。公开回复同时包含普通帖子和失物记录下的可见回复。板块分布只统计普通帖子。管理员可以从 `GET /admin/stats` 读取这组汇总值，响应中没有邮箱和联系方式。

## 运行模式

```bash
python manage.py --demo
# 可选端口
python manage.py --demo --port 5050
```

- **本地演示**使用 `instance/demo.sqlite`。第一次启动写入虚构账号和示例内容。固定学生和管理员的体验入口只在这一模式启用，演示会话与普通会话使用不同的 Cookie 名称与签名密钥。
- **普通开发**通过 `python manage.py` 启动，数据库是 `instance/campus.sqlite`。仅在本机开发时使用模拟确认。未指定密钥时，服务重启会使会话失效。普通开发库和演示库都不会读取旧仓库的 `data.sqlite`。
- **自动化测试**使用 `create_app("testing")`，默认采用内存 SQLite，上传文件和词典缓存写入测试临时目录。测试中的 SMTP 发送使用替身。带 CSRF 的完整表单另有专门测试。

本地启动入口使用 [Waitress](https://github.com/Pylons/waitress)（ZPL 2.1）监听回环地址，同时处理页面与静态文件请求。静态 URL 带有基于文件修改时间的版本号，允许缓存一小时。登录状态、消息和用户资料等动态页面不允许存储在缓存中。

在同一个运行环境下，维护者可通过以下本地 CLI 为已确认账号指定管理员角色。请先核对目标库和账号。此命令不向公众提供网页入口。

```bash
python -m flask --app app grant-admin member@example.com
```

### 对外运行前

本项目面向本地演示，未连接真实校园用户系统。若作为网络服务使用，应从 WSGI 服务器调用 `app:create_app()`，在 HTTPS 下配置以下环境变量。`manage.py` 仅用于本地，其命令行在生产模式下会退出。

| 环境变量 | 说明 |
| --- | --- |
| `FORUM_ENV=production` | 关闭演示账号和模拟确认，启用安全 Cookie |
| `FORUM_SECRET_KEY` | 保持稳定的随机密钥，至少 32 个字符，放在运行环境中 |
| `FORUM_PUBLIC_URL` | 外部 HTTPS 站点源地址，如 `https://forum.example.org`。用于构造邮件确认链接和限定主机名 |
| `MAIL_SERVER`、`MAIL_DEFAULT_SENDER` | SMTP 服务器与发送地址，使用 STARTTLS |
| `MAIL_PORT`、`MAIL_USERNAME`、`MAIL_PASSWORD` | 端口默认 587，用户名和密码按服务提供方要求配置 |

实际运营还需要邮件发送限额和登录限速、数据备份、用户申诉流程、照片清理策略及数据库版本迁移。当前应用会在首次运行时建表，不会自动升级旧版数据库。SQLite 适合本地试用，迁移到其他数据库时需要改写看板的日期聚合，并重新验证事务与并发行为。

## 验证

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check app tests manage.py config.py
python -m ruff format --check app tests manage.py config.py
```

| 测试 | 重点 |
| --- | --- |
| [注册与会话](../tests/test_accounts.py) | 令牌过期和跨账号使用、邮件失败重试、跨站请求防护、生产配置 |
| [讨论与查询](../tests/test_discussions.py) | 热门排序、幂等操作、楼中楼范围、跨页定位、推荐与私有收藏 |
| [失物招领](../tests/test_lost_found.py) | 办结与重开、登录前后 HTML、错误文件、图片大小和格式 |
| [管理员与版主](../tests/test_admin.py) | 角色边界、公告、回复可见性、日期边界及演示数据重复初始化 |

## 组件来源和许可

Python 依赖及范围列于 [requirements.txt](../requirements.txt)。前端静态库直接随仓库提供，不需要打包步骤。表中的许可证只适用于对应第三方组件。

| 来源 | 用途与许可 |
| --- | --- |
| [Flask](https://github.com/pallets/flask)、[Flask-SQLAlchemy](https://github.com/pallets-eco/flask-sqlalchemy)、[SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy) | 应用和数据层。Flask 系列使用 BSD 许可，SQLAlchemy 使用 MIT |
| [Flask-Login](https://github.com/maxcountryman/flask-login)、[Flask-WTF](https://github.com/pallets-eco/flask-wtf)、[WTForms](https://github.com/pallets-eco/wtforms)、[Flask-Mail](https://github.com/pallets-eco/flask-mail) | 登录 MIT，表单和邮件 BSD。确认链接以 [itsdangerous](https://github.com/pallets/itsdangerous) 签名 |
| [Python-Markdown](https://github.com/Python-Markdown/markdown)、[nh3](https://github.com/messense/nh3)、[Pillow](https://github.com/python-pillow/Pillow) | 内容渲染、HTML 清理和图片处理，分别为 BSD-3-Clause、MIT 和 MIT-CMU |
| [Jieba](https://github.com/fxsjy/jieba) 与 [PyEcharts](https://github.com/pyecharts/pyecharts) | 中文分词和图表配置，均为 MIT。首次分词会在本机生成缓存 |
| [Bootstrap 5.3.8](https://github.com/twbs/bootstrap) | 表单、按钮及基础样式，[MIT](../app/static/vendor/LICENSE-bootstrap)。社区其余样式与公告插画位于 [static](../app/static) |
| [Apache ECharts 5.6.0](https://github.com/apache/echarts) | 管理看板，[Apache-2.0](../app/static/vendor/LICENSE-echarts)、[NOTICE](../app/static/vendor/NOTICE-echarts)、[d3 声明](../app/static/vendor/LICENSE-d3) |
| [Lucide 0.468.0](https://github.com/lucide-icons/lucide) | 本地 SVG 图标，[ISC 和 Feather MIT](../app/static/lucide/LICENSE) |
