from functools import wraps
from flask import abort
from flask_login import current_user


def course_manager_required():
    """
    Allow only administrators and authorized course managers.
    """

    if not current_user.is_authenticated:
        abort(403)

    allowed_roles = ["Admin", "Course_Manager"]

    if current_user.role not in allowed_roles:
        abort(403)