# BJUT Student Forum

[中文](../README.md) · [Lost and found](images/lost.png) · [Dashboard](images/dashboard.png) · [Queries](../app/main/queries.py) · [Tests](../tests)

A student leaves a pencil case in the library. How can classmates help without publishing the owner's email address? And who should still see it once the item is back?

This personal **Flask** project combines campus discussions with a lost-and-found board. Students can ask questions, follow authors, save posts and receive replies. Moderators manage replies, while administrators publish announcements and inspect aggregate activity. The interface is in Chinese. This project is independent of the university.

![Campus feed with topic filters, discussions, announcements and open lost-and-found listings](images/forum.png)

## A listing from start to finish

1. **Post a notice.** The title, location, description and optional photo are public. The separate contact field is excluded from the HTML sent to guests and unconfirmed users.
2. **Follow a lead.** A signed-in user with a confirmed email can view the contact field and post a reply. The author's inbox links to the correct page and comment. Email confirmation does not establish university affiliation.
3. **Close the case.** Only the author can resolve or reopen the listing. Once resolved, only the author sees the contact field, even when another viewer is an administrator. The public discussion remains visible.

[See the owner's view](images/lost.png) · [Read the visibility tests](../tests/test_lost_found.py)

## How the feed works

| View | Selection rule |
| --- | --- |
| Latest and following | Sort by publication time. Filter by author relationships, category or literal search across titles and bodies. |
| Popular | Within a rolling seven days, one current like scores one point and each visible reply scores two. Views have no effect. |
| Recommended | Use the two categories with the most likes and bookmarks from the viewer. Skip their own posts and those already liked or saved. New users see recent posts by others. |
| Topics | Extract up to five TF-IDF terms per public discussion, then count the posts mentioning each selected term. No search history is needed. |

**Why aggregate before joining?** With three likes and two replies, a direct join could produce six rows for a single post. The [feed query](../app/main/queries.py) counts each relation first, then joins those totals. This post correctly scores seven, just below a post with four replies and no likes. The [regression suite](../tests/test_discussions.py) checks that ordering.

## Community metrics

![Administration view with confirmed accounts, public replies, open notices and two aggregate charts](images/dashboard.png)

The [admin dashboard](../app/main/echarts.py) groups activity by campus date in UTC+8 and includes days with no posts. The demo starts with 14 visible replies. Hiding one changes the total to 13, restoring it brings the total back to 14. The same role checks apply to the HTML dashboard and its JSON endpoint.

## Run the demo

Use Python 3.11 at the project root.

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell uses .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python manage.py --demo
```

Open the [local site](http://127.0.0.1:5002), click **登录** (sign in) and choose **学生体验** (student) or **管理员体验** (administrator). **失物招领** is the lost-and-found board. To switch accounts, open the avatar menu and choose **退出登录**.

- The [fictional seed data](../app/seed.py) uses `instance/demo.sqlite`. Changes persist between demo runs.
- `python manage.py` uses a separate `instance/campus.sqlite` without demo sign-in. Local development provides a simulated confirmation button. Production requires configured SMTP and HTTPS.
- `python -m pytest -q` runs the isolated tests. The app uses SQLAlchemy, Flask-Login, Flask-WTF, Markdown, nh3, Pillow, Jieba, Bootstrap and PyEcharts. The browser loads script, stylesheet and icon assets locally.

See [engineering notes in Chinese](engineering.md) for environment variables, authorization rules, storage limits and third-party licenses.
