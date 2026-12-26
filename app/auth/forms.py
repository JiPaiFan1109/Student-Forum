from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp


def strip(value):
    return value.strip() if value else ""


class LoginForm(FlaskForm):
    email = StringField(
        "邮箱",
        filters=[strip],
        validators=[DataRequired("请填写邮箱。"), Length(max=254)],
    )
    password = PasswordField(
        "密码", validators=[DataRequired("请填写密码。"), Length(max=128)]
    )
    remember_me = BooleanField("保持登录")


class RegistrationForm(FlaskForm):
    username = StringField(
        "昵称",
        filters=[strip],
        validators=[
            DataRequired("请填写昵称。"),
            Regexp(
                r"^[\u4e00-\u9fffA-Za-z0-9_]{2,24}\Z",
                message="昵称限 2 至 24 个汉字、字母、数字或下划线。",
            ),
        ],
    )
    email = StringField(
        "邮箱",
        filters=[strip],
        validators=[
            DataRequired("请填写邮箱。"),
            Length(max=254),
            Email(message="请填写有效邮箱。"),
        ],
    )
    password = PasswordField(
        "密码",
        validators=[
            DataRequired("请填写密码。"),
            Length(min=8, max=128, message="密码需为 8 至 128 个字符。"),
        ],
    )
    password2 = PasswordField(
        "再次输入密码",
        validators=[
            DataRequired("请再次输入密码。"),
            EqualTo("password", message="两次输入的密码不一致。"),
        ],
    )
