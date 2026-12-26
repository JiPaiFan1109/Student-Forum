from flask import Blueprint

main = Blueprint("main", __name__)

from . import echarts, routes  # noqa: E402, F401
