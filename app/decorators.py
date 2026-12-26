from functools import wraps

from flask import abort, redirect, url_for
from flask_login import current_user, login_required

from .models import Permission


def permission_required(permission):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if not current_user.confirmed:
                return redirect(url_for("auth.unconfirmed"))
            if not current_user.can(permission):
                abort(403)
            return f(*args, **kwargs)

        return decorated_function

    return decorator


admin_required = permission_required(Permission.ADMIN)
