from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import SelectChoice, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from ..auth.forms import strip


def field(label, limit, *, optional=False, long=False):
    kind = TextAreaField if long else StringField
    return kind(
        label,
        filters=[strip],
        validators=[
            Optional() if optional else DataRequired(f"请填写{label}。"),
            Length(max=limit, message=f"{label}最多 {limit} 个字符。"),
        ],
        render_kw={"maxlength": limit},
    )


def picture(label):
    return FileField(
        label,
        validators=[
            Optional(),
            FileAllowed(
                ["png", "jpg", "jpeg", "webp"], "支持 PNG、JPEG 和 WebP 图片。"
            ),
        ],
    )


class PostForm(FlaskForm):
    title = field("标题", 100)
    category_id = SelectField(
        "板块",
        coerce=int,
        validate_choice=True,
        invalid_choice_message="请选择有效板块。",
        invalid_value_message="请选择有效板块。",
    )
    body = field("正文", 10000, long=True)


class CommentForm(FlaskForm):
    body = field("回复", 1500, long=True)


class AnnouncementForm(FlaskForm):
    title = field("公告标题", 100)
    body = field("公告内容", 3000, long=True)


class EditProfileForm(FlaskForm):
    institute = field("学院或社团", 80, optional=True)
    about_me = field("个人简介", 280, optional=True, long=True)
    avatar = picture("更换头像")


class LostAndFoundForm(FlaskForm):
    lorf = SelectField(
        "类型",
        choices=[SelectChoice("lost", "寻找失物"), SelectChoice("found", "寻找失主")],
        invalid_choice_message="请选择寻物或招领。",
    )
    title = field("物品名称", 100)
    location = field("地点", 80)
    details = field("物品描述", 1500, long=True)
    contact = field("联系方式", 150)
    reward = field("酬谢说明", 64, optional=True)
    photo = picture("物品照片")
