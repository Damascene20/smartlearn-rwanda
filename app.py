

import os
import json
import csv
import io
from docx import Document as WordDocument
from io import BytesIO
from docx import Document as WordDocument
from werkzeug.security import generate_password_hash
import random
from sqlalchemy import and_, or_, inspect, text
import re
from urllib.parse import urlparse
from decimal import Decimal, InvalidOperation
from werkzeug.utils import secure_filename
import uuid
from uuid import uuid4
import math
from io import BytesIO
from datetime import datetime, timedelta
from html import unescape
from urllib.parse import urljoin, urlparse
from models import User, Message
import requests
from sqlalchemy import func
from models import User
from models import (
    SystemSetting,
    DEFAULT_SYSTEM_SETTINGS,
    get_system_setting,
    set_system_setting,
    initialize_system_settings
)
from models import (
    Subscription,
    Withdrawal,
)
from models import (
    User,
    Course,
    Lesson,
    Subscription,
    Progress,
    WalletDeposit,
    Payment,
    WalletTransaction,
)
from flask import (
    Flask,
    abort,
    flash,
    redirect,
    session,
    render_template,
    request,
    url_for,
    jsonify,
    current_app,
    Response,
    send_file,
)

from flask_login import (
    current_user,
    login_required,
    login_user,
    logout_user,
)

from sqlalchemy import inspect, text, or_, func

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from dotenv import load_dotenv

from config import Config
from types import SimpleNamespace
from extensions import db, login_manager, csrf

from models import (
    User,
    Course,
    Lesson,
    Subscription,
    Progress,
    CourseAssignment,
    AITutorMessage,
    RewardRequest,
    CourseEnrollment,
    CourseCompletion,
    QuizReward,
    Withdrawal,
    StudentWithdrawal,
    Certificate,
    LessonStudy,
    LessonQuiz,
    QuizQuestion,
    CoinTransaction,
    QuizAttempt,
    QuizAttemptReset,
    TeacherSupportRequest,
    VideoMeeting,
    SmartMessage,
    WalletDeposit,
    WalletTransaction,
)

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

# =====================================================

def is_admin_user():
    return (
        current_user.is_authenticated
        and current_user.role
        and current_user.role.lower() in ["admin", "administrator"]
    )

def safe_next_url(target):
    if not target:
        return False

    ref_url = urlparse(request.host_url)

    test_url = urlparse(
        urljoin(request.host_url, target)
    )

    return (
        test_url.scheme in ("http", "https")
        and ref_url.netloc == test_url.netloc
    )
def get_revenue_summary():
    """
    Approved paid subscriptions are counted as verified revenue.
    Free subscriptions and zero-value records are excluded.
    """

    verified_revenue = (
        db.session.query(func.coalesce(func.sum(Subscription.amount), 0))
        .filter(
            Subscription.status == "approved",
            Subscription.amount > 0
        )
        .scalar()
    )

    total_withdrawn = (
        db.session.query(func.coalesce(func.sum(Withdrawal.amount), 0))
        .filter(Withdrawal.status == "paid")
        .scalar()
    )

    reserved_withdrawals = (
        db.session.query(func.coalesce(func.sum(Withdrawal.amount), 0))
        .filter(
            Withdrawal.status.in_(["pending", "processing"])
        )
        .scalar()
    )

    available_balance = (
        float(verified_revenue or 0)
        - float(total_withdrawn or 0)
        - float(reserved_withdrawals or 0)
    )

    return {
        "total_verified_revenue": float(verified_revenue or 0),
        "total_withdrawn": float(total_withdrawn or 0),
        "reserved_withdrawals": float(reserved_withdrawals or 0),
        "available_balance": max(0, available_balance)
    }



def get_platform_financial_summary():
    """
    SmartLearn Rwanda Platform Financial Summary.

    Verified Revenue:
        Approved subscriptions with positive amounts.

    Total Withdrawn:
        Withdrawals marked as paid.

    Reserved Withdrawals:
        Withdrawals marked as pending or processing.

    Available Balance:
        Verified Revenue - Paid Withdrawals - Reserved Withdrawals.

    Uses the Withdrawal model consistently.
    """

    try:
        # ==========================================
        # 1. VERIFIED SUBSCRIPTION REVENUE
        # ==========================================

        revenue = (
            db.session.query(
                func.coalesce(func.sum(Subscription.amount), 0)
            )
            .filter(
                func.lower(Subscription.status) == "approved",
                Subscription.amount > 0
            )
            .scalar()
        ) or 0

        # ==========================================
        # 2. TOTAL PAID WITHDRAWALS
        # ==========================================

        withdrawn = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            )
            .filter(
                func.lower(Withdrawal.status) == "paid",
                Withdrawal.amount > 0
            )
            .scalar()
        ) or 0

        # ==========================================
        # 3. RESERVED WITHDRAWALS
        # ==========================================

        reserved = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            )
            .filter(
                func.lower(Withdrawal.status).in_([
                    "pending",
                    "processing"
                ]),
                Withdrawal.amount > 0
            )
            .scalar()
        ) or 0

        # ==========================================
        # 4. CONVERT FINANCIAL VALUES
        # ==========================================

        revenue = float(revenue)
        withdrawn = float(withdrawn)
        reserved = float(reserved)

        # ==========================================
        # 5. CALCULATE AVAILABLE BALANCE
        # ==========================================

        available = revenue - withdrawn - reserved

        # ==========================================
        # 6. RETURN FINANCIAL SUMMARY
        # ==========================================

        return {
            "total_verified_revenue": revenue,
            "total_withdrawn": withdrawn,
            "reserved_withdrawals": reserved,
            "available_balance": available
        }

    except Exception:
        app.logger.exception(
            "Error calculating SmartLearn Rwanda financial summary"
        )

        raise

def diagnose_platform_finances():

    print("\n========== SMARTLEARN FINANCIAL DIAGNOSTICS ==========")

    # Subscription records
    subscriptions = Subscription.query.all()

    print("\nSUBSCRIPTIONS")
    print("Total subscription records:", len(subscriptions))

    for subscription in subscriptions:
        print(
            "ID:", subscription.id,
            "| Amount:", subscription.amount,
            "| Status:", repr(subscription.status)
        )

    # Withdrawal records
    withdrawals = Withdrawal.query.all()

    print("\nWITHDRAWALS")
    print("Total withdrawal records:", len(withdrawals))

    for withdrawal in withdrawals:
        print(
            "ID:", withdrawal.id,
            "| Amount:", withdrawal.amount,
            "| Status:", repr(withdrawal.status)
        )

    print("\n======================================================\n")    
def process_course_completion(student, course):

    # Get all lessons belonging to this course
    lessons = Lesson.query.filter_by(
        course_id=course.id
    ).all()

    # Do not complete courses without lessons
    if not lessons:
        return None

    lesson_ids = [lesson.id for lesson in lessons]

    # Get completed lessons for this student
    completed_ids = {
        record.lesson_id
        for record in Progress.query.filter(
            Progress.user_id == student.id,
            Progress.completed.is_(True),
            Progress.lesson_id.in_(lesson_ids)
        ).all()
    }

    # Check whether every lesson is completed
    if not all(lesson_id in completed_ids for lesson_id in lesson_ids):
        return None

    # Check whether completion was already recorded
    existing_completion = CourseCompletion.query.filter_by(
        student_id=student.id,
        course_id=course.id
    ).first()

    if existing_completion:
        return existing_completion

    # Record course completion
    completion = CourseCompletion(
        student_id=student.id,
        course_id=course.id
    )

    db.session.add(completion)

    # Find the next published course in the same grade and subject.
    # Course ID determines the sequence.
    next_course = Course.query.filter(
        Course.grade == course.grade,
        Course.subject == course.subject,
        Course.is_published.is_(True),
        Course.id > course.id
    ).order_by(Course.id.asc()).first()

    if next_course:

        # Avoid duplicate enrollment
        existing_enrollment = CourseEnrollment.query.filter_by(
            student_id=student.id,
            course_id=next_course.id
        ).first()

        if not existing_enrollment:

            enrollment = CourseEnrollment(
                student_id=student.id,
                course_id=next_course.id,
                status="active",
                enrollment_type="automatic"
            )

            db.session.add(enrollment)

    db.session.commit()

    return completion

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # --------------------------------------------------
    # INITIALIZE EXTENSIONS
    # --------------------------------------------------

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "login"
    login_manager.login_message = "Please log in to continue."
    login_manager.login_message_category = "warning"

    # --------------------------------------------------
    # DATABASE SCHEMA COMPATIBILITY
    # --------------------------------------------------

    def ensure_database_schema():
        """
        Create missing tables and safely add the coins column
        to an existing SQLite user table without deleting data.
        """
        db.create_all()

        inspector = inspect(db.engine)
        table_names = inspector.get_table_names()

        if "user" not in table_names:
            return

        user_columns = {
            column["name"]
            for column in inspector.get_columns("user")
        }

        if "coins" not in user_columns:
            # engine.begin() commits automatically on success.
            with db.engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE user "
                        "ADD COLUMN coins INTEGER NOT NULL DEFAULT 0"
                    )
                )

            app.logger.info(
                "Added missing coins column to the user table."
            )


    # --------------------------------------------------
    # DEFAULT ADMIN AND TEACHER ACCOUNTS
    # --------------------------------------------------

    def create_default_users():
        admin = User.query.filter_by(
            email="admin@smartlearn.rw"
        ).first()

        if admin is None:
            admin = User(
                full_name="System Administrator",
                email="admin@smartlearn.rw",
                role="admin",
                account_status="approved",
                language="en",
            )
            admin.set_password("Admin@12345")
            db.session.add(admin)

        teacher = User.query.filter_by(
            email="teacher@smartlearn.rw"
        ).first()

        if teacher is None:
            teacher = User(
                full_name="Default Teacher",
                email="teacher@smartlearn.rw",
                role="teacher",
                language="en",
            )
            teacher.set_password("Teacher@12345")
            db.session.add(teacher)

        db.session.commit()

    # --------------------------------------------------
    # HELPER FUNCTIONS
    # --------------------------------------------------

    def safe_next_url(target):
        if not target:
            return False

        host_url = urlparse(request.host_url)
        redirect_url = urlparse(urljoin(request.host_url, target))

        return (
            redirect_url.scheme in ("http", "https")
            and redirect_url.netloc == host_url.netloc
        )

    def get_user_role():
        if not current_user.is_authenticated:
            return ""
        return (current_user.role or "").strip().lower()

    def admin_required():
        if get_user_role() not in ("admin", "administrator"):
            abort(403)

    def course_manager_required():
        if get_user_role() not in ("admin", "administrator", "teacher"):
            abort(403)

    def teacher_required():
        if get_user_role() != "teacher":
            abort(403)

    def dashboard_redirect(user):
        role = (user.role or "").strip().lower()
        if role in ("admin", "administrator"):
            return redirect(url_for("admin_dashboard"))
        if role == "teacher":
            return redirect(url_for("teacher_dashboard"))
        if role == "student":
            return redirect(url_for("dashboard"))
        abort(403)

    # --------------------------------------------------
    # HOME PAGE
    # --------------------------------------------------
    

    @app.route("/")
    def index():
        courses = Course.query.filter_by(
            is_published=True
        ).order_by(Course.id.desc()).limit(6).all()

        return render_template(
            "index.html",
            courses=courses,
        )

    # --------------------------------------------------
    # STUDENT REGISTRATION
    # --------------------------------------------------

    

    # --------------------------------------------------
    # LOGIN
    # --------------------------------------------------

    

    # --------------------------------------------------
    # LOGOUT
    # --------------------------------------------------

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        logout_user()
        flash("You have logged out.", "info")
        return redirect(url_for("index"))

    # --------------------------------------------------
    # STUDENT DASHBOARD
    # --------------------------------------------------

   
    # ==========================================
    # STUDENT DASHBOARD
    # ==========================================

    


    # --------------------------------------------------
    # ADMIN DASHBOARD
    # --------------------------------------------------
    

    

    # --------------------------------------------------
    # TEACHER DASHBOARD
    # --------------------------------------------------

    

    # --------------------------------------------------
    # COURSES LIST
    # --------------------------------------------------
    

    @app.route("/courses")
    @login_required
    def courses():
        role = (current_user.role or "").strip().lower()
        if role in ("admin", "administrator"):
            return redirect(url_for("admin_dashboard"))

        subject = request.args.get("subject", "").strip()

        query = Course.query.filter_by(is_published=True)

        if role == "student":
            query = query.filter_by(grade=current_user.grade)

        elif role != "teacher":
            abort(403)

        if subject:
            query = query.filter(Course.subject == subject)

        course_list = query.order_by(
            Course.subject,
            Course.grade,
            Course.title,
        ).all()

        subjects_query = db.session.query(
            Course.subject
        ).filter(
            Course.is_published.is_(True)
        )

        if role == "student":
            subjects_query = subjects_query.filter(
                Course.grade == current_user.grade
            )

        subjects = [
            row[0]
            for row in subjects_query.distinct().order_by(
                Course.subject
            ).all()
        ]

        return render_template(
            "courses.html",
            courses=course_list,
            subjects=subjects,
        )
        


    

    # --------------------------------------------------
    # STUDENT SUBSCRIPTIONS
    
    # --------------------------------------------------
    



   
    # --------------------------------------------------
    # COURSE MANAGEMENT (ADMINISTRATORS AND TEACHERS)
    # --------------------------------------------------
    

    @app.route("/manage-courses")
    @login_required
    def manage_courses():
        course_manager_required()
        course_list = Course.query.order_by(
            Course.grade, Course.subject, Course.title
        ).all()
        return render_template("admin/course_management.html", courses=course_list)

    @app.route("/admin/course/<int:course_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_course(course_id):
        course_manager_required()
        course = Course.query.get_or_404(course_id)

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            subject = request.form.get("subject", "").strip()
            grade = request.form.get("grade", "").strip()
            description = request.form.get("description", "").strip()
            language = request.form.get("language", "en").strip().lower()
            is_published = request.form.get("is_published") == "on"

            if not title or not subject or grade not in [f"S{i}" for i in range(1, 7)]:
                flash("Enter a title, subject and valid class (S1-S6).", "danger")
                return render_template("admin/edit_course.html", course=course)

            if language not in ("en", "rw"):
                language = "en"

            course.title = title
            course.subject = subject
            course.grade = grade
            course.description = description
            course.language = language
            course.is_published = is_published

            try:
                db.session.commit()
                flash("Course updated successfully.", "success")
                return redirect(url_for("manage_courses"))
            except Exception:
                db.session.rollback()
                app.logger.exception("Could not update course %s", course_id)
                flash("The course could not be updated. Please try again.", "danger")

        return render_template("admin/edit_course.html", course=course)

    @app.route("/admin/course/<int:course_id>/delete", methods=["POST"])
    @login_required
    def delete_course(course_id):
        course_manager_required()
        course = Course.query.get_or_404(course_id)

        try:
            lesson_ids = [row[0] for row in db.session.query(Lesson.id).filter_by(
                course_id=course.id
            ).all()]

            if lesson_ids:
                Progress.query.filter(Progress.lesson_id.in_(lesson_ids)).delete(
                    synchronize_session=False
                )

            Lesson.query.filter_by(course_id=course.id).delete(
                synchronize_session=False
            )
            CourseAssignment.query.filter_by(course_id=course.id).delete(
                synchronize_session=False
            )
            AITutorMessage.query.filter_by(course_id=course.id).delete(
                synchronize_session=False
            )

            db.session.delete(course)
            db.session.commit()
            flash("Course and its related lessons were deleted.", "success")
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not delete course %s", course_id)
            flash("The course could not be deleted. Check related database records.", "danger")

        return redirect(url_for("manage_courses"))

    # --------------------------------------------------
    # ADMIN: CREATE COURSE
    # --------------------------------------------------

    @app.route("/admin/course/new", methods=["GET", "POST"])
    @login_required
    def new_course():
        course_manager_required()

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            subject = request.form.get("subject", "").strip()
            grade = request.form.get("grade", "").strip()
            language = request.form.get("language", "en").strip().lower()
            is_published = request.form.get("is_published", "on") == "on"

            if not title or not subject or not grade:
                flash(
                    "Title, subject and class are required.",
                    "danger",
                )
                return redirect(url_for("new_course"))

            if grade not in [f"S{i}" for i in range(1, 7)]:
                flash("Please select a valid class.", "danger")
                return redirect(url_for("new_course"))

            if language not in ("en", "rw"):
                language = "en"

            course = Course(
                title=title,
                description=description,
                subject=subject,
                grade=grade,
                language=language,
                is_published=is_published,
            )

            db.session.add(course)
            db.session.commit()

            flash("Course created successfully.", "success")
            return redirect(url_for("manage_courses"))

        return render_template("admin/new_course.html")

    # --------------------------------------------------
    # ADMIN: CREATE LESSON
    # --------------------------------------------------

    
    

    @app.cli.command("init-db")
    def init_db():
        ensure_database_schema()
        create_default_users()

        print("SmartLearn database tables created.")
        print("Default accounts checked.")

    # --------------------------------------------------
    # AUTOMATIC DATABASE INITIALIZATION
    #
    with app.app_context():
        ensure_database_schema()
        migrate_account_status()
        create_default_users()

    return app

def migrate_account_status():
    """
    Safely add account_status to existing SQLite databases.
    Existing accounts are approved to preserve access.
    """

    inspector = inspect(db.engine)

    columns = [
        column["name"]
        for column in inspector.get_columns("user")
    ]

    if "account_status" not in columns:

        with db.engine.begin() as connection:
            connection.execute(text("""
                ALTER TABLE user
                ADD COLUMN account_status
                VARCHAR(20) NOT NULL DEFAULT 'approved'
            """))

        print("SUCCESS: account_status column added.")
    
    else:
        print("INFO: account_status column already exists.")

    # Protect existing accounts if the column already existed
    # but some records have a NULL status.
    with db.engine.begin() as connection:
        connection.execute(text("""
            UPDATE user
            SET account_status = 'approved'
            WHERE account_status IS NULL
               OR account_status = ''
        """))


app = create_app()

def dashboard_redirect(user):
    """Redirect users to their correct dashboard."""

    role = (user.role or "").strip().lower()

    if role in ("admin", "administrator"):
        return redirect(url_for("admin_dashboard"))

    elif role == "teacher":
        return redirect(url_for("teacher_dashboard"))

    elif role == "student":
        return redirect(url_for("dashboard"))

    flash("Your account role is not recognized.", "warning")
    logout_user()
    return redirect(url_for("login"))
@app.route("/login", methods=["GET", "POST"])
def login():

    # ALREADY LOGGED-IN USER
    if current_user.is_authenticated:

        if current_user.account_status != "approved":
            logout_user()

            flash(
                "Your account is not approved. Please contact the administrator.",
                "warning"
            )

            return redirect(url_for("login"))

        return dashboard_redirect(current_user)

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):

            # CHECK PENDING ACCOUNT
            if user.account_status == "pending":
                flash(
                    "Your account is awaiting administrator approval.",
                    "warning"
                )
                return redirect(url_for("login"))

            # CHECK REJECTED ACCOUNT
            if user.account_status == "rejected":
                flash(
                    "Your account registration was rejected. Please contact the administrator.",
                    "danger"
                )
                return redirect(url_for("login"))

            # CHECK INVALID ACCOUNT STATUS
            if user.account_status != "approved":
                flash(
                    "Your account is not approved. Please contact the administrator.",
                    "danger"
                )
                return redirect(url_for("login"))

            # LOGIN USER
            login_user(user)

            # CHECK NEXT PAGE
            target = request.args.get("next")

            if target and safe_next_url(target):
                return redirect(target)

            # REDIRECT TO CORRECT DASHBOARD
            return dashboard_redirect(user)

        # INCORRECT CREDENTIALS
        flash(
            "Incorrect email or password.",
            "danger"
        )

    return render_template("auth/login.html")


@app.route("/admin/users", methods=["GET"])
@login_required
def admin_manage_users():

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    search = request.args.get("search", "").strip()
    role_filter = request.args.get("role", "").strip().lower()
    status_filter = request.args.get("status", "").strip().lower()

    query = User.query

    # SEARCH BY NAME OR EMAIL
    if search:
        term = f"%{search}%"
        query = query.filter(
            (User.full_name.ilike(term)) |
            (User.email.ilike(term))
        )

    # FILTER BY ROLE
    if role_filter in (
        "student", "teacher", "admin", "administrator"
    ):
        query = query.filter(
            db.func.lower(User.role) == role_filter
        )

    # FILTER BY ACCOUNT STATUS
    if status_filter in ("pending", "approved", "rejected"):
        query = query.filter(
            User.account_status == status_filter
        )

    users = query.order_by(
        User.created_at.desc()
    ).all()

    # STATISTICS
    total_users = User.query.count()

    total_students = User.query.filter(
        db.func.lower(User.role) == "student"
    ).count()

    total_teachers = User.query.filter(
        db.func.lower(User.role) == "teacher"
    ).count()

    total_admins = User.query.filter(
        db.func.lower(User.role).in_(
            ["admin", "administrator"]
        )
    ).count()

    pending_users = User.query.filter_by(
        account_status="pending"
    ).count()

    approved_users = User.query.filter_by(
        account_status="approved"
    ).count()

    rejected_users = User.query.filter_by(
        account_status="rejected"
    ).count()

    return render_template(
        "admin/manage_users.html",
        users=users,
        search=search,
        role_filter=role_filter,
        status_filter=status_filter,
        total_users=total_users,
        total_students=total_students,
        total_teachers=total_teachers,
        total_admins=total_admins,
        pending_users=pending_users,
        approved_users=approved_users,
        rejected_users=rejected_users
    )

@app.route("/admin/users/add", methods=["GET", "POST"])
@login_required
def admin_add_user():

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "student").strip().lower()
        grade = request.form.get("grade", "").strip()
        language = request.form.get("language", "en").strip()

        allowed_roles = (
            "student", "teacher", "admin", "administrator"
        )

        if not full_name or not email or not password:
            flash("Please complete all required fields.", "danger")
            return redirect(url_for("admin_add_user"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
            return redirect(url_for("admin_add_user"))

        if role not in allowed_roles:
            flash("Invalid user role.", "danger")
            return redirect(url_for("admin_add_user"))

        if role == "student" and grade not in [
            f"S{i}" for i in range(1, 7)
        ]:
            flash("Please select a valid student class.", "danger")
            return redirect(url_for("admin_add_user"))

        if language not in ("en", "rw"):
            language = "en"

        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:
            flash("This email is already registered.", "danger")
            return redirect(url_for("admin_add_user"))

        user = User(
            full_name=full_name,
            email=email,
            role=role,
            grade=grade if role == "student" else None,
            language=language,
            account_status="approved"
        )

        user.set_password(password)

        try:
            db.session.add(user)
            db.session.commit()

            flash("User created successfully and approved.", "success")
            return redirect(url_for("admin_manage_users"))

        except Exception:
            db.session.rollback()
            current_app.logger.exception("Unable to create user.")

            flash("Unable to create user. Please try again.", "danger")

    return render_template("admin/add_user.html")

@app.route("/admin/users/<int:user_id>/approve", methods=["POST"])
@login_required
def approve_user(user_id):

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    user = User.query.get_or_404(user_id)

    if user.account_status != "pending":
        flash("Only pending accounts can be approved.", "warning")
        return redirect(url_for("admin_manage_users"))

    user.account_status = "approved"

    try:
        db.session.commit()
        flash(
            f"{user.full_name}'s account has been approved.",
            "success"
        )

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unable to approve user.")
        flash("Unable to approve this account.", "danger")

    return redirect(url_for("admin_manage_users"))

@app.route("/admin/users/<int:user_id>/reject", methods=["POST"])
@login_required
def reject_user(user_id):

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    user = User.query.get_or_404(user_id)

    if user.id == current_user.id:
        flash("You cannot reject your own account.", "danger")
        return redirect(url_for("admin_manage_users"))

    if user.account_status != "pending":
        flash("Only pending accounts can be rejected.", "warning")
        return redirect(url_for("admin_manage_users"))

    user.account_status = "rejected"

    try:
        db.session.commit()
        flash(
            f"{user.full_name}'s account has been rejected.",
            "success"
        )

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unable to reject user.")
        flash("Unable to reject this account.", "danger")

    return redirect(url_for("admin_manage_users"))

@app.route("/dashboard")
@login_required
def dashboard():

    # -------------------------------------------------
    # 1. REDIRECT USERS ACCORDING TO THEIR ROLE
    # -------------------------------------------------
    role = (current_user.role or "").strip().lower()

    if role in ("admin", "administrator"):
        return redirect(url_for("admin_dashboard"))

    if role == "teacher":
        return redirect(url_for("teacher_dashboard"))

    if role != "student":
        abort(403)

    # -------------------------------------------------
    # 2. GET COURSES ASSIGNED TO THIS STUDENT
    # -------------------------------------------------
    assigned_courses = (
        Course.query
        .join(CourseAssignment)
        .filter(
            CourseAssignment.student_id == current_user.id,
            Course.is_published.is_(True)
        )
    )

    # Courses available to students in the same grade
    grade_courses = Course.query.filter_by(
        grade=current_user.grade,
        is_published=True
    )

    # Combine both groups without duplicates
    courses = (
        assigned_courses
        .union(grade_courses)
        .order_by(Course.subject, Course.title)
        .all()
    )

    course_ids = [course.id for course in courses]

    # -------------------------------------------------
    # 3. CALCULATE LESSON STATISTICS
    # -------------------------------------------------
    if course_ids:

        total_lessons = (
            Lesson.query
            .filter(Lesson.course_id.in_(course_ids))
            .count()
        )

        completed_lessons = (
            Progress.query
            .join(Lesson, Progress.lesson_id == Lesson.id)
            .filter(
                Progress.user_id == current_user.id,
                Progress.completed.is_(True),
                Lesson.course_id.in_(course_ids)
            )
            .count()
        )

    else:
        total_lessons = 0
        completed_lessons = 0

    remaining_lessons = max(
        total_lessons - completed_lessons,
        0
    )

    progress_percent = (
        round((completed_lessons / total_lessons) * 100)
        if total_lessons > 0 else 0
    )

    # -------------------------------------------------
    # 4. GET STUDENT VIDEO MEETING REQUESTS
    # -------------------------------------------------
    video_meetings = (
        VideoMeeting.query
        .filter_by(student_id=current_user.id)
        .all()
    )

    pending_meetings = sum(
        1 for meeting in video_meetings
        if (meeting.status or "").strip().lower() == "pending"
    )

    approved_meetings = sum(
        1 for meeting in video_meetings
        if (meeting.status or "").strip().lower() == "approved"
    )

    # -------------------------------------------------
    # 5. GET STUDENT TEACHER SUPPORT REQUESTS
    # -------------------------------------------------
    teacher_support_requests = (
        TeacherSupportRequest.query
        .filter_by(student_id=current_user.id)
        .all()
    )

    pending_questions = sum(
        1 for question in teacher_support_requests
        if (question.status or "").strip().lower() == "pending"
    )

    answered_questions = sum(
        1 for question in teacher_support_requests
        if (question.status or "").strip().lower() == "answered"
    )

    # -------------------------------------------------
    # 6. GET STUDENT CERTIFICATE
    # -------------------------------------------------
    certificate = Certificate.query.filter_by(
        student_id=current_user.id
    ).first()

    # -------------------------------------------------
    # 7. GET WALLET AND LEARNING COINS
    # -------------------------------------------------
    learning_coins = current_user.coins or 0
    wallet_balance = current_user.wallet_balance or 0

    # -------------------------------------------------
    # 8. DISPLAY STUDENT DASHBOARD
    # -------------------------------------------------
    return render_template(
        "student/dashboard.html",

        # Student information
        student_grade=current_user.grade,
        student_name=current_user.full_name,

        # Student courses
        courses=courses,
        total_courses=len(courses),

        # Lesson statistics
        total_lessons=total_lessons,
        completed_lessons=completed_lessons,
        completed_count=completed_lessons,
        remaining_lessons=remaining_lessons,

        # Learning progress
        progress_percent=progress_percent,
        learning_progress=progress_percent,

        # Wallet and rewards
        wallet_balance=wallet_balance,
        learning_coins=learning_coins,

        # Certificate
        certificate=certificate,

        # Student video meeting requests
        video_meetings=video_meetings,
        total_meetings=len(video_meetings),
        pending_meetings=pending_meetings,
        approved_meetings=approved_meetings,

        # Student questions and teacher support requests
        teacher_support_requests=teacher_support_requests,
        total_questions=len(teacher_support_requests),
        pending_questions=pending_questions,
        answered_questions=answered_questions,

        # Payment history placeholder.
        # Connect this to your actual payment model when its name
        # and fields are confirmed.
        recent_payments=[]
    )

# =====================================================
# TEACHER: RESPOND TO STUDENT QUESTIONS
# =====================================================

# ============================================================
# SMARTLEARN RWANDA - USER MESSAGING SYSTEM
# ============================================================




@app.route("/messages")
@login_required
def messages():

    # Get all registered users except the current user.
    contacts = User.query.filter(
        User.id != current_user.id
    ).order_by(
        User.email.asc()
    ).all()

    conversations = []

    for contact in contacts:

        # Get the most recent message between both users.
        last_message = SmartMessage.query.filter(
            or_(
                and_(
                    SmartMessage.sender_id == current_user.id,
                    SmartMessage.recipient_id == contact.id
                ),
                and_(
                    SmartMessage.sender_id == contact.id,
                    SmartMessage.recipient_id == current_user.id
                )
            )
        ).order_by(
            SmartMessage.created_at.desc(),
            SmartMessage.id.desc()
        ).first()

        # Count unread messages received from this contact.
        unread_count = SmartMessage.query.filter_by(
            sender_id=contact.id,
            recipient_id=current_user.id,
            is_read=False
        ).count()

        contact_name = (
            getattr(contact, "full_name", None)
            or getattr(contact, "fullname", None)
            or contact.email
        )

        conversations.append({
            "user": contact,
            "name": contact_name,
            "last_message": last_message,
            "unread_count": unread_count
        })

    # Show conversations with recent messages first.
    conversations.sort(
        key=lambda item: (
            item["last_message"].created_at
            if item["last_message"]
            else datetime.min
        ),
        reverse=True
    )

    # Total unread messages for the current user.
    total_unread = SmartMessage.query.filter_by(
        recipient_id=current_user.id,
        is_read=False
    ).count()

    return render_template(
        "messages/index.html",
        conversations=conversations,
        total_unread=total_unread
    )


# ============================================================
# INDIVIDUAL MESSAGE CONVERSATION
# ============================================================


@app.route(
    "/messages/<int:user_id>",
    methods=["GET", "POST"]
)
@login_required
def message_thread(user_id):

    # --------------------------------------------------------
    # 1. FIND THE SELECTED USER
    # --------------------------------------------------------

    other_user = User.query.filter_by(
        id=user_id
    ).first_or_404()

    # Prevent users from messaging themselves.
    if other_user.id == current_user.id:
        flash(
            "You cannot send messages to yourself.",
            "warning"
        )
        return redirect(url_for("messages"))

    # Get the selected user's display name.
    other_user_name = (
        getattr(other_user, "full_name", None)
        or getattr(other_user, "fullname", None)
        or other_user.email
    )

    # --------------------------------------------------------
    # 2. SEND MESSAGE
    # --------------------------------------------------------

    if request.method == "POST":

        body = (
            request.form.get("body") or ""
        ).strip()

        # Check empty message.
        if not body:
            flash(
                "Please enter a message before sending.",
                "warning"
            )

        # Check maximum message length.
        elif len(body) > 5000:
            flash(
                "Your message cannot exceed 5,000 characters.",
                "warning"
            )

        else:

            try:
                new_message = SmartMessage(
                    sender_id=current_user.id,
                    recipient_id=other_user.id,
                    body=body,
                    is_read=False
                )

                # Run model validation if available.
                if hasattr(new_message, "validate_message"):
                    new_message.validate_message()

                db.session.add(new_message)
                db.session.commit()

                flash(
                    "Message sent successfully.",
                    "success"
                )

            except ValueError as error:

                db.session.rollback()

                flash(
                    str(error),
                    "warning"
                )

            except Exception:

                db.session.rollback()

                app.logger.exception(
                    "Error sending SmartLearn message."
                )

                flash(
                    "The message could not be sent. Please try again.",
                    "danger"
                )

        return redirect(
            url_for(
                "message_thread",
                user_id=other_user.id
            )
        )

    # --------------------------------------------------------
    # 3. MARK RECEIVED MESSAGES AS READ
    # --------------------------------------------------------

    try:

        unread_messages = SmartMessage.query.filter_by(
            sender_id=other_user.id,
            recipient_id=current_user.id,
            is_read=False
        ).all()

        for message in unread_messages:

            if hasattr(message, "mark_as_read"):
                message.mark_as_read()

            else:
                message.is_read = True

                if hasattr(message, "read_at"):
                    message.read_at = datetime.utcnow()

        if unread_messages:
            db.session.commit()

    except Exception:

        db.session.rollback()

        app.logger.exception(
            "Error marking SmartLearn messages as read."
        )

    # --------------------------------------------------------
    # 4. LOAD CONVERSATION MESSAGES
    # --------------------------------------------------------

    try:

        conversation_messages = SmartMessage.query.filter(
            or_(
                and_(
                    SmartMessage.sender_id == current_user.id,
                    SmartMessage.recipient_id == other_user.id
                ),
                and_(
                    SmartMessage.sender_id == other_user.id,
                    SmartMessage.recipient_id == current_user.id
                )
            )
        ).order_by(
            SmartMessage.created_at.asc(),
            SmartMessage.id.asc()
        ).all()

    except Exception:

        app.logger.exception(
            "Error loading SmartLearn conversation."
        )

        flash(
            "Unable to load this conversation. Please try again.",
            "danger"
        )

        return redirect(url_for("messages"))

    # --------------------------------------------------------
    # 5. DISPLAY CONVERSATION
    # --------------------------------------------------------

    return render_template(
        "messages/thread.html",
        other_user=other_user,
        other_user_name=other_user_name,
        conversation_messages=conversation_messages
    )

@app.route(
    "/teacher/support-request/<int:request_id>/respond",
    methods=["POST"]
)
@login_required
def respond_to_student_support(request_id):

    if (current_user.role or "").strip().lower() != "teacher":
        abort(403)

    support = TeacherSupportRequest.query.filter_by(
        id=request_id,
        teacher_id=current_user.id
    ).first_or_404()

    response_text = request.form.get(
        "teacher_response", ""
    ).strip()

    if not response_text:
        flash("Please enter your response.", "warning")
        return redirect(url_for("teacher_dashboard"))

    if len(response_text) > 5000:
        flash("Your response is too long.", "warning")
        return redirect(url_for("teacher_dashboard"))

    support.teacher_response = response_text
    support.status = "answered"

    try:
        db.session.commit()
        flash("Your response has been sent to the student.", "success")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Teacher response failed.")
        flash("Could not save your response.", "danger")

    return redirect(url_for("teacher_dashboard"))


# =====================================================
# TEACHER: APPROVE OR REJECT GOOGLE MEET REQUEST
# =====================================================





@app.route(
    "/teacher/video-meeting/<int:meeting_id>/update",
    methods=["POST"]
)
@login_required
def update_video_meeting(meeting_id):

    # Only teachers can update their meeting requests.
    if (current_user.role or "").strip().lower() != "teacher":
        abort(403)

    meeting = VideoMeeting.query.filter_by(
        id=meeting_id,
        teacher_id=current_user.id
    ).first_or_404()

    status = (
        request.form.get("status") or ""
    ).strip().lower()

    # REJECT MEETING
    if status == "rejected":

        meeting.status = "rejected"
        meeting.meet_url = None

    # APPROVE MEETING
    elif status == "approved":

        meet_url = (
            request.form.get("meet_url") or ""
        ).strip()

        # Validate Google Meet URL.
        try:
            parsed_url = urlparse(meet_url)

            hostname = (parsed_url.hostname or "").lower()
            meeting_path = parsed_url.path.strip("/")

            valid_domain = (
                parsed_url.scheme.lower() == "https"
                and hostname in (
                    "meet.google.com",
                    "www.meet.google.com"
                )
                and parsed_url.username is None
                and parsed_url.password is None
                and parsed_url.port in (None, 443)
            )

            # Accept standard meeting codes or Google Meet lookup links.
            valid_meeting_code = bool(
                re.fullmatch(
                    r"[a-z]{3}-[a-z]{4}-[a-z]{3}",
                    meeting_path
                )
            )

            valid_lookup_link = bool(
                re.fullmatch(
                    r"lookup/[A-Za-z0-9_-]+",
                    meeting_path
                )
            )

            if not (
                valid_domain
                and (valid_meeting_code or valid_lookup_link)
            ):
                flash(
                    "Invalid Google Meet link. Paste the complete "
                    "meeting link copied from Google Meet.",
                    "warning"
                )
                return redirect(url_for("teacher_dashboard"))

        except ValueError:
            flash(
                "Invalid Google Meet link. Please check the URL.",
                "warning"
            )
            return redirect(url_for("teacher_dashboard"))

        # Validate scheduled date and time.
        scheduled_value = (
            request.form.get("scheduled_at") or ""
        ).strip()

        if scheduled_value:
            try:
                scheduled_at = datetime.strptime(
                    scheduled_value,
                    "%Y-%m-%dT%H:%M"
                )

                meeting.scheduled_at = scheduled_at

            except ValueError:
                flash(
                    "Invalid meeting date and time.",
                    "warning"
                )
                return redirect(url_for("teacher_dashboard"))

        # Save the link and approve the meeting.
        meeting.meet_url = meet_url
        meeting.status = "approved"

    else:
        flash("Invalid meeting status.", "warning")
        return redirect(url_for("teacher_dashboard"))

    # Save changes.
    try:
        db.session.commit()

        if status == "approved":
            flash(
                "Meeting approved successfully! "
                "The Google Meet link is now available to the student.",
                "success"
            )
        else:
            flash(
                "Meeting request rejected.",
                "info"
            )

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Video meeting update failed."
        )

        flash(
            "Could not update the video meeting. Please try again.",
            "danger"
        )

    return redirect(url_for("teacher_dashboard"))


@app.route("/course/<int:course_id>")
@login_required
def course_detail(course_id):

    # Get the course, whether published or unpublished
    course = Course.query.get_or_404(course_id)

    # Normalize the user's role and grade
    role = (current_user.role or "").strip().lower()
    student_grade = (current_user.grade or "").strip().lower()
    course_grade = (course.grade or "").strip().lower()

    # ADMIN ACCESS
    if role in ["admin", "administrator"]:
        pass

    # TEACHER ACCESS
    elif role == "teacher":
        if not course.is_published:
            abort(403)

    # STUDENT ACCESS
    elif role == "student":

        # Students can only access published courses
        if not course.is_published:
            abort(403)

        # Check individual course assignment
        assigned = CourseAssignment.query.filter_by(
            student_id=current_user.id,
            course_id=course.id
        ).first()

        # Check whether the student's grade matches
        same_grade = student_grade == course_grade

        # Allow access if grade matches OR student is assigned
        if not same_grade and not assigned:
            abort(403)

    else:
        abort(403)

    # Get all lessons belonging to this course
    lessons = Lesson.query.filter_by(
        course_id=course.id
    ).order_by(
        Lesson.order_number.asc()
    ).all()

    total_lessons = len(lessons)

    # Calculate progress for students only
    completed_lessons = 0

    if role == "student":
        completed_lessons = Progress.query.join(
            Lesson,
            Progress.lesson_id == Lesson.id
        ).filter(
            Progress.user_id == current_user.id,
            Progress.completed.is_(True),
            Lesson.course_id == course.id
        ).count()

    remaining_lessons = max(
        total_lessons - completed_lessons,
        0
    )

    progress_percent = (
        round((completed_lessons / total_lessons) * 100)
        if total_lessons > 0 else 0
    )

    return render_template(
        "course_detail.html",
        course=course,
        lessons=lessons,
        total_lessons=total_lessons,
        completed_lessons=completed_lessons,
        remaining_lessons=remaining_lessons,
        progress_percent=progress_percent
    )



@app.route("/ai-assistant", methods=["GET", "POST"])
@login_required
def ai_assistant():

    # Only students can use the AI Tutor
    if (current_user.role or "").strip().lower() != "student":
        abort(403)

    # Get teacher-assigned course IDs
    assigned_course_ids = db.session.query(
        CourseAssignment.course_id
    ).filter_by(
        student_id=current_user.id
    )

    # Get automatically enrolled course IDs, if CourseEnrollment exists
    automatic_course_ids = db.session.query(
        CourseEnrollment.course_id
    ).filter_by(
        student_id=current_user.id,
        status="active"
    )

    # Load published courses available to this student
    courses = Course.query.filter(
        Course.is_published.is_(True),
        or_(
            Course.grade == current_user.grade,
            Course.id.in_(assigned_course_ids),
            Course.id.in_(automatic_course_ids)
        )
    ).order_by(
        Course.subject.asc(),
        Course.title.asc()
    ).all()

    # Get selected course from URL or submitted form
    selected_course_id = request.values.get(
        "course_id",
        type=int
    )

    selected_course = None

    if selected_course_id:
        selected_course = next(
            (
                course for course in courses
                if course.id == selected_course_id
            ),
            None
        )

        if selected_course is None:
            flash(
                "This course is not available to your account.",
                "warning"
            )
            return redirect(url_for("ai_assistant"))

    # Process student's question
    if request.method == "POST":

        question = request.form.get(
            "question",
            ""
        ).strip()

        if not selected_course:
            flash(
                "Please select your course first.",
                "warning"
            )

        elif not question:
            flash(
                "Please enter your question.",
                "warning"
            )

        elif len(question) > 1500:
            flash(
                "Your question is too long. Please use fewer than 1500 characters.",
                "warning"
            )

        else:

            api_key = os.environ.get("OPENAI_API_KEY")

            if not api_key:
                flash(
                    "AI Tutor is not configured. Contact the administrator.",
                    "danger"
                )

            else:

                # Load course lesson content
                lessons = Lesson.query.filter_by(
                    course_id=selected_course.id
                ).order_by(
                    Lesson.order_number.asc()
                ).limit(8).all()

                lesson_context_parts = []

                for lesson in lessons:

                    lesson_content = (
                        lesson.content or ""
                    )[:3500]

                    lesson_context_parts.append(
                        "LESSON: "
                        + str(lesson.title)
                        + "\n"
                        + lesson_content
                    )

                lesson_context = "\n\n".join(
                    lesson_context_parts
                )[:18000]

                if not lesson_context.strip():

                    flash(
                        "This course has no lesson content yet. Please contact your teacher.",
                        "warning"
                    )

                else:

                    # Load recent conversation for this course
                    previous_messages = (
                        AITutorMessage.query
                        .filter_by(
                            user_id=current_user.id,
                            course_id=selected_course.id
                        )
                        .order_by(
                            AITutorMessage.created_at.desc()
                        )
                        .limit(8)
                        .all()
                    )

                    previous_messages.reverse()

                    conversation_input = []

                    for message in previous_messages:
                        if message.role in ("user", "assistant"):
                            conversation_input.append({
                                "role": message.role,
                                "content": message.content
                            })

                    conversation_input.append({
                        "role": "user",
                        "content": question
                    })

                    instructions = f"""
You are SmartLearn Rwanda AI Tutor.

Help secondary school students understand their lessons.

Student grade: {current_user.grade}

Course: {selected_course.title}

Subject: {selected_course.subject}

Teaching rules:
1. Use simple English.
2. Explain topics step by step.
3. Give educational examples.
4. Use the supplied lesson content as your main reference.
5. Clearly identify information that is additional to the lessons.
6. Keep answers appropriate for school students.
7. Do not reveal private student information.
8. Encourage students to understand rather than simply copy answers.

COURSE LESSONS:

{lesson_context}
"""

                    try:

                        api_response = requests.post(
                            "https://api.openai.com/v1/responses",
                            headers={
                                "Authorization": f"Bearer {api_key}",
                                "Content-Type": "application/json"
                            },
                            json={
                                "model": OPENAI_MODEL,
                                "instructions": instructions,
                                "input": conversation_input,
                                "max_output_tokens": 600
                            },
                            timeout=60
                        )

                        api_response.raise_for_status()

                        result = api_response.json()

                        answer = result.get(
                            "output_text",
                            ""
                        )

                        # Extract answer if output_text is unavailable
                        if not answer:

                            for item in result.get("output", []):

                                if item.get("type") == "message":

                                    for content in item.get("content", []):

                                        if content.get("type") == "output_text":
                                            answer += content.get("text", "")

                        answer = answer.strip()

                        if not answer:
                            raise ValueError(
                                "The AI returned an empty response."
                            )

                        # Save student's question
                        student_message = AITutorMessage(
                            user_id=current_user.id,
                            course_id=selected_course.id,
                            role="user",
                            content=question
                        )

                        # Save AI response
                        ai_message = AITutorMessage(
                            user_id=current_user.id,
                            course_id=selected_course.id,
                            role="assistant",
                            content=answer
                        )

                        db.session.add(student_message)
                        db.session.add(ai_message)
                        db.session.commit()

                        flash(
                            "Your AI Tutor has answered your question.",
                            "success"
                        )

                    except requests.RequestException:

                        db.session.rollback()

                        app.logger.exception(
                            "AI Tutor API connection error"
                        )

                        flash(
                            "The AI service could not be reached. Please try again.",
                            "danger"
                        )

                    except Exception:

                        db.session.rollback()

                        app.logger.exception(
                            "AI Tutor error"
                        )

                        flash(
                            "Something went wrong. Please try again.",
                            "danger"
                        )

        return redirect(
            url_for(
                "ai_assistant",
                course_id=selected_course_id
            )
        )

    # Load conversation history
    messages = []

    if selected_course:

        messages = (
            AITutorMessage.query
            .filter_by(
                user_id=current_user.id,
                course_id=selected_course.id
            )
            .order_by(
                AITutorMessage.created_at.desc()
            )
            .limit(20)
            .all()
        )

        messages.reverse()

    return render_template(
        "ai_assistant.html",
        courses=courses,
        selected_course=selected_course,
        selected_course_id=selected_course_id,
        messages=messages
    )


# ==========================================
# COMPLETE LESSON AND AWARD LEARNING COINS
# ==========================================



@app.route("/lesson/<int:lesson_id>", methods=["GET", "POST"])
@login_required
def lesson(lesson_id):
    """
    SmartLearn Rwanda lesson endpoint.

    STUDENT RULES:
    - Every lesson requires a linked assessment.
    - Assessment contains at least 10 questions.
    - 10 randomized questions per attempt.
    - Minimum pass mark: 7/10 (70%).
    - Default maximum attempts: 2.
    - Teacher/admin can change maximum attempts per quiz.
    - Failed students can retry while attempts remain.
    - 10 minutes of active study required.
    - Maximum heartbeat credit: 20 seconds.
    - Maximum heartbeat interval: 30 seconds.
    - 100 coins and 100 RWF awarded once per lesson.
    - Certificate progress counts distinct completed lessons.

    PRESERVES:
    - AI Learning Assistant
    - Ask Teacher
    - Video Meeting Requests
    - Reading Progress
    - Teacher/Admin lesson access
    """

    # =========================================================
    # 1. SETTINGS
    # =========================================================

    REQUIRED_STUDY_SECONDS = 600
    MAX_HEARTBEAT_SECONDS = 20
    MAX_ALLOWED_INTERVAL = 30

    QUIZ_QUESTION_COUNT = 10
    QUIZ_PASS_PERCENTAGE = 70
    QUIZ_PASS_MARK = 7

    DEFAULT_QUIZ_MAX_ATTEMPTS = 2

    CERTIFICATE_REQUIRED_LESSONS = 10
    COINS_PER_COMPLETED_LESSON = 100
    RWF_PER_COIN = Decimal("1")

    # =========================================================
    # 2. RESPONSE HELPERS
    # =========================================================

    def json_error(message, status_code=400):

        response = jsonify({
            "success": False,
            "message": message
        })

        response.headers["Cache-Control"] = "no-store"

        return response, status_code

    def json_success(message, **extra):

        response = jsonify({
            "success": True,
            "message": message,
            **extra
        })

        response.headers["Cache-Control"] = "no-store"

        return response, 200

    def wants_json_response():

        return (
            request.is_json
            or request.headers.get("X-Requested-With") == "XMLHttpRequest"
            or request.accept_mimetypes.best == "application/json"
        )

    payload = request.get_json(silent=True) or {}

    action = ""

    if request.method == "POST":

        action = (
            request.form.get("action")
            or payload.get("action")
            or ""
        ).strip().lower()

    def submitted_value(name, default=""):

        if name in request.form:
            return request.form.get(name, default)

        return payload.get(name, default)

    # =========================================================
    # 3. LOAD LESSON AND COURSE
    # =========================================================

    lesson_item = Lesson.query.get_or_404(lesson_id)

    course = Course.query.get_or_404(
        lesson_item.course_id
    )

    role = (
        current_user.role or ""
    ).strip().lower()

    linked_lesson_quiz = LessonQuiz.query.filter_by(
        lesson_id=lesson_item.id
    ).first()

    is_quiz_checkpoint = role == "student"

    # =========================================================
    # 4. LESSON ORDER AND NEXT LESSON
    # =========================================================

    course_lessons = Lesson.query.filter_by(
        course_id=course.id
    ).order_by(
        Lesson.order_number.asc(),
        Lesson.id.asc()
    ).all()

    lesson_position = next(
        (
            index + 1
            for index, item in enumerate(course_lessons)
            if item.id == lesson_item.id
        ),
        0
    )

    if lesson_position == 0:
        abort(404)

    next_lesson = (
        course_lessons[lesson_position]
        if lesson_position < len(course_lessons)
        else None
    )

    next_lesson_url = (
        url_for("lesson", lesson_id=next_lesson.id)
        if next_lesson else None
    )

    # =========================================================
    # 5. ACCESS CONTROL
    # =========================================================

    if role in ("admin", "administrator"):

        pass

    elif role == "teacher":

        if not course.is_published:

            if request.method == "POST":

                return json_error(
                    "This course is not available.",
                    403
                )

            abort(403)

    elif role == "student":

        if not course.is_published:

            if request.method == "POST":

                return json_error(
                    "This course is not available.",
                    403
                )

            abort(403)

        assigned = CourseAssignment.query.filter_by(
            student_id=current_user.id,
            course_id=course.id
        ).first()

        if course.grade != current_user.grade and not assigned:

            if request.method == "POST":

                return json_error(
                    "You do not have permission to access this course.",
                    403
                )

            abort(403)

    else:

        if request.method == "POST":

            return json_error(
                "You are not authorized to access this lesson.",
                403
            )

        abort(403)

    # =========================================================
    # 6. STUDENT PROGRESS AND PREVIOUS LESSON
    # =========================================================

    progress = None
    study_record = None

    if role == "student":

        progress = Progress.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()

        study_record = LessonStudy.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()

        if lesson_position > 1:

            previous_lesson = course_lessons[
                lesson_position - 2
            ]

            previous_progress = Progress.query.filter_by(
                user_id=current_user.id,
                lesson_id=previous_lesson.id,
                completed=True
            ).first()

            if not previous_progress:

                message = (
                    "Complete the previous lesson, including its "
                    "assessment, before continuing."
                )

                if request.method == "POST" and wants_json_response():

                    return json_error(message, 403)

                flash(message, "warning")

                return redirect(
                    url_for(
                        "course_detail",
                        course_id=course.id
                    )
                )

    quiz_session_key = (
        f"checkpoint_quiz_{current_user.id}_{lesson_item.id}"
        if role == "student"
        else None
    )

    # =========================================================
    # 7. QUIZ HELPERS
    # =========================================================

    def load_lesson_quiz():

        if linked_lesson_quiz is None:
            return None

        question_count = QuizQuestion.query.filter_by(
            quiz_id=linked_lesson_quiz.id
        ).count()

        if question_count < QUIZ_QUESTION_COUNT:
            return None

        return linked_lesson_quiz

    # ---------------------------------------------------------
    # ATTEMPT INFORMATION
    # ---------------------------------------------------------
    def get_quiz_attempt_information(quiz_record):

        if quiz_record is None:
            return {
                "maximum_attempts": DEFAULT_QUIZ_MAX_ATTEMPTS,
                "attempts_used": 0,
                "attempts_remaining": 0,
                "attempts_exhausted": False,
                "already_passed": False
            }

        maximum_attempts = max(
            int(
                quiz_record.maximum_attempts
                or DEFAULT_QUIZ_MAX_ATTEMPTS
            ),
            1
        )

        # ---------------------------------------------
        # FIND THE LATEST ADMINISTRATOR RESET
        # ---------------------------------------------

        latest_reset = (
            QuizAttemptReset.query
            .filter_by(
                user_id=current_user.id,
                quiz_id=quiz_record.id
            )
            .order_by(
                QuizAttemptReset.id.desc()
            )
            .first()
        )

        last_attempt_id = (
            latest_reset.last_attempt_id
            if latest_reset else 0
        )

        # ---------------------------------------------
        # COUNT ONLY ATTEMPTS AFTER THE LATEST RESET
        # ---------------------------------------------

        attempts_used = (
            QuizAttempt.query
            .filter(
                QuizAttempt.user_id == current_user.id,
                QuizAttempt.quiz_id == quiz_record.id,
                QuizAttempt.id > last_attempt_id
            )
            .count()
        )

        # ---------------------------------------------
        # CHECK WHETHER THE STUDENT HAS EVER PASSED
        # ---------------------------------------------

        already_passed = (
            QuizAttempt.query
            .filter_by(
                user_id=current_user.id,
                quiz_id=quiz_record.id,
                passed=True
            )
            .first()
            is not None
        )

        attempts_remaining = max(
            maximum_attempts - attempts_used,
            0
        )

        attempts_exhausted = (
            attempts_remaining <= 0
            and not already_passed
        )

        return {
            "maximum_attempts": maximum_attempts,
            "attempts_used": attempts_used,
            "attempts_remaining": attempts_remaining,
            "attempts_exhausted": attempts_exhausted,
            "already_passed": already_passed
        }

    # ---------------------------------------------------------
    # PREPARE RANDOMIZED QUESTIONS
    # ---------------------------------------------------------

    def prepare_randomized_quiz(quiz_record):

        all_questions = QuizQuestion.query.filter_by(
            quiz_id=quiz_record.id
        ).all()

        if len(all_questions) < QUIZ_QUESTION_COUNT:
            return [], {}

        selected_questions = random.sample(
            all_questions,
            QUIZ_QUESTION_COUNT
        )

        randomized_questions = []
        answer_mapping = {}

        for question in selected_questions:

            original_options = {
                "A": question.option_a,
                "B": question.option_b,
                "C": question.option_c,
                "D": question.option_d
            }

            shuffled_letters = random.sample(
                ["A", "B", "C", "D"],
                4
            )

            displayed_to_original = {
                displayed: original
                for displayed, original in zip(
                    ["A", "B", "C", "D"],
                    shuffled_letters
                )
            }

            answer_mapping[str(question.id)] = (
                displayed_to_original
            )

            displayed_options = {
                displayed: original_options[original]
                for displayed, original in displayed_to_original.items()
            }

            randomized_questions.append(
                SimpleNamespace(
                    id=question.id,
                    question_text=question.question_text,
                    option_a=displayed_options["A"],
                    option_b=displayed_options["B"],
                    option_c=displayed_options["C"],
                    option_d=displayed_options["D"],
                    explanation=question.explanation
                )
            )

        return randomized_questions, answer_mapping

    # ---------------------------------------------------------
    # RESTORE RANDOMIZED QUESTIONS
    # ---------------------------------------------------------

    def restore_randomized_quiz(quiz_record):

        if role != "student" or not quiz_session_key:
            return [], {}

        saved_mapping = session.get(quiz_session_key)

        if not isinstance(saved_mapping, dict):
            return [], {}

        randomized_questions = []
        verified_mapping = {}

        for question_id, option_mapping in saved_mapping.items():

            try:
                question_id_int = int(question_id)
            except (TypeError, ValueError):
                continue

            if not isinstance(option_mapping, dict):
                continue

            if set(option_mapping.keys()) != {
                "A", "B", "C", "D"
            }:
                continue

            if set(option_mapping.values()) != {
                "A", "B", "C", "D"
            }:
                continue

            question = QuizQuestion.query.filter_by(
                id=question_id_int,
                quiz_id=quiz_record.id
            ).first()

            if question is None:
                continue

            original_options = {
                "A": question.option_a,
                "B": question.option_b,
                "C": question.option_c,
                "D": question.option_d
            }

            displayed_options = {
                displayed: original_options[original]
                for displayed, original in option_mapping.items()
            }

            randomized_questions.append(
                SimpleNamespace(
                    id=question.id,
                    question_text=question.question_text,
                    option_a=displayed_options["A"],
                    option_b=displayed_options["B"],
                    option_c=displayed_options["C"],
                    option_d=displayed_options["D"],
                    explanation=question.explanation
                )
            )

            verified_mapping[str(question_id_int)] = (
                option_mapping
            )

        if len(randomized_questions) != QUIZ_QUESTION_COUNT:
            return [], {}

        return randomized_questions, verified_mapping

    # ---------------------------------------------------------
    # GET OR CREATE RANDOMIZED QUIZ
    # ---------------------------------------------------------

    def get_randomized_quiz(quiz_record):

        questions, mapping = restore_randomized_quiz(
            quiz_record
        )

        if questions:
            return questions, mapping

        questions, mapping = prepare_randomized_quiz(
            quiz_record
        )

        if questions:

            session[quiz_session_key] = mapping
            session.modified = True

        return questions, mapping

    # ---------------------------------------------------------
    # CHECK PASSED CHECKPOINT
    # ---------------------------------------------------------

    def has_passed_checkpoint():

        if linked_lesson_quiz is None:
            return False

        return QuizAttempt.query.filter_by(
            user_id=current_user.id,
            quiz_id=linked_lesson_quiz.id,
            passed=True
        ).first() is not None

    # =========================================================
    # 8. CERTIFICATE PROGRESS
    # =========================================================

    def update_student_certificate():

        db.session.flush()

        completed_records = Progress.query.filter_by(
            user_id=current_user.id,
            completed=True
        ).all()

        completed_lesson_ids = {
            record.lesson_id
            for record in completed_records
        }

        completed_count = len(completed_lesson_ids)

        completed_lessons = (
            Lesson.query.filter(
                Lesson.id.in_(completed_lesson_ids)
            ).all()
            if completed_lesson_ids
            else []
        )

        all_required_quizzes_passed = True

        for completed_lesson in completed_lessons:

            linked_quiz = LessonQuiz.query.filter_by(
                lesson_id=completed_lesson.id
            ).first()

            if linked_quiz is None:

                all_required_quizzes_passed = False
                break

            passed_checkpoint = QuizAttempt.query.filter_by(
                user_id=current_user.id,
                quiz_id=linked_quiz.id,
                passed=True
            ).first()

            if passed_checkpoint is None:

                all_required_quizzes_passed = False
                break

        certificate = Certificate.query.filter_by(
            student_id=current_user.id
        ).first()

        if (
            completed_count >= CERTIFICATE_REQUIRED_LESSONS
            and all_required_quizzes_passed
        ):

            if certificate is None:

                certificate = Certificate(
                    certificate_number=(
                        "SLR-"
                        + datetime.utcnow().strftime("%Y%m%d")
                        + "-"
                        + uuid4().hex[:10].upper()
                    ),
                    student_id=current_user.id,
                    course_id=course.id,
                    completed_lessons=completed_count
                )

                db.session.add(certificate)

            else:

                certificate.completed_lessons = completed_count

        elif certificate is not None:

            certificate.completed_lessons = completed_count

        return completed_count

    # =========================================================
    # 9. COMPLETE LESSON AND AWARD COINS + CASH ONCE
    # =========================================================

    def complete_lesson_after_quiz():

        progress_record = Progress.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()

        if progress_record and progress_record.completed:
            return "already_completed"

        study = LessonStudy.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()

        study_seconds = (
            int(study.study_seconds or 0)
            if study else 0
        )

        if study_seconds < REQUIRED_STUDY_SECONDS:
            return "study_required"

        if not has_passed_checkpoint():
            return "quiz_required"

        now = datetime.utcnow()

        if progress_record is None:

            progress_record = Progress(
                user_id=current_user.id,
                lesson_id=lesson_item.id,
                completed=True,
                completed_at=now
            )

            db.session.add(progress_record)

        else:

            progress_record.completed = True
            progress_record.completed_at = now

        if study:
            study.completed_at = now

        db.session.flush()

        # AWARD LEARNING COINS

        current_user.coins = (
            int(current_user.coins or 0)
            + COINS_PER_COMPLETED_LESSON
        )

        db.session.add(
            CoinTransaction(
                user_id=current_user.id,
                amount=COINS_PER_COMPLETED_LESSON,
                description=(
                    f"Completed lesson: {lesson_item.title}"
                )
            )
        )

        # CREDIT STUDENT WALLET

        cash_reward = (
            Decimal(str(COINS_PER_COMPLETED_LESSON))
            * RWF_PER_COIN
        )

        reward_reference = (
            f"lesson_reward:{current_user.id}:{lesson_item.id}"
        )

        existing_wallet_reward = WalletTransaction.query.filter_by(
            reference=reward_reference
        ).first()

        if existing_wallet_reward is None:

            current_balance = Decimal(
                str(current_user.wallet_balance or 0)
            )

            new_balance = current_balance + cash_reward

            current_user.wallet_balance = new_balance

            db.session.add(
                WalletTransaction(
                    user_id=current_user.id,
                    amount=cash_reward,
                    transaction_type="lesson_completion_reward",
                    description=(
                        f"Learning reward for lesson: "
                        f"{lesson_item.title}"
                    ),
                    status="completed",
                    reference=reward_reference,
                    balance_after=new_balance
                )
            )

        # UPDATE CERTIFICATE

        update_student_certificate()

        return "completed"

    # =========================================================
    # 10. POST ACTIONS
    # =========================================================

    if request.method == "POST":

        if role != "student":

            return json_error(
                "Only students can submit lesson activities.",
                403
            )

        # -----------------------------------------------------
        # ACTION 1: STUDY TIMER HEARTBEAT
        # -----------------------------------------------------

        if action == "study_ping":

            now = datetime.utcnow()

            study_record = LessonStudy.query.filter_by(
                user_id=current_user.id,
                lesson_id=lesson_item.id
            ).first()

            if progress and progress.completed:

                study_seconds = (
                    int(study_record.study_seconds or 0)
                    if study_record else 0
                )

                return json_success(
                    "Lesson already completed.",
                    completed=True,
                    study_seconds=study_seconds,
                    required_seconds=REQUIRED_STUDY_SECONDS,
                    remaining_seconds=0,
                    reading_position=(
                        study_record.reading_position
                        if study_record else 100
                    ),
                    assessment_unlocked=True,
                    can_complete=True,
                    quiz_required=True,
                    quiz_passed=has_passed_checkpoint()
                )

            if study_record is None:

                study_record = LessonStudy(
                    user_id=current_user.id,
                    lesson_id=lesson_item.id,
                    study_seconds=0,
                    reading_position=0,
                    started_at=now,
                    last_activity_at=now
                )

                db.session.add(study_record)

            else:

                if study_record.last_activity_at:

                    elapsed = (
                        now - study_record.last_activity_at
                    ).total_seconds()

                    if 0 < elapsed <= MAX_ALLOWED_INTERVAL:

                        credited_seconds = min(
                            int(elapsed),
                            MAX_HEARTBEAT_SECONDS
                        )

                        study_record.study_seconds = (
                            int(study_record.study_seconds or 0)
                            + credited_seconds
                        )

                study_record.last_activity_at = now

            try:

                reading_position = float(
                    submitted_value("reading_position", 0)
                )

                study_record.reading_position = max(
                    0,
                    min(100, reading_position)
                )

            except (TypeError, ValueError):
                pass

            try:

                db.session.commit()

            except Exception:

                db.session.rollback()

                current_app.logger.exception(
                    "Could not save lesson study progress."
                )

                return json_error(
                    "Could not save study progress.",
                    500
                )

            study_seconds = int(
                study_record.study_seconds or 0
            )

            remaining_seconds = max(
                REQUIRED_STUDY_SECONDS - study_seconds,
                0
            )

            checkpoint_passed = has_passed_checkpoint()

            quiz_record = load_lesson_quiz()

            assessment_unlocked = (
                study_seconds >= REQUIRED_STUDY_SECONDS
                and quiz_record is not None
            )

            return json_success(
                "Study progress saved.",
                completed=False,
                study_seconds=study_seconds,
                required_seconds=REQUIRED_STUDY_SECONDS,
                remaining_seconds=remaining_seconds,
                reading_position=study_record.reading_position,
                assessment_unlocked=assessment_unlocked,
                can_complete=(
                    study_seconds >= REQUIRED_STUDY_SECONDS
                    and checkpoint_passed
                ),
                quiz_required=True,
                quiz_passed=checkpoint_passed,
                quiz_available=quiz_record is not None
            )

        # -----------------------------------------------------
        # ACTION 2: ASK THE AI
        # -----------------------------------------------------

        elif action == "ask_ai":

            question = str(
                submitted_value("question", "") or ""
            ).strip()

            selected_text = str(
                submitted_value("selected_text", "") or ""
            ).strip()

            if len(selected_text) > 1000:

                return json_error(
                    "Please select a shorter passage (maximum 1,000 characters).",
                    400
                )

            if selected_text:

                if question:

                    question = (
                        "Selected lesson text:\n"
                        + selected_text
                        + "\n\nStudent question:\n"
                        + question
                    )

                else:

                    question = (
                        "Please explain this selected word or passage "
                        "in simple language, give an example, and explain "
                        "how it relates to this lesson:\n"
                        + selected_text
                    )

            if not question:

                return json_error(
                    "Select a word or passage, or enter your question.",
                    400
                )

            if len(question) > 2500:

                return json_error(
                    "Your question is too long. Please shorten it.",
                    400
                )

            api_key = (
                os.getenv("OPENAI_API_KEY")
                or OPENAI_API_KEY
            )

            if not api_key:

                return json_error(
                    "The AI assistant is not configured. Please contact the administrator.",
                    503
                )

            lesson_context = (
                lesson_item.content or ""
            )[:9000]

            instructions = f"""
You are the SmartLearn Rwanda Learning Assistant.
Help a secondary-school student understand the current lesson.

Student class: {current_user.grade or "Not specified"}
Course: {course.title}
Subject: {course.subject}
Current lesson: {lesson_item.title}

Rules:
1. Use clear, age-appropriate, simple English.
2. Explain unfamiliar words and ideas step by step.
3. Give a short educational example where useful.
4. Use the supplied lesson as your main reference.
5. If the lesson does not contain the answer, say so and clearly label
   any additional explanation.
6. Do not invent lesson facts or expose private student information.
7. Encourage understanding rather than copying.

CURRENT LESSON CONTENT:
{lesson_context}
""".strip()

            try:

                api_response = requests.post(
                    "https://api.openai.com/v1/responses",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": OPENAI_MODEL,
                        "instructions": instructions,
                        "input": question,
                        "max_output_tokens": 700
                    },
                    timeout=60
                )

                api_response.raise_for_status()

                result = api_response.json()

                answer = (
                    result.get("output_text") or ""
                ).strip()

                if not answer:

                    answer_parts = []

                    for item in result.get("output", []):

                        if item.get("type") == "message":

                            for content_item in item.get("content", []):

                                if content_item.get("type") == "output_text":

                                    answer_parts.append(
                                        content_item.get("text", "")
                                    )

                    answer = "\n".join(
                        answer_parts
                    ).strip()

                if not answer:

                    raise ValueError(
                        "The AI returned an empty response."
                    )

                db.session.add(
                    AITutorMessage(
                        user_id=current_user.id,
                        course_id=course.id,
                        role="user",
                        content=question
                    )
                )

                db.session.add(
                    AITutorMessage(
                        user_id=current_user.id,
                        course_id=course.id,
                        role="assistant",
                        content=answer
                    )
                )

                db.session.commit()

                if wants_json_response():

                    return json_success(
                        "The Learning Assistant has answered your question.",
                        answer=answer
                    )

                flash(
                    "The Learning Assistant has answered your question.",
                    "success"
                )

            except requests.RequestException:

                db.session.rollback()

                current_app.logger.exception(
                    "Lesson AI request failed for lesson %s.",
                    lesson_item.id
                )

                return json_error(
                    "The AI service could not be reached. Please try again.",
                    502
                )

            except Exception:

                db.session.rollback()

                current_app.logger.exception(
                    "Lesson AI processing failed for lesson %s.",
                    lesson_item.id
                )

                return json_error(
                    "The AI assistant could not prepare an answer. Please try again.",
                    500
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        # -----------------------------------------------------
        # ACTION 3: ASK TEACHER
        # -----------------------------------------------------

        elif action == "ask_teacher":

            try:

                teacher_id = int(
                    submitted_value("teacher_id", 0)
                )

            except (TypeError, ValueError):

                teacher_id = 0

            question = str(
                submitted_value("question", "") or ""
            ).strip()

            if not teacher_id:

                return json_error(
                    "Please select a teacher.",
                    400
                )

            teacher = User.query.filter(
                User.id == teacher_id,
                func.lower(User.role) == "teacher"
            ).first()

            if teacher is None:

                return json_error(
                    "The selected teacher account was not found.",
                    404
                )

            if not question:

                return json_error(
                    "Please enter your question for the teacher.",
                    400
                )

            if len(question) > 5000:

                return json_error(
                    "Your question is too long. Please use fewer than 5,000 characters.",
                    400
                )

            try:

                support_request = TeacherSupportRequest(
                    student_id=current_user.id,
                    teacher_id=teacher.id,
                    lesson_id=lesson_item.id,
                    question=question,
                    status="pending"
                )

                db.session.add(support_request)
                db.session.commit()

                if wants_json_response():

                    return json_success(
                        "Your question has been sent to the teacher.",
                        request_id=support_request.id,
                        status=support_request.status
                    )

                flash(
                    "Your question has been sent to the teacher.",
                    "success"
                )

            except Exception:

                db.session.rollback()

                current_app.logger.exception(
                    "Teacher support request failed."
                )

                return json_error(
                    "Your question could not be sent. Please try again.",
                    500
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        # -----------------------------------------------------
        # ACTION 4: VIDEO MEETING
        # -----------------------------------------------------

        elif action == "request_video":

            try:

                teacher_id = int(
                    submitted_value("teacher_id", 0)
                )

            except (TypeError, ValueError):

                teacher_id = 0

            teacher = User.query.filter(
                User.id == teacher_id,
                func.lower(User.role) == "teacher"
            ).first() if teacher_id else None

            if teacher is None:

                return json_error(
                    "Please select a registered teacher.",
                    400
                )

            scheduled_value = str(
                submitted_value("scheduled_at", "") or ""
            ).strip()

            scheduled_at = None

            if scheduled_value:

                try:

                    scheduled_at = datetime.strptime(
                        scheduled_value,
                        "%Y-%m-%dT%H:%M"
                    )

                except ValueError:

                    return json_error(
                        "Please provide a valid meeting date and time.",
                        400
                    )

                if scheduled_at <= datetime.utcnow():

                    return json_error(
                        "Please choose a future meeting date and time.",
                        400
                    )

            try:

                meeting = VideoMeeting(
                    student_id=current_user.id,
                    teacher_id=teacher.id,
                    scheduled_at=scheduled_at,
                    status="pending"
                )

                db.session.add(meeting)
                db.session.commit()

                if wants_json_response():

                    return json_success(
                        "Your video meeting request has been sent to the teacher.",
                        meeting_id=meeting.id,
                        status=meeting.status
                    )

                flash(
                    "Your video meeting request has been sent to the teacher.",
                    "success"
                )

            except Exception:

                db.session.rollback()

                current_app.logger.exception(
                    "Video meeting request failed."
                )

                return json_error(
                    "Your video meeting request could not be saved.",
                    500
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        # -----------------------------------------------------
        # ACTION 5: SUBMIT QUIZ
        # -----------------------------------------------------

        elif action == "submit_quiz":

            if linked_lesson_quiz is None:

                return json_error(
                    "This lesson does not yet have an assessment. "
                    "Please contact your teacher.",
                    403
                )

            quiz_record = load_lesson_quiz()

            if quiz_record is None:

                actual_question_count = QuizQuestion.query.filter_by(
                    quiz_id=linked_lesson_quiz.id
                ).count()

                return json_error(
                    "The assessment must contain at least 10 questions. "
                    f"This assessment currently contains {actual_question_count}. "
                    "Please contact your teacher.",
                    400
                )

            # -------------------------------------------------
            # CHECK MAXIMUM ATTEMPTS BEFORE ACCEPTING SUBMISSION
            # -------------------------------------------------

            attempt_info = get_quiz_attempt_information(
                quiz_record
            )

            if attempt_info["already_passed"]:

                return json_error(
                    "You have already passed this assessment. "
                    "Further attempts are not allowed.",
                    403
                )

            if attempt_info["attempts_exhausted"]:

                return json_error(
                    "You have used all allowed attempts for this assessment. "
                    "Please contact your teacher or administrator.",
                    403
                )

            study_record = LessonStudy.query.filter_by(
                user_id=current_user.id,
                lesson_id=lesson_item.id
            ).first()

            study_seconds = (
                int(study_record.study_seconds or 0)
                if study_record else 0
            )

            if study_seconds < REQUIRED_STUDY_SECONDS:

                return json_error(
                    "Complete at least 10 minutes of active study before taking the assessment.",
                    400
                )

            answer_mapping = session.get(
                quiz_session_key
            )

            if not isinstance(answer_mapping, dict):

                return json_error(
                    "Your assessment session has expired. Refresh the page and try again.",
                    400
                )

            if len(answer_mapping) != QUIZ_QUESTION_COUNT:

                return json_error(
                    "The assessment session is invalid. Please refresh the page.",
                    400
                )

            answers_payload = payload.get(
                "answers",
                {}
            )

            if not isinstance(answers_payload, dict):
                answers_payload = {}

            correct_answers = 0
            saved_answers = {}
            submitted_question_ids = set()

            for question_id, option_mapping in answer_mapping.items():

                try:

                    question_id_int = int(question_id)

                except (TypeError, ValueError):

                    return json_error(
                        "Invalid assessment question.",
                        400
                    )

                question = QuizQuestion.query.filter_by(
                    id=question_id_int,
                    quiz_id=quiz_record.id
                ).first()

                if question is None:

                    return json_error(
                        "An assessment question could not be found.",
                        400
                    )

                submitted_question_ids.add(
                    question_id_int
                )

                selected_value = (
                    request.form.get(
                        f"question_{question_id_int}"
                    )
                    or answers_payload.get(
                        str(question_id_int)
                    )
                    or ""
                )

                selected_display = str(
                    selected_value
                ).strip().upper()

                if selected_display not in ("A", "B", "C", "D"):

                    return json_error(
                        "Please answer all 10 questions before submitting.",
                        400
                    )

                selected_original = option_mapping.get(
                    selected_display
                )

                if selected_original not in ("A", "B", "C", "D"):

                    return json_error(
                        "Invalid answer selection. Refresh the assessment.",
                        400
                    )

                saved_answers[str(question_id_int)] = (
                    selected_original
                )

                correct_option = (
                    question.correct_option or ""
                ).strip().upper()

                if selected_original == correct_option:
                    correct_answers += 1

            if len(submitted_question_ids) != QUIZ_QUESTION_COUNT:

                return json_error(
                    "The assessment must contain exactly 10 questions.",
                    400
                )

            score = correct_answers

            passed = score >= QUIZ_PASS_MARK

            attempt = QuizAttempt(
                user_id=current_user.id,
                lesson_id=lesson_item.id,
                quiz_id=quiz_record.id,
                score=score,
                correct_answers=correct_answers,
                total_questions=QUIZ_QUESTION_COUNT,
                passed=passed,
                answers=json.dumps(saved_answers)
            )

            try:

                db.session.add(attempt)

                db.session.flush()

                completion_status = None

                if passed:

                    completion_status = (
                        complete_lesson_after_quiz()
                    )

                db.session.commit()

                session.pop(
                    quiz_session_key,
                    None
                )

                session.modified = True

                # GET UPDATED ATTEMPT INFORMATION

                updated_attempt_info = (
                    get_quiz_attempt_information(quiz_record)
                )

                study_record = LessonStudy.query.filter_by(
                    user_id=current_user.id,
                    lesson_id=lesson_item.id
                ).first()

                study_seconds = (
                    int(study_record.study_seconds or 0)
                    if study_record else 0
                )

                study_time_completed = (
                    study_seconds >= REQUIRED_STUDY_SECONDS
                )

                lesson_completed = completion_status in (
                    "completed",
                    "already_completed"
                )

                # -------------------------------------------------
                # RESULT MESSAGE
                # -------------------------------------------------

                if not passed:

                    message = (
                        f"You scored {score}/10. "
                        f"You need at least {QUIZ_PASS_MARK}/10 "
                        f"({QUIZ_PASS_PERCENTAGE}%) to pass. "
                        f"Attempts used: "
                        f"{updated_attempt_info['attempts_used']}/"
                        f"{updated_attempt_info['maximum_attempts']}. "
                        f"Attempts remaining: "
                        f"{updated_attempt_info['attempts_remaining']}."
                    )

                    if updated_attempt_info["attempts_exhausted"]:

                        message += (
                            " You have exhausted your attempts. "
                            "Contact your teacher or administrator."
                        )

                elif completion_status == "completed":

                    message = (
                        f"Excellent! You scored {score}/10, passed "
                        "the assessment and completed this lesson. "
                        f"You earned {COINS_PER_COMPLETED_LESSON} "
                        "learning coins and "
                        f"{COINS_PER_COMPLETED_LESSON} RWF."
                    )

                elif completion_status == "already_completed":

                    message = (
                        f"You passed with {score}/10. "
                        "This lesson was already completed."
                    )

                elif completion_status == "study_required":

                    message = (
                        f"Congratulations! You scored {score}/10 "
                        "and passed the assessment. Continue studying "
                        "until you reach 10 minutes to complete the lesson."
                    )

                else:

                    message = (
                        f"You passed with {score}/10. "
                        "Your result has been saved."
                    )

                # -------------------------------------------------
                # JSON RESPONSE
                # -------------------------------------------------

                if wants_json_response():

                    return json_success(
                        message,

                        score=score,

                        correct_answers=correct_answers,

                        total_questions=QUIZ_QUESTION_COUNT,

                        percentage=round(
                            score / QUIZ_QUESTION_COUNT * 100
                        ),

                        passed=passed,

                        pass_mark=QUIZ_PASS_MARK,

                        pass_percentage=QUIZ_PASS_PERCENTAGE,

                        completed=lesson_completed,

                        assessment_unlocked=True,

                        can_complete=(
                            study_time_completed and passed
                        ),

                        quiz_passed=passed,

                        quiz_required=True,

                        study_seconds=study_seconds,

                        required_seconds=REQUIRED_STUDY_SECONDS,

                        remaining_seconds=max(
                            REQUIRED_STUDY_SECONDS - study_seconds,
                            0
                        ),

                        maximum_attempts=(
                            updated_attempt_info["maximum_attempts"]
                        ),

                        attempts_used=(
                            updated_attempt_info["attempts_used"]
                        ),

                        attempts_remaining=(
                            updated_attempt_info["attempts_remaining"]
                        ),

                        attempts_exhausted=(
                            updated_attempt_info["attempts_exhausted"]
                        ),

                        next_lesson_url=(
                            next_lesson_url
                            if lesson_completed
                            else None
                        )
                    )

                flash(
                    message,
                    "success" if passed else "warning"
                )

            except Exception:

                db.session.rollback()

                current_app.logger.exception(
                    "Could not save quiz attempt."
                )

                if wants_json_response():

                    return json_error(
                        "Unable to save your assessment result. Please try again.",
                        500
                    )

                flash(
                    "Unable to save your assessment result. Please try again.",
                    "danger"
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        # -----------------------------------------------------
        # ACTION 6: COMPLETE LESSON
        # -----------------------------------------------------

        elif action == "complete_lesson":

            try:

                completion_status = (
                    complete_lesson_after_quiz()
                )

                if completion_status == "already_completed":

                    message = (
                        "You have already completed this lesson."
                    )

                    if wants_json_response():

                        return json_success(
                            message,
                            completed=True,
                            next_lesson_url=next_lesson_url
                        )

                    flash(message, "info")

                elif completion_status == "study_required":

                    message = (
                        "You need at least 10 minutes of active study "
                        "before completing this lesson."
                    )

                    if wants_json_response():

                        return json_error(message, 400)

                    flash(message, "warning")

                elif completion_status == "quiz_required":

                    message = (
                        f"You must pass this lesson's assessment with "
                        f"at least {QUIZ_PASS_MARK}/10 "
                        f"({QUIZ_PASS_PERCENTAGE}%) before completing "
                        "this lesson."
                    )

                    if wants_json_response():

                        return json_error(message, 400)

                    flash(message, "warning")

                else:

                    db.session.commit()

                    message = (
                        "Congratulations! Your lesson is complete. "
                        f"You earned {COINS_PER_COMPLETED_LESSON} "
                        "learning coins and "
                        f"{COINS_PER_COMPLETED_LESSON} RWF in your wallet."
                    )

                    if wants_json_response():

                        return json_success(
                            message,
                            completed=True,
                            coins_earned=COINS_PER_COMPLETED_LESSON,
                            cash_earned=COINS_PER_COMPLETED_LESSON,
                            wallet_balance=str(
                                current_user.wallet_balance
                            ),
                            next_lesson_url=next_lesson_url
                        )

                    flash(message, "success")

            except Exception:

                db.session.rollback()

                current_app.logger.exception(
                    "Lesson completion failed."
                )

                if wants_json_response():

                    return json_error(
                        "Unable to complete this lesson. Please try again.",
                        500
                    )

                flash(
                    "Unable to complete this lesson. Please try again.",
                    "danger"
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        return json_error(
            "Invalid lesson action.",
            400
        )

    # =========================================================
    # 11. LOAD QUIZ FOR PAGE DISPLAY
    # =========================================================

    quiz = None
    quiz_questions = []
    quiz_attempts = []
    passed_attempt = None
    latest_attempt = None
    quiz_review = []
    quiz_status_message = None

    maximum_attempts = DEFAULT_QUIZ_MAX_ATTEMPTS
    attempts_used = 0
    attempts_remaining = 0
    attempts_exhausted = False

    if role == "student":

        quiz = load_lesson_quiz()

        if quiz:

            attempt_info = get_quiz_attempt_information(
                quiz
            )

            maximum_attempts = attempt_info["maximum_attempts"]
            attempts_used = attempt_info["attempts_used"]
            attempts_remaining = attempt_info["attempts_remaining"]
            attempts_exhausted = attempt_info["attempts_exhausted"]

            quiz_attempts = (
                QuizAttempt.query
                .filter_by(
                    user_id=current_user.id,
                    quiz_id=quiz.id
                )
                .order_by(
                    QuizAttempt.created_at.desc(),
                    QuizAttempt.id.desc()
                )
                .all()
            )

            passed_attempt = next(
                (
                    item for item in quiz_attempts
                    if item.passed
                ),
                None
            )

            latest_attempt = (
                quiz_attempts[0]
                if quiz_attempts
                else None
            )

            if passed_attempt:

                quiz_status_message = (
                    "You have already passed this assessment."
                )

            elif attempts_exhausted:

                quiz_status_message = (
                    "You have used all "
                    f"{maximum_attempts} allowed attempts. "
                    "Please contact your teacher or administrator."
                )

            else:

                quiz_questions, _ = get_randomized_quiz(
                    quiz
                )

                if not quiz_questions:

                    quiz_status_message = (
                        "The assessment could not be prepared. "
                        "Please contact your teacher or administrator."
                    )

        elif linked_lesson_quiz is None:

            quiz_status_message = (
                "This lesson does not have an assessment yet. "
                "Your teacher or administrator must create and link "
                "an assessment containing at least 10 questions."
            )

        else:

            actual_question_count = QuizQuestion.query.filter_by(
                quiz_id=linked_lesson_quiz.id
            ).count()

            quiz_status_message = (
                f"The assessment linked to this lesson contains "
                f"{actual_question_count} questions. It requires at least "
                f"{QUIZ_QUESTION_COUNT} questions before students can take it."
            )

        # -----------------------------------------------------
        # LOAD LATEST ATTEMPT REVIEW
        # -----------------------------------------------------

        if latest_attempt and quiz:

            try:

                submitted_answers = json.loads(
                    latest_attempt.answers or "{}"
                )

                original_questions = QuizQuestion.query.filter_by(
                    quiz_id=quiz.id
                ).all()

                questions_by_id = {
                    str(question.id): question
                    for question in original_questions
                }

                for question_id, selected in submitted_answers.items():

                    question = questions_by_id.get(
                        str(question_id)
                    )

                    if question is None:
                        continue

                    option_text = {
                        "A": question.option_a,
                        "B": question.option_b,
                        "C": question.option_c,
                        "D": question.option_d
                    }

                    selected_text = option_text.get(
                        selected,
                        ""
                    )

                    correct = (
                        question.correct_option or ""
                    ).strip().upper()

                    correct_text = option_text.get(
                        correct,
                        ""
                    )

                    quiz_review.append({
                        "question": question,
                        "selected_answer": selected,
                        "selected_text": selected_text,
                        "correct_answer": correct,
                        "correct_text": correct_text,
                        "is_correct": selected == correct
                    })

            except (TypeError, ValueError, json.JSONDecodeError):

                current_app.logger.exception(
                    "Could not load submitted quiz answers."
                )

    # =========================================================
    # 12. CURRENT STUDY INFORMATION
    # =========================================================

    progress = (
        Progress.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()
        if role == "student"
        else None
    )

    study_record = (
        LessonStudy.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()
        if role == "student"
        else None
    )

    completed = bool(
        progress and progress.completed
    )

    study_seconds = (
        int(study_record.study_seconds or 0)
        if study_record else 0
    )

    reading_position = (
        study_record.reading_position
        if study_record else 0
    )

    quiz_passed = bool(
        passed_attempt and passed_attempt.passed
    )

    quiz_available = (
        linked_lesson_quiz is not None
        and quiz is not None
    )

    assessment_unlocked = (
        study_seconds >= REQUIRED_STUDY_SECONDS
        and quiz_available
        and not attempts_exhausted
        and not quiz_passed
    )

    can_complete = (
        study_seconds >= REQUIRED_STUDY_SECONDS
        and quiz_passed
    )

    if completed:

        assessment_unlocked = False
        can_complete = True

    # =========================================================
    # 13. CERTIFICATE PROGRESS
    # =========================================================

    certificate_progress = 0
    certificate = None

    if role == "student":

        completed_records = Progress.query.filter_by(
            user_id=current_user.id,
            completed=True
        ).all()

        certificate_progress = len({
            record.lesson_id
            for record in completed_records
        })

        certificate = Certificate.query.filter_by(
            student_id=current_user.id
        ).first()

    # =========================================================
    # 14. TEACHER SUPPORT AND VIDEO MEETINGS
    # =========================================================

    registered_teachers = []
    teacher_support_requests = []
    video_meetings = []
    ai_messages = []

    if role == "student":

        registered_teachers = User.query.filter(
            func.lower(User.role) == "teacher"
        ).order_by(
            User.full_name.asc()
        ).all()

        teacher_support_requests = TeacherSupportRequest.query.filter_by(
            student_id=current_user.id,
            lesson_id=lesson_item.id
        ).order_by(
            TeacherSupportRequest.created_at.desc()
        ).all()

        video_meetings = VideoMeeting.query.filter_by(
            student_id=current_user.id
        ).order_by(
            VideoMeeting.created_at.desc()
        ).limit(10).all()

        ai_messages = AITutorMessage.query.filter_by(
            user_id=current_user.id,
            course_id=course.id
        ).order_by(
            AITutorMessage.created_at.desc()
        ).limit(12).all()

        ai_messages.reverse()

    # =========================================================
    # 15. CLEAN LESSON CONTENT
    # =========================================================

    lesson_content = (
        lesson_item.content or ""
    ).replace("", "•")

    # =========================================================
    # 16. RENDER LESSON PAGE
    # =========================================================

    return render_template(
        "lesson.html",

        lesson=lesson_item,
        lesson_content=lesson_content,
        course=course,

        lesson_position=lesson_position,

        is_quiz_checkpoint=is_quiz_checkpoint,
        quiz_required=is_quiz_checkpoint,
        quiz_available=quiz_available,

        next_lesson=next_lesson,
        next_lesson_url=next_lesson_url,

        progress=progress,
        completed=completed,

        study_seconds=study_seconds,
        required_study_seconds=REQUIRED_STUDY_SECONDS,
        reading_position=reading_position,

        can_complete=can_complete,
        assessment_unlocked=assessment_unlocked,

        quiz=quiz,
        quiz_questions=quiz_questions,
        quiz_attempts=quiz_attempts,
        passed_attempt=passed_attempt,
        latest_attempt=latest_attempt,
        quiz_review=quiz_review,
        quiz_status_message=quiz_status_message,
        quiz_passed=quiz_passed,

        quiz_pass_mark=QUIZ_PASS_MARK,
        quiz_pass_percentage=QUIZ_PASS_PERCENTAGE,
        quiz_question_count=QUIZ_QUESTION_COUNT,

        maximum_attempts=maximum_attempts,
        attempts_used=attempts_used,
        attempts_remaining=attempts_remaining,
        attempts_exhausted=attempts_exhausted,

        certificate_progress=certificate_progress,
        certificate_required=CERTIFICATE_REQUIRED_LESSONS,
        certificate=certificate,

        registered_teachers=registered_teachers,
        teacher_support_requests=teacher_support_requests,
        video_meetings=video_meetings,
        ai_messages=ai_messages,

        coins_per_completed_lesson=COINS_PER_COMPLETED_LESSON,
        cash_per_completed_lesson=(
            COINS_PER_COMPLETED_LESSON * RWF_PER_COIN
        )
    )



@app.route(
    "/admin/wallet-deposits/<int:deposit_id>/approve",
    methods=["POST"]
)
@login_required
def approve_wallet_deposit(deposit_id):

    # =====================================================
    # 1. ADMINISTRATOR PERMISSION CHECK
    # =====================================================

    role = (current_user.role or "").strip().lower()

    if role not in ["admin", "administrator"]:
        abort(403)

    try:

        # =====================================================
        # 2. LOCK AND RETRIEVE THE DEPOSIT
        # =====================================================

        deposit = (
            WalletDeposit.query
            .filter_by(id=deposit_id)
            .with_for_update()
            .first()
        )

        if deposit is None:
            abort(404)

        status = (deposit.status or "").strip().lower()

        # Prevent duplicate wallet credit.
        if status == "approved":
            flash(
                "This deposit has already been approved.",
                "info"
            )
            return redirect(url_for("admin_wallet_deposits"))

        if status != "pending":
            flash(
                "Only pending deposits can be approved.",
                "warning"
            )
            return redirect(url_for("admin_wallet_deposits"))

        # =====================================================
        # 3. RETRIEVE AND LOCK THE STUDENT ACCOUNT
        # =====================================================

        student = (
            User.query
            .filter_by(id=deposit.user_id)
            .with_for_update()
            .first()
        )

        if student is None:
            flash(
                "The student associated with this deposit was not found.",
                "danger"
            )
            return redirect(url_for("admin_wallet_deposits"))

        if (student.role or "").strip().lower() != "student":
            flash(
                "This deposit does not belong to a student account.",
                "danger"
            )
            return redirect(url_for("admin_wallet_deposits"))

        # =====================================================
        # 4. VALIDATE DEPOSIT AMOUNT
        # =====================================================

        amount = Decimal(str(deposit.amount or "0"))

        if not amount.is_finite() or amount <= Decimal("0"):
            flash(
                "Invalid deposit amount. The wallet was not credited.",
                "danger"
            )
            return redirect(url_for("admin_wallet_deposits"))

        # =====================================================
        # 5. GENERATE UNIQUE TRANSACTION REFERENCE
        # =====================================================

        deposit_transaction_reference = (
            f"wallet_deposit:{deposit.id}"
        )

        # Prevent duplicate transaction records.
        existing_transaction = (
            WalletTransaction.query
            .filter_by(reference=deposit_transaction_reference)
            .first()
        )

        if existing_transaction is not None:
            raise ValueError(
                "A transaction already exists for this deposit. "
                "Approval was stopped to prevent duplicate credit."
            )

        # =====================================================
        # 6. VALIDATE CURRENT WALLET BALANCE
        # =====================================================

        current_balance = Decimal(
            str(student.wallet_balance or "0.00")
        )

        if (
            not current_balance.is_finite()
            or current_balance < Decimal("0")
        ):
            raise InvalidOperation(
                "Invalid existing student wallet balance."
            )

        # =====================================================
        # 7. CALCULATE NEW WALLET BALANCE
        # =====================================================

        new_balance = current_balance + amount

        # =====================================================
        # 8. UPDATE STUDENT WALLET
        # =====================================================

        student.wallet_balance = new_balance

        # =====================================================
        # 9. UPDATE DEPOSIT APPROVAL INFORMATION
        # =====================================================

        deposit.status = "approved"

        if hasattr(deposit, "reviewed_by_id"):
            deposit.reviewed_by_id = current_user.id

        if hasattr(deposit, "reviewed_at"):
            deposit.reviewed_at = datetime.utcnow()

        # =====================================================
        # 10. CREATE WALLET TRANSACTION RECORD
        # =====================================================

        wallet_transaction = WalletTransaction(
            user_id=student.id,
            amount=amount,
            transaction_type="deposit",
            description=(
                f"Wallet deposit approved. "
                f"Deposit ID: {deposit.id}. "
                f"Payment reference: {deposit.payment_reference}"
            ),
            status="completed",
            reference=deposit_transaction_reference,
            balance_after=new_balance
        )

        db.session.add(wallet_transaction)

        # =====================================================
        # 11. COMMIT ALL CHANGES TOGETHER
        # =====================================================

        db.session.commit()

        # =====================================================
        # 12. SUCCESS MESSAGE
        # =====================================================

        flash(
            f"Deposit of {amount:,.0f} RWF approved successfully. "
            f"New wallet balance: {new_balance:,.0f} RWF.",
            "success"
        )

    except (InvalidOperation, ValueError, TypeError) as error:

        db.session.rollback()

        current_app.logger.exception(
            "Invalid wallet deposit amount or wallet balance."
        )

        flash(
            str(error) if str(error) else (
                "Invalid deposit amount or wallet balance. "
                "The wallet was not updated."
            ),
            "danger"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Wallet deposit approval failed."
        )

        flash(
            "Could not approve the deposit or update the wallet. "
            "Please check the application logs.",
            "danger"
        )

    return redirect(url_for("admin_wallet_deposits"))


@app.route(
    "/admin/wallet-deposits/<int:deposit_id>/reject",
    methods=["POST"]
)
@login_required
def reject_wallet_deposit(deposit_id):

    if current_user.role not in ["admin", "administrator"]:
        abort(403)

    deposit = WalletDeposit.query.get_or_404(deposit_id)

    if deposit.status == "rejected":
        flash("This deposit has already been rejected.", "info")
        return redirect(url_for("admin_wallet_deposits"))

    if deposit.status == "approved":
        flash("An approved deposit cannot be rejected here.", "warning")
        return redirect(url_for("admin_wallet_deposits"))

    if deposit.status != "pending":
        flash("Only pending deposits can be rejected.", "warning")
        return redirect(url_for("admin_wallet_deposits"))

    deposit.status = "rejected"

    db.session.commit()

    flash("Wallet deposit rejected successfully.", "success")

    return redirect(url_for("admin_wallet_deposits"))

@app.route("/admin/learning-reports")
@login_required
def learning_reports():

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    students = User.query.filter_by(
        role="student"
    ).order_by(User.full_name).all()

    reports = []

    for student in students:

        total_lessons = Lesson.query.join(
            Course, Lesson.course_id == Course.id
        ).filter(
            Course.is_published.is_(True),
            or_(
                Course.grade == student.grade,
                Course.id.in_(
                    db.session.query(CourseAssignment.course_id).filter_by(
                        student_id=student.id
                    )
                )
            )
        ).count()

        completed_lessons = (
            Progress.query
            .join(Lesson, Progress.lesson_id == Lesson.id)
            .join(Course, Lesson.course_id == Course.id)
            .filter(
                Progress.user_id == student.id,
                Progress.completed.is_(True),
                Course.is_published.is_(True),
                or_(
                    Course.grade == student.grade,
                    Course.id.in_(
                        db.session.query(
                            CourseAssignment.course_id
                        ).filter_by(student_id=student.id)
                    )
                )
            )
            .count()
        )

        reports.append({
            "student": student,
            "total_lessons": total_lessons,
            "completed_lessons": completed_lessons,
            "coins": student.coins or 0,
            "progress_percent": (
                round(completed_lessons / total_lessons * 100)
                if total_lessons else 0
            )
        })

    return render_template(
        "admin/learning_reports.html",
        reports=reports
    )


# ==========================================
# STUDENT: MY LEARNING COINS
# ==========================================

@app.route("/my-coins")
@login_required
def my_coins():

    if (current_user.role or "").strip().lower() != "student":
        abort(403)

    transactions = CoinTransaction.query.filter_by(
        user_id=current_user.id
    ).order_by(
        CoinTransaction.created_at.desc()
    ).all()

    return render_template(
        "student/my_coins.html",
        coins=current_user.coins or 0,
        transactions=transactions
    )


# ==========================================
# STUDENT: REQUEST A REWARD
# ==========================================

@app.route("/reward-requests", methods=["GET", "POST"])
@login_required
def reward_requests():

    if (current_user.role or "").strip().lower() != "student":
        abort(403)

    if request.method == "POST":

        reward_name = request.form.get(
            "reward_name", ""
        ).strip()

        reason = request.form.get(
            "reason", ""
        ).strip()

        try:
            coins_requested = int(
                request.form.get("coins_requested", "0")
            )
        except (ValueError, TypeError):
            coins_requested = 0

        if not reward_name or coins_requested <= 0:
            flash("Enter a valid reward and coin amount.", "danger")
            return redirect(url_for("reward_requests"))

        if coins_requested > (current_user.coins or 0):
            flash("You do not have enough coins for this request.", "warning")
            return redirect(url_for("reward_requests"))

        reward = RewardRequest(
            user_id=current_user.id,
            reward_name=reward_name,
            coins_requested=coins_requested,
            reason=reason,
            status="pending"
        )

        db.session.add(reward)
        db.session.commit()

        flash("Your reward request has been submitted.", "success")
        return redirect(url_for("reward_requests"))

    requests_list = RewardRequest.query.filter_by(
        user_id=current_user.id
    ).order_by(
        RewardRequest.created_at.desc()
    ).all()

    return render_template(
        "student/reward_requests.html",
        reward_requests=requests_list,
        coins=current_user.coins or 0
    )


# ==========================================
# ADMIN: VIEW ALL REWARD REQUESTS
# ==========================================
@app.route("/admin/reward-requests")
@login_required
def admin_reward_requests():

    if (current_user.role or "").strip().lower() not in ("admin", "administrator"):
        abort(403)

    # Load all reward requests
    reward_requests = RewardRequest.query.order_by(
        RewardRequest.created_at.desc()
    ).all()

    # Calculate request statistics
    pending_reward_count = RewardRequest.query.filter_by(
        status="pending"
    ).count()

    approved_reward_count = RewardRequest.query.filter_by(
        status="approved"
    ).count()

    rejected_reward_count = RewardRequest.query.filter_by(
        status="rejected"
    ).count()

    return render_template(
        "admin/reward_requests.html",
        reward_requests=reward_requests,
        pending_reward_count=pending_reward_count,
        approved_reward_count=approved_reward_count,
        rejected_reward_count=rejected_reward_count
    )

# ==========================================
# ADMIN: APPROVE OR REJECT REWARD REQUEST
# ==========================================

@app.route(
    "/admin/reward-request/<int:request_id>/<action>",
    methods=["POST"]
)
@login_required
def review_reward_request(request_id, action):

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    if action not in ("approve", "reject"):
        abort(400)

    reward = RewardRequest.query.get_or_404(request_id)

    if reward.status != "pending":
        flash("This reward request has already been reviewed.", "warning")
        return redirect(url_for("admin_reward_requests"))

    student = User.query.get_or_404(reward.user_id)

    admin_note = request.form.get("admin_note", "").strip()

    try:
        if action == "approve":

            # Verify balance again before deducting coins.
            if (student.coins or 0) < reward.coins_requested:
                flash(
                    "The student does not have enough coins. Request rejected.",
                    "danger"
                )
                return redirect(url_for("admin_reward_requests"))

            student.coins -= reward.coins_requested

            transaction = CoinTransaction(
                user_id=student.id,
                amount=-reward.coins_requested,
                description=(
                    f"Reward redeemed: {reward.reward_name}"
                )
            )

            db.session.add(transaction)
            reward.status = "approved"

        else:
            reward.status = "rejected"

        reward.admin_note = admin_note
        reward.reviewed_at = datetime.utcnow()
        reward.reviewed_by_id = current_user.id

        db.session.commit()

        flash(
            f"Reward request {reward.status} successfully.",
            "success"
        )

    except Exception:
        db.session.rollback()
        app.logger.exception("Reward request review failed.")
        flash("Could not process this reward request.", "danger")

    return redirect(url_for("admin_reward_requests"))





@app.route("/admin")
@app.route("/admin/dashboard")
@login_required
def admin_dashboard():

    # =====================================================
    # ADMIN ACCESS
    # =====================================================

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    # =====================================================
    # COIN CONVERSION
    # 1 COIN = 1 RWF
    # =====================================================

    COIN_TO_RWF_RATE = Decimal("1")

    def coins_to_rwf(coins):
        return Decimal(str(coins or 0)) * COIN_TO_RWF_RATE

    # =====================================================
    # GENERAL STATISTICS
    # =====================================================

    student_filter = db.func.lower(User.role) == "student"

    total_students = User.query.filter(student_filter).count()

    total_teachers = User.query.filter(
        db.func.lower(User.role) == "teacher"
    ).count()

    total_courses = Course.query.count()
    total_lessons = Lesson.query.count()

    # =====================================================
    # SUBSCRIPTION STATISTICS
    # =====================================================

    pending_count = Subscription.query.filter(
        db.func.lower(Subscription.status) == "pending"
    ).count()

    approved_count = Subscription.query.filter(
        db.func.lower(Subscription.status) == "approved"
    ).count()

    rejected_count = Subscription.query.filter(
        db.func.lower(Subscription.status) == "rejected"
    ).count()

    # =====================================================
    # USER AND COURSE RECORDS
    # =====================================================

    users = User.query.order_by(
        User.created_at.desc()
    ).limit(10).all()

    courses = Course.query.order_by(
        Course.id.desc()
    ).limit(10).all()

    pending_subscriptions = Subscription.query.filter(
        db.func.lower(Subscription.status) == "pending"
    ).order_by(
        Subscription.created_at.desc()
    ).all()

    # =====================================================
    # SUBSCRIPTION REVENUE
    # KEPT SEPARATE FROM STUDENT LEARNING REWARDS
    # =====================================================

    approved_subscriptions = Subscription.query.filter(
        db.func.lower(Subscription.status) == "approved"
    ).all()

    total_verified_revenue = sum(
        (
            Decimal(str(item.amount or 0))
            for item in approved_subscriptions
        ),
        Decimal("0")
    )

    # =====================================================
    # COIN STATISTICS
    # 1000 COINS = 1000 RWF
    # =====================================================

    total_coins = db.session.query(
        db.func.coalesce(
            db.func.sum(User.coins), 0
        )
    ).filter(
        student_filter
    ).scalar() or 0

    total_coins = int(total_coins)

    students_with_coins = User.query.filter(
        student_filter,
        User.coins > 0
    ).count()

    total_coins_earned = db.session.query(
        db.func.coalesce(
            db.func.sum(CoinTransaction.amount), 0
        )
    ).filter(
        CoinTransaction.amount > 0,
        CoinTransaction.user_id.in_(
            db.session.query(User.id).filter(student_filter)
        )
    ).scalar() or 0

    total_coins_earned = int(total_coins_earned)

    # Convert current and historical coins to RWF.
    total_student_coins_rwf = coins_to_rwf(total_coins)

    total_coins_earned_rwf = coins_to_rwf(
        total_coins_earned
    )

    # =====================================================
    # STUDENT WALLET BALANCES
    # =====================================================

    total_student_wallet_balance = db.session.query(
        db.func.coalesce(
            db.func.sum(User.wallet_balance), 0
        )
    ).filter(
        student_filter
    ).scalar() or 0

    total_student_wallet_balance = Decimal(
        str(total_student_wallet_balance)
    )

    # =====================================================
    # WITHDRAWAL STATISTICS
    # =====================================================

    all_withdrawals = Withdrawal.query.all()

    total_withdrawn = sum(
        (
            Decimal(str(item.amount or 0))
            for item in all_withdrawals
            if (item.status or "").strip().lower() == "paid"
        ),
        Decimal("0")
    )

    reserved_withdrawals = sum(
        (
            Decimal(str(item.amount or 0))
            for item in all_withdrawals
            if (item.status or "").strip().lower()
            in ("pending", "processing")
        ),
        Decimal("0")
    )

    # =====================================================
    # STUDENT REWARD BALANCE
    #
    # This is the combined balance currently stored in
    # student wallets. It is NOT platform revenue.
    # =====================================================

    outstanding_student_rewards = total_student_wallet_balance

    # Keep this variable for compatibility with an older
    # dashboard template. Update its displayed label to:
    # Outstanding Student Wallet Balance.
    available_balance = outstanding_student_rewards

    # =====================================================
    # LESSON COMPLETION WALLET REWARDS
    # =====================================================

    total_lesson_rewards = db.session.query(
        db.func.coalesce(
            db.func.sum(WalletTransaction.amount), 0
        )
    ).filter(
        db.func.lower(
            WalletTransaction.transaction_type
        ) == "lesson_completion_reward",

        db.func.lower(
            WalletTransaction.status
        ) == "completed"
    ).scalar() or 0

    total_lesson_rewards = Decimal(
        str(total_lesson_rewards)
    )

    total_rewarded_lessons = WalletTransaction.query.filter(
        db.func.lower(
            WalletTransaction.transaction_type
        ) == "lesson_completion_reward",

        db.func.lower(
            WalletTransaction.status
        ) == "completed"
    ).count()

    # =====================================================
    # REWARD SUMMARY FOR EACH STUDENT
    # =====================================================

    student_reward_summary = (
        db.session.query(
            WalletTransaction.user_id.label("student_id"),

            db.func.count(
                WalletTransaction.id
            ).label("lessons_rewarded"),

            db.func.coalesce(
                db.func.sum(WalletTransaction.amount), 0
            ).label("total_earned")
        )
        .filter(
            db.func.lower(
                WalletTransaction.transaction_type
            ) == "lesson_completion_reward",

            db.func.lower(
                WalletTransaction.status
            ) == "completed"
        )
        .group_by(
            WalletTransaction.user_id
        )
        .subquery()
    )

    student_reward_rows = (
        db.session.query(
            User.id.label("student_id"),
            User.full_name,
            User.wallet_balance,

            db.func.coalesce(
                student_reward_summary.c.lessons_rewarded, 0
            ).label("lessons_rewarded"),

            db.func.coalesce(
                student_reward_summary.c.total_earned, 0
            ).label("total_earned")
        )
        .outerjoin(
            student_reward_summary,
            User.id == student_reward_summary.c.student_id
        )
        .filter(student_filter)
        .order_by(
            User.full_name.asc()
        )
        .all()
    )

    # =====================================================
    # RECENT LESSON REWARD TRANSACTIONS
    # =====================================================

    lesson_reward_transactions = (
        WalletTransaction.query
        .filter(
            db.func.lower(
                WalletTransaction.transaction_type
            ) == "lesson_completion_reward",

            db.func.lower(
                WalletTransaction.status
            ) == "completed"
        )
        .order_by(
            WalletTransaction.created_at.desc()
        )
        .limit(20)
        .all()
    )

    # =====================================================
    # REWARD REQUESTS
    # =====================================================

    reward_requests = RewardRequest.query.order_by(
        RewardRequest.created_at.desc()
    ).limit(20).all()

    pending_reward_count = RewardRequest.query.filter(
        db.func.lower(RewardRequest.status) == "pending"
    ).count()

    approved_reward_count = RewardRequest.query.filter(
        db.func.lower(RewardRequest.status) == "approved"
    ).count()

    rejected_reward_count = RewardRequest.query.filter(
        db.func.lower(RewardRequest.status) == "rejected"
    ).count()

    # =====================================================
    # COURSE COMPLETION STATISTICS
    # =====================================================

    course_completions = (
        CourseCompletion.query
        .order_by(
            CourseCompletion.completed_at.desc()
        )
        .limit(20)
        .all()
    )

    total_completed_courses = CourseCompletion.query.count()

    # =====================================================
    # AUTOMATIC COURSE ENROLLMENT STATISTICS
    # =====================================================

    total_automatic_enrollments = CourseEnrollment.query.filter_by(
        enrollment_type="automatic"
    ).count()

    total_active_enrollments = CourseEnrollment.query.filter_by(
        status="active"
    ).count()

    # =====================================================
    # SUBSCRIPTION CHART
    # =====================================================

    subscription_chart = {
        "labels": ["Pending", "Approved", "Rejected"],
        "values": [
            pending_count,
            approved_count,
            rejected_count
        ]
    }

    # =====================================================
    # STUDENTS BY CLASS CHART
    # =====================================================

    grade_labels = [f"S{i}" for i in range(1, 7)]

    grade_values = [
        User.query.filter(
            student_filter,
            User.grade == grade
        ).count()
        for grade in grade_labels
    ]

    grade_chart = {
        "labels": grade_labels,
        "values": grade_values
    }

    # =====================================================
    # FINANCIAL CHART DATA
    # =====================================================

    learning_finance_chart = {
        "labels": [
            "Student Coin Value",
            "Lesson Wallet Rewards",
            "Paid Withdrawals",
            "Reserved Withdrawals"
        ],
        "values": [
            float(total_student_coins_rwf),
            float(total_lesson_rewards),
            float(total_withdrawn),
            float(reserved_withdrawals)
        ]
    }

    # =====================================================
    # RENDER ADMIN DASHBOARD
    # =====================================================

    return render_template(
        "admin/dashboard.html",

        # General statistics
        total_students=total_students,
        total_teachers=total_teachers,
        total_courses=total_courses,
        total_lessons=total_lessons,

        # Subscription statistics
        pending_count=pending_count,
        approved_count=approved_count,
        rejected_count=rejected_count,

        # Subscription revenue - separate accounting
        total_verified_revenue=total_verified_revenue,

        # Withdrawal statistics
        total_withdrawn=total_withdrawn,
        reserved_withdrawals=reserved_withdrawals,

        # Student wallet balance
        available_balance=available_balance,
        outstanding_student_rewards=outstanding_student_rewards,
        total_student_wallet_balance=total_student_wallet_balance,

        # Records
        users=users,
        courses=courses,
        pending_subscriptions=pending_subscriptions,

        # Charts
        subscription_chart=subscription_chart,
        grade_chart=grade_chart,
        learning_finance_chart=learning_finance_chart,

        # Coin statistics
        total_coins=total_coins,
        total_coins_earned=total_coins_earned,
        students_with_coins=students_with_coins,

        # Coin conversion
        coin_to_rwf_rate=COIN_TO_RWF_RATE,
        total_student_coins_rwf=total_student_coins_rwf,
        total_coins_earned_rwf=total_coins_earned_rwf,

        # Reward management
        reward_requests=reward_requests,
        pending_reward_count=pending_reward_count,
        approved_reward_count=approved_reward_count,
        rejected_reward_count=rejected_reward_count,

        # Lesson completion rewards
        total_lesson_rewards=total_lesson_rewards,
        total_rewarded_lessons=total_rewarded_lessons,
        student_reward_rows=student_reward_rows,
        lesson_reward_transactions=lesson_reward_transactions,

        # Course completion
        course_completions=course_completions,
        total_completed_courses=total_completed_courses,

        # Automatic enrollment
        total_automatic_enrollments=total_automatic_enrollments,
        total_active_enrollments=total_active_enrollments
    )


# =========================================================
# ASSESSMENT MANAGEMENT DASHBOARD
# ADMIN ACCESS
# =========================================================

def assessment_admin_required():
    """Allow only administrators to manage assessments."""

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)


# =========================================================
# CREATE ASSESSMENT
# =========================================================

@app.route("/admin/assessments/create", methods=["GET", "POST"])
@login_required
def assessment_create():

    assessment_admin_required()

    if request.method == "POST":

        lesson_id = request.form.get("lesson_id", type=int)
        title = request.form.get("title", "").strip()

        if not lesson_id:
            flash("Please select a lesson.", "danger")
            return redirect(url_for("assessment_create"))

        lesson = Lesson.query.get_or_404(lesson_id)

        # One assessment is allowed per lesson.
        existing = LessonQuiz.query.filter_by(
            lesson_id=lesson.id
        ).first()

        if existing:
            flash(
                "This lesson already has an assessment. "
                "You can manage the existing assessment.",
                "warning"
            )
            return redirect(
                url_for(
                    "assessment_manage",
                    quiz_id=existing.id
                )
            )

        if not title:
            title = f"Assessment - {lesson.title}"

        try:
            quiz = LessonQuiz(
                lesson_id=lesson.id,
                title=title
            )

            db.session.add(quiz)
            db.session.commit()

            flash("Assessment created successfully.", "success")

            return redirect(
                url_for(
                    "assessment_manage",
                    quiz_id=quiz.id
                )
            )

        except Exception:
            db.session.rollback()
            app.logger.exception("Assessment creation failed.")
            flash("Unable to create the assessment.", "danger")

    courses = Course.query.order_by(Course.title.asc()).all()

    lessons = Lesson.query.order_by(
        Lesson.course_id.asc(),
        Lesson.order_number.asc()
    ).all()

    return render_template(
        "admin/assessment_create.html",
        courses=courses,
        lessons=lessons
    )


# =========================================================
# MANAGE ASSESSMENT
# =========================================================

@app.route("/admin/assessments/<int:quiz_id>", methods=["GET"])
@login_required
def assessment_manage(quiz_id):

    assessment_admin_required()

    quiz = LessonQuiz.query.get_or_404(quiz_id)

    lesson = Lesson.query.get_or_404(quiz.lesson_id)

    course = Course.query.get_or_404(lesson.course_id)

    questions = QuizQuestion.query.filter_by(
        quiz_id=quiz.id
    ).order_by(
        QuizQuestion.id.asc()
    ).all()

    question_count = len(questions)

    attempt_count = QuizAttempt.query.filter_by(
        quiz_id=quiz.id
    ).count()

    passed_attempts = QuizAttempt.query.filter_by(
        quiz_id=quiz.id,
        passed=True
    ).count()

    failed_attempts = QuizAttempt.query.filter_by(
        quiz_id=quiz.id,
        passed=False
    ).count()

    assessment_ready = question_count >= 10

    return render_template(
        "admin/assessment_manage.html",

        quiz=quiz,
        lesson=lesson,
        course=course,

        questions=questions,
        question_count=question_count,

        attempt_count=attempt_count,
        passed_attempts=passed_attempts,
        failed_attempts=failed_attempts,

        assessment_ready=assessment_ready
    )


# =========================================================
# EDIT ASSESSMENT TITLE
# =========================================================

@app.route(
    "/admin/assessments/<int:quiz_id>/edit",
    methods=["GET", "POST"]
)
@login_required
def assessment_edit(quiz_id):

    assessment_admin_required()

    quiz = LessonQuiz.query.get_or_404(quiz_id)

    lesson = Lesson.query.get_or_404(quiz.lesson_id)

    if request.method == "POST":

        title = request.form.get("title", "").strip()

        if not title:
            flash("Assessment title is required.", "danger")

        else:
            try:
                quiz.title = title

                db.session.commit()

                flash(
                    "Assessment updated successfully.",
                    "success"
                )

                return redirect(
                    url_for(
                        "assessment_manage",
                        quiz_id=quiz.id
                    )
                )

            except Exception:
                db.session.rollback()
                app.logger.exception("Assessment update failed.")
                flash("Unable to update assessment.", "danger")

    return render_template(
        "admin/assessment_edit.html",
        quiz=quiz,
        lesson=lesson
    )


# =========================================================
# ADD QUESTION
# =========================================================

@app.route(
    "/admin/assessments/<int:quiz_id>/questions/add",
    methods=["GET", "POST"]
)
@login_required
def assessment_question_add(quiz_id):

    assessment_admin_required()

    quiz = LessonQuiz.query.get_or_404(quiz_id)

    # ---------------------------------------------------------
    # PREVENT QUESTION CHANGES AFTER STUDENT ATTEMPTS
    # ---------------------------------------------------------

    existing_attempts = QuizAttempt.query.filter_by(
        quiz_id=quiz.id
    ).count()

    if existing_attempts > 0:
        flash(
            "Questions cannot be changed after students have "
            "attempted this assessment.",
            "warning"
        )
        return redirect(
            url_for("assessment_manage", quiz_id=quiz.id)
        )

    # ---------------------------------------------------------
    # HELPER: RENDER QUESTION FORM
    # ---------------------------------------------------------

    def render_question_form(**extra):

        context = {
            "quiz": quiz,
            "question": None,
            "page_title": "Add Assessment Question",
            "import_preview": None,
            "questions_json": "",
            "docx_errors": []
        }

        context.update(extra)

        return render_template(
            "admin/assessment_question_form.html",
            **context
        )

    # ---------------------------------------------------------
    # HELPER: EXTRACT QUESTIONS FROM WORD DOCUMENT
    # ---------------------------------------------------------

    def extract_questions_from_word(file_stream):

        document = WordDocument(file_stream)

        paragraphs = [
            paragraph.text.strip()
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        # Also read text from Word tables.
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        text_value = paragraph.text.strip()

                        if text_value:
                            paragraphs.append(text_value)

        questions = []
        current = None
        current_section = None

        question_pattern = re.compile(
            r"^(?:question\s*)?(\d+)\s*[.):\-]\s*(.*)$",
            re.IGNORECASE
        )

        option_pattern = re.compile(
            r"^([A-D])\s*[.):\-]\s*(.*)$",
            re.IGNORECASE
        )

        answer_pattern = re.compile(
            r"^(?:correct\s+answer|correct\s+option|answer|ans)"
            r"\s*[:\-]\s*([A-D])\b",
            re.IGNORECASE
        )

        explanation_pattern = re.compile(
            r"^(?:explanation|reason)\s*[:\-]\s*(.*)$",
            re.IGNORECASE
        )

        def save_current_question():

            if current is not None:
                current["question"] = (
                    current["question"].strip()
                )

                for letter in ("A", "B", "C", "D"):
                    current["options"][letter] = (
                        current["options"][letter].strip()
                    )

                current["explanation"] = (
                    current["explanation"].strip()
                )

                questions.append(current.copy())

        for line in paragraphs:

            line = line.strip()

            if not line:
                continue

            # A new numbered question.
            question_match = question_pattern.match(line)

            if question_match:

                save_current_question()

                current = {
                    "question": question_match.group(2).strip(),
                    "options": {
                        "A": "",
                        "B": "",
                        "C": "",
                        "D": ""
                    },
                    "correct_option": "",
                    "explanation": ""
                }

                current_section = "question"
                continue

            if current is None:
                continue

            # Detect answer.
            answer_match = answer_pattern.match(line)

            if answer_match:

                current["correct_option"] = (
                    answer_match.group(1).upper()
                )

                current_section = "answer"
                continue

            # Detect explanation.
            explanation_match = explanation_pattern.match(line)

            if explanation_match:

                current["explanation"] = (
                    explanation_match.group(1).strip()
                )

                current_section = "explanation"
                continue

            # Detect options A, B, C and D.
            option_match = option_pattern.match(line)

            if option_match:

                letter = option_match.group(1).upper()

                current["options"][letter] = (
                    option_match.group(2).strip()
                )

                current_section = letter
                continue

            # Handle continuation lines.
            if current_section == "question":

                current["question"] += " " + line

            elif current_section in ("A", "B", "C", "D"):

                current["options"][current_section] += (
                    " " + line
                )

            elif current_section == "explanation":

                current["explanation"] += " " + line

        save_current_question()

        return questions

    # ---------------------------------------------------------
    # HELPER: VALIDATE IMPORTED QUESTIONS
    # ---------------------------------------------------------

    def validate_imported_questions(raw_questions):

        validated = []
        errors = []

        if not isinstance(raw_questions, list):
            return [], ["Invalid question document."]

        if not raw_questions:
            return [], ["No questions were found in the document."]

        if len(raw_questions) > 500:
            return [], [
                "A maximum of 500 questions can be imported at once."
            ]

        for index, item in enumerate(raw_questions, start=1):

            if not isinstance(item, dict):
                errors.append(
                    f"Question {index}: Invalid question format."
                )
                continue

            question_text = str(
                item.get("question", "")
            ).strip()

            options = item.get("options", {})

            correct_option = str(
                item.get("correct_option", "")
            ).strip().upper()

            explanation = str(
                item.get("explanation", "")
            ).strip()

            if not question_text:
                errors.append(
                    f"Question {index}: Missing question text."
                )
                continue

            if not isinstance(options, dict):
                errors.append(
                    f"Question {index}: Invalid answer options."
                )
                continue

            option_values = {}

            for letter in ("A", "B", "C", "D"):

                value = str(
                    options.get(letter, "")
                ).strip()

                if not value:
                    errors.append(
                        f"Question {index}: Missing option {letter}."
                    )

                option_values[letter] = value

            if correct_option not in ("A", "B", "C", "D"):
                errors.append(
                    f"Question {index}: Missing or invalid correct answer."
                )

            if any(
                not option_values[letter]
                for letter in ("A", "B", "C", "D")
            ):
                continue

            if correct_option not in ("A", "B", "C", "D"):
                continue

            validated.append({
                "question": question_text,
                "options": option_values,
                "correct_option": correct_option,
                "explanation": explanation
            })

        if errors:
            return [], errors

        return validated, []

    # ---------------------------------------------------------
    # GET REQUEST
    # ---------------------------------------------------------

    if request.method == "GET":
        return render_question_form()

    # ---------------------------------------------------------
    # POST: IMPORT QUESTIONS FROM WORD DOCUMENT
    # ---------------------------------------------------------

    action = request.form.get("action", "manual").strip()

    if action == "upload_docx":

        word_file = request.files.get("word_file")

        if not word_file or not word_file.filename:

            flash(
                "Please select a Word document.",
                "danger"
            )

            return render_question_form()

        if not word_file.filename.lower().endswith(".docx"):

            flash(
                "Only Microsoft Word .docx files are supported.",
                "danger"
            )

            return render_question_form()

        try:

            file_data = word_file.read()

            if not file_data:
                flash(
                    "The uploaded document is empty.",
                    "danger"
                )
                return render_question_form()

            extracted_questions = extract_questions_from_word(
                BytesIO(file_data)
            )

            validated_questions, errors = (
                validate_imported_questions(
                    extracted_questions
                )
            )

            if errors:

                return render_question_form(
                    docx_errors=errors,
                    import_preview=extracted_questions
                )

            return render_question_form(
                import_preview=validated_questions,
                questions_json=json.dumps(
                    validated_questions,
                    ensure_ascii=False
                )
            )

        except Exception:

            app.logger.exception(
                "Word assessment import preview failed."
            )

            flash(
                "Unable to read this Word document. "
                "Please check that it is a valid .docx file.",
                "danger"
            )

            return render_question_form()

    # ---------------------------------------------------------
    # POST: CONFIRM WORD DOCUMENT IMPORT
    # ---------------------------------------------------------

    if action == "import_docx":

        questions_json = request.form.get(
            "questions_json",
            ""
        )

        try:

            raw_questions = json.loads(questions_json)

            validated_questions, errors = (
                validate_imported_questions(raw_questions)
            )

            if errors:

                return render_question_form(
                    docx_errors=errors
                )

            for item in validated_questions:

                question = QuizQuestion(
                    quiz_id=quiz.id,
                    question_text=item["question"],
                    option_a=item["options"]["A"],
                    option_b=item["options"]["B"],
                    option_c=item["options"]["C"],
                    option_d=item["options"]["D"],
                    correct_option=item["correct_option"],
                    explanation=item["explanation"]
                )

                db.session.add(question)

            db.session.commit()

            flash(
                f"Successfully imported "
                f"{len(validated_questions)} questions.",
                "success"
            )

            return redirect(
                url_for(
                    "assessment_manage",
                    quiz_id=quiz.id
                )
            )

        except Exception:

            db.session.rollback()

            app.logger.exception(
                "Word assessment question import failed."
            )

            flash(
                "Unable to import questions. "
                "No questions were saved.",
                "danger"
            )

            return render_question_form()

    # ---------------------------------------------------------
    # POST: EXISTING MANUAL QUESTION ENTRY
    # ---------------------------------------------------------

    question_text = request.form.get(
        "question_text", ""
    ).strip()

    option_a = request.form.get(
        "option_a", ""
    ).strip()

    option_b = request.form.get(
        "option_b", ""
    ).strip()

    option_c = request.form.get(
        "option_c", ""
    ).strip()

    option_d = request.form.get(
        "option_d", ""
    ).strip()

    correct_option = request.form.get(
        "correct_option", ""
    ).strip().upper()

    explanation = request.form.get(
        "explanation", ""
    ).strip()

    if not question_text:

        flash(
            "Enter the question text.",
            "danger"
        )

    elif not all([
        option_a,
        option_b,
        option_c,
        option_d
    ]):

        flash(
            "Please provide all four answer options.",
            "danger"
        )

    elif correct_option not in ("A", "B", "C", "D"):

        flash(
            "Select the correct answer.",
            "danger"
        )

    else:

        try:

            question = QuizQuestion(
                quiz_id=quiz.id,
                question_text=question_text,
                option_a=option_a,
                option_b=option_b,
                option_c=option_c,
                option_d=option_d,
                correct_option=correct_option,
                explanation=explanation
            )

            db.session.add(question)
            db.session.commit()

            flash(
                "Question added successfully.",
                "success"
            )

            return redirect(
                url_for(
                    "assessment_manage",
                    quiz_id=quiz.id
                )
            )

        except Exception:

            db.session.rollback()

            app.logger.exception(
                "Adding question failed."
            )

            flash(
                "Unable to add question.",
                "danger"
            )

    return render_question_form()

# =========================================================
# EDIT QUESTION
# =========================================================
# ============================================================
# EDIT ASSESSMENT ATTEMPT RESULT
# ============================================================


@app.route(
    "/admin/assessment-attempts/<int:attempt_id>/edit",
    methods=["GET", "POST"]
)
@login_required
def assessment_attempt_edit(attempt_id):

    # -------------------------------------------------
    # ACCESS CONTROL
    # Only administrators can edit assessment results.
    # -------------------------------------------------
    assessment_admin_required()

    # -------------------------------------------------
    # GET ATTEMPT AND ASSOCIATED ASSESSMENT
    # -------------------------------------------------
    attempt = QuizAttempt.query.get_or_404(attempt_id)

    quiz = LessonQuiz.query.get_or_404(attempt.quiz_id)

    # -------------------------------------------------
    # PROCESS RESULT UPDATE
    # -------------------------------------------------
    if request.method == "POST":

        try:
            correct_answers = int(
                request.form.get("correct_answers", "")
            )

        except (TypeError, ValueError):

            flash(
                "Please enter a valid number of correct answers.",
                "danger"
            )

            return redirect(
                url_for(
                    "assessment_attempt_edit",
                    attempt_id=attempt.id
                )
            )

        # Get the original question total.
        total_questions = int(attempt.total_questions or 0)

        # Validate question total.
        if total_questions <= 0:

            flash(
                "This assessment has an invalid question total.",
                "danger"
            )

            return redirect(
                url_for(
                    "assessment_attempt_detail",
                    attempt_id=attempt.id
                )
            )

        # Validate correct answers.
        if not 0 <= correct_answers <= total_questions:

            flash(
                f"Correct answers must be between 0 and {total_questions}.",
                "danger"
            )

            return redirect(
                url_for(
                    "assessment_attempt_edit",
                    attempt_id=attempt.id
                )
            )

        # -------------------------------------------------
        # UPDATE ASSESSMENT RESULT
        # -------------------------------------------------
        try:

            # Preserve the existing assessment pass-mark rule.
            passed = correct_answers >= QUIZ_PASS_MARK

            attempt.correct_answers = correct_answers
            attempt.score = correct_answers
            attempt.passed = passed

            db.session.commit()

            flash(
                "Assessment attempt result updated successfully.",
                "success"
            )

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Failed to update assessment attempt %s",
                attempt.id
            )

            flash(
                "Unable to update the assessment result. Please try again.",
                "danger"
            )

        return redirect(
            url_for(
                "assessment_attempt_detail",
                attempt_id=attempt.id
            )
        )

    # -------------------------------------------------
    # DISPLAY EDIT PAGE
    # Pass BOTH attempt and quiz to the template.
    # -------------------------------------------------
    return render_template(
        "admin/assessment_attempt_edit.html",
        attempt=attempt,
        quiz=quiz
    )


# ============================================================
# RESET STUDENT ASSESSMENT ATTEMPT ALLOWANCE
# ============================================================

@app.route(
    "/admin/assessment-attempts/<int:attempt_id>/reset-allowance",
    methods=["POST"]
)
@login_required
def assessment_attempt_reset_allowance(attempt_id):

    assessment_admin_required()

    attempt = QuizAttempt.query.get_or_404(
        attempt_id
    )

    quiz = LessonQuiz.query.get_or_404(
        attempt.quiz_id
    )

    reason = request.form.get(
        "reason",
        ""
    ).strip()

    if len(reason) < 5:
        flash(
            "Please provide a reason of at least 5 characters.",
            "danger"
        )

        return redirect(
            url_for(
                "assessment_attempt_detail",
                attempt_id=attempt.id
            )
        )

    # ---------------------------------------------
    # DO NOT RESET A STUDENT WHO HAS PASSED
    # ---------------------------------------------

    already_passed = (
        QuizAttempt.query
        .filter_by(
            user_id=attempt.user_id,
            quiz_id=quiz.id,
            passed=True
        )
        .first()
        is not None
    )

    if already_passed:
        flash(
            "This student has already passed this assessment. "
            "The attempt allowance cannot be reset.",
            "warning"
        )

        return redirect(
            url_for(
                "assessment_attempt_detail",
                attempt_id=attempt.id
            )
        )

    # ---------------------------------------------
    # RECORD THE LATEST EXISTING ATTEMPT ID
    # ---------------------------------------------

    last_attempt_id = (
        db.session.query(
            func.max(QuizAttempt.id)
        )
        .filter_by(
            user_id=attempt.user_id,
            quiz_id=quiz.id
        )
        .scalar()
        or 0
    )

    # ---------------------------------------------
    # SAVE RESET HISTORY
    # ---------------------------------------------

    reset_record = QuizAttemptReset(
        user_id=attempt.user_id,
        quiz_id=quiz.id,
        last_attempt_id=last_attempt_id,
        reason=reason,
        reset_by=current_user.id
    )

    try:
        db.session.add(reset_record)
        db.session.commit()

        flash(
            f"Attempt allowance restored for {attempt.student.full_name}. "
            "Previous assessment records have been preserved.",
            "success"
        )

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Failed to reset allowance for attempt %s",
            attempt.id
        )

        flash(
            "The attempt allowance could not be reset.",
            "danger"
        )

    return redirect(
        url_for(
            "assessment_attempt_detail",
            attempt_id=attempt.id
        )
    )
@app.route(
    "/admin/assessments/questions/<int:question_id>/edit",
    methods=["GET", "POST"]
)
@login_required
def assessment_question_edit(question_id):

    assessment_admin_required()

    question = QuizQuestion.query.get_or_404(question_id)

    quiz = LessonQuiz.query.get_or_404(question.quiz_id)

    existing_attempts = QuizAttempt.query.filter_by(
        quiz_id=quiz.id
    ).count()

    if existing_attempts > 0:
        flash(
            "Questions cannot be edited after students have "
            "attempted this assessment.",
            "warning"
        )
        return redirect(
            url_for("assessment_manage", quiz_id=quiz.id)
        )

    if request.method == "POST":

        question_text = request.form.get(
            "question_text", ""
        ).strip()

        option_a = request.form.get("option_a", "").strip()
        option_b = request.form.get("option_b", "").strip()
        option_c = request.form.get("option_c", "").strip()
        option_d = request.form.get("option_d", "").strip()

        correct_option = request.form.get(
            "correct_option", ""
        ).strip().upper()

        explanation = request.form.get(
            "explanation", ""
        ).strip()

        if not question_text:
            flash("Enter the question text.", "danger")

        elif not all([option_a, option_b, option_c, option_d]):
            flash("Please provide all four answer options.", "danger")

        elif correct_option not in ("A", "B", "C", "D"):
            flash("Select the correct answer.", "danger")

        else:
            try:
                question.question_text = question_text
                question.option_a = option_a
                question.option_b = option_b
                question.option_c = option_c
                question.option_d = option_d
                question.correct_option = correct_option
                question.explanation = explanation

                db.session.commit()

                flash("Question updated successfully.", "success")

                return redirect(
                    url_for(
                        "assessment_manage",
                        quiz_id=quiz.id
                    )
                )

            except Exception:
                db.session.rollback()
                app.logger.exception("Question update failed.")
                flash("Unable to update question.", "danger")

    return render_template(
        "admin/assessment_question_form.html",
        quiz=quiz,
        question=question,
        page_title="Edit Assessment Question"
    )


# =========================================================
# DELETE QUESTION
# =========================================================

@app.route(
    "/admin/assessments/questions/<int:question_id>/delete",
    methods=["POST"]
)
@login_required
def assessment_question_delete(question_id):

    assessment_admin_required()

    question = QuizQuestion.query.get_or_404(question_id)

    quiz = LessonQuiz.query.get_or_404(question.quiz_id)

    existing_attempts = QuizAttempt.query.filter_by(
        quiz_id=quiz.id
    ).count()

    if existing_attempts > 0:
        flash(
            "You cannot delete questions after students "
            "have attempted this assessment.",
            "warning"
        )

        return redirect(
            url_for("assessment_manage", quiz_id=quiz.id)
        )

    try:
        db.session.delete(question)
        db.session.commit()

        flash("Question deleted successfully.", "success")

    except Exception:
        db.session.rollback()
        app.logger.exception("Question deletion failed.")
        flash("Unable to delete question.", "danger")

    return redirect(
        url_for("assessment_manage", quiz_id=quiz.id)
    )


# =========================================================
# DELETE ASSESSMENT
# =========================================================

@app.route(
    "/admin/assessments/<int:quiz_id>/delete",
    methods=["POST"]
)
@login_required
def assessment_delete(quiz_id):

    assessment_admin_required()

    quiz = LessonQuiz.query.get_or_404(quiz_id)

    existing_attempts = QuizAttempt.query.filter_by(
        quiz_id=quiz.id
    ).count()

    if existing_attempts > 0:
        flash(
            "This assessment cannot be deleted because "
            "students have already attempted it.",
            "warning"
        )

        return redirect(
            url_for("assessment_manage", quiz_id=quiz.id)
        )

    try:
        db.session.delete(quiz)
        db.session.commit()

        flash("Assessment deleted successfully.", "success")

    except Exception:
        db.session.rollback()
        app.logger.exception("Assessment deletion failed.")
        flash("Unable to delete assessment.", "danger")

        return redirect(
            url_for("assessment_manage", quiz_id=quiz.id)
        )

    return redirect(url_for("assessment_dashboard"))


@app.route("/admin/assessments", methods=["GET"], endpoint="assessment_dashboard")
@login_required
def assessment_dashboard():

    # =====================================================
    # 1. ADMINISTRATOR ACCESS CONTROL
    # =====================================================
    role = (getattr(current_user, "role", "") or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    try:
        # =================================================
        # 2. GENERAL PLATFORM STATISTICS
        # =================================================
        total_courses = Course.query.count()
        total_lessons = Lesson.query.count()
        total_assessments = LessonQuiz.query.count()
        total_questions = QuizQuestion.query.count()

        total_attempts = QuizAttempt.query.count()

        passed_attempts = QuizAttempt.query.filter_by(
            passed=True
        ).count()

        failed_attempts = QuizAttempt.query.filter_by(
            passed=False
        ).count()

        # =================================================
        # 3. ASSESSMENT READINESS
        # An assessment is ready when it has at least
        # 10 questions.
        # =================================================
        ready_assessments = (
            db.session.query(LessonQuiz.id)
            .outerjoin(
                QuizQuestion,
                QuizQuestion.quiz_id == LessonQuiz.id
            )
            .group_by(LessonQuiz.id)
            .having(
                db.func.count(QuizQuestion.id) >= 10
            )
            .count()
        )

        incomplete_assessments = max(
            total_assessments - ready_assessments,
            0
        )

        # =================================================
        # 4. LESSONS WITHOUT ASSESSMENTS
        # =================================================
        lessons_without_assessments = (
            Lesson.query
            .outerjoin(
                LessonQuiz,
                LessonQuiz.lesson_id == Lesson.id
            )
            .filter(
                LessonQuiz.id.is_(None)
            )
            .count()
        )

        # =================================================
        # 5. ASSESSMENT LIST WITH QUESTION COUNTS
        # =================================================
        assessment_rows = (
            db.session.query(
                LessonQuiz,
                Lesson,
                Course,
                db.func.count(
                    QuizQuestion.id
                ).label("question_count")
            )
            .join(
                Lesson,
                Lesson.id == LessonQuiz.lesson_id
            )
            .join(
                Course,
                Course.id == Lesson.course_id
            )
            .outerjoin(
                QuizQuestion,
                QuizQuestion.quiz_id == LessonQuiz.id
            )
            .group_by(
                LessonQuiz.id,
                Lesson.id,
                Course.id
            )
            .order_by(
                Course.title.asc(),
                Lesson.order_number.asc()
            )
            .all()
        )

        # =================================================
        # 6. COURSE AND LESSON FILTERS
        # =================================================
        courses = (
            Course.query
            .order_by(Course.title.asc())
            .all()
        )

        lessons = (
            Lesson.query
            .order_by(
                Lesson.course_id.asc(),
                Lesson.order_number.asc()
            )
            .all()
        )

        # =================================================
        # 7. RECENT ASSESSMENT ATTEMPTS
        # =================================================
        recent_attempts = (
            QuizAttempt.query
            .order_by(
                QuizAttempt.created_at.desc()
            )
            .limit(20)
            .all()
        )

        # =================================================
        # 8. RENDER DASHBOARD
        # Preserve all existing template variables.
        # =================================================
        return render_template(
            "admin/assessment_dashboard.html",

            total_courses=total_courses,
            total_lessons=total_lessons,

            total_assessments=total_assessments,
            total_questions=total_questions,

            total_attempts=total_attempts,
            passed_attempts=passed_attempts,
            failed_attempts=failed_attempts,

            ready_assessments=ready_assessments,
            incomplete_assessments=incomplete_assessments,

            lessons_without_assessments=lessons_without_assessments,

            assessment_rows=assessment_rows,
            courses=courses,
            lessons=lessons,

            recent_attempts=recent_attempts
        )

    except Exception:
        app.logger.exception(
            "Error loading the administrator assessment dashboard."
        )
        abort(500)

    
@app.route("/admin/reward-management", methods=["GET"])
@login_required
def admin_reward_management():

    if get_user_role() not in ["admin", "administrator"]:
        abort(403)

    # Retrieve lesson-completion reward transactions.
    lesson_rewards = (
        CoinTransaction.query
        .filter(
            CoinTransaction.description.ilike("%lesson%")
        )
        .all()
    )

    # Calculate total rewards
    total_rewards = sum(
        transaction.amount or 0
        for transaction in lesson_rewards
    )

    # Count rewarded lesson transactions
    completed_lessons_rewarded = len(lesson_rewards)

    # Group rewards by student
    student_reward_history = (
        db.session.query(
            User.full_name.label("student_name"),
            db.func.count(CoinTransaction.id).label("lessons"),
            db.func.coalesce(
                db.func.sum(CoinTransaction.amount), 0
            ).label("earned")
        )
        .join(
            CoinTransaction,
            User.id == CoinTransaction.user_id
        )
        .filter(
            db.func.lower(User.role) == "student",
            CoinTransaction.description.ilike("%lesson%")
        )
        .group_by(
            User.id,
            User.full_name
        )
        .order_by(
            db.func.sum(CoinTransaction.amount).desc()
        )
        .all()
    )

    return render_template(
        "admin/reward_management.html",
        total_rewards=total_rewards,
        completed_lessons_rewarded=completed_lessons_rewarded,
        student_reward_history=student_reward_history
    )


@app.route("/admin/withdrawals/create", methods=["POST"])
@login_required
def admin_create_withdrawal():

    # 1. Administrator authorization
    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    # 2. Read submitted data
    amount = request.form.get("amount", type=float)
    method = request.form.get("method", "").strip()
    note = request.form.get("note", "").strip()

    allowed_methods = [
        "Bank transfer",
        "Mobile Money"
    ]

    # 3. Validate amount
    if (
        amount is None
        or not math.isfinite(amount)
        or amount <= 0
    ):
        flash("Enter a valid withdrawal amount.", "danger")
        return redirect(
            url_for("admin_withdrawals") + "#revenue-management"
        )

    # Platform withdrawals are whole RWF amounts.
    if not amount.is_integer():
        flash("Enter a whole RWF amount.", "danger")
        return redirect(
            url_for("admin_withdrawals") + "#revenue-management"
        )

    amount = int(amount)

    # 4. Validate payment method
    if method not in allowed_methods:
        flash("Select a valid withdrawal method.", "danger")
        return redirect(
            url_for("admin_withdrawals") + "#revenue-management"
        )

    try:
        # 5. Lock financial records during balance validation
        # This helps prevent concurrent withdrawals from exceeding
        # the available balance on databases supporting row locks.
        db.session.query(Subscription.id).with_for_update().all()
        db.session.query(Withdrawal.id).with_for_update().all()

        financial = get_platform_financial_summary()

        available_balance = float(
            financial.get("available_balance", 0)
        )

        if (
            not math.isfinite(available_balance)
            or available_balance < 0
            or amount > available_balance
        ):
            db.session.rollback()

            flash(
                "Insufficient available platform revenue "
                "for this withdrawal.",
                "danger"
            )

            return redirect(
                url_for("admin_withdrawals") + "#revenue-management"
            )

        # 6. Create withdrawal record
        withdrawal = Withdrawal(
            amount=amount,
            method=method,
            note=note,
            status="pending",
            requested_by_id=current_user.id
        )

        db.session.add(withdrawal)
        db.session.commit()

        flash(
            "Withdrawal record created successfully. "
            "Status: Pending administrator processing.",
            "success"
        )

    except Exception:
        db.session.rollback()

        app.logger.exception(
            "Platform withdrawal creation failed"
        )

        flash(
            "Could not create the withdrawal record. "
            "Please check the application logs.",
            "danger"
        )

    return redirect(
        url_for("admin_withdrawals") + "#revenue-management"
    )


# =====================================================
# STUDENT CERTIFICATE CHECK AND CREATION
# =====================================================

def check_student_certificate(student_id):

    required_lessons = 10

    # Count distinct completed lessons across all courses.
    completed_count = (
        db.session.query(
            db.func.count(
                db.distinct(Progress.lesson_id)
            )
        )
        .filter(
            Progress.user_id == student_id,
            Progress.completed.is_(True)
        )
        .scalar()
    ) or 0

    # Certificate requires at least 10 completed lessons.
    if completed_count < required_lessons:
        return None

    # Check whether the student already has a certificate.
    certificate = Certificate.query.filter_by(
        student_id=student_id
    ).first()

    if certificate:
        certificate.completed_lessons = completed_count

        try:
            db.session.commit()
            return certificate

        except Exception:
            db.session.rollback()
            current_app.logger.exception(
                "Certificate update failed for student %s.",
                student_id
            )
            raise

    # Find a valid course associated with a completed lesson.
    course_id = (
        db.session.query(Lesson.course_id)
        .join(
            Progress,
            Progress.lesson_id == Lesson.id
        )
        .filter(
            Progress.user_id == student_id,
            Progress.completed.is_(True),
            Lesson.course_id.isnot(None)
        )
        .order_by(
            Progress.completed_at.desc(),
            Lesson.id.desc()
        )
        .limit(1)
        .scalar()
    )

    # Fallback to an existing course.
    if course_id is None:
        course = Course.query.order_by(
            Course.id.asc()
        ).first()

        if course:
            course_id = course.id

    if course_id is None:
        current_app.logger.error(
            "Cannot issue certificate: no valid course found for student %s.",
            student_id
        )
        return None

    # Create certificate.
    certificate = Certificate(
        student_id=student_id,
        course_id=course_id,
        completed_lessons=completed_count,
        certificate_number=(
            f"SLR-{datetime.utcnow():%Y%m%d}-"
            f"{uuid4().hex[:8].upper()}"
        ),
        issued_at=datetime.utcnow()
    )

    try:
        db.session.add(certificate)
        db.session.commit()

        return certificate

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Certificate creation failed for student %s.",
            student_id
        )
        raise




@app.route("/admin/withdrawals", methods=["GET"])
@login_required
def admin_withdrawals():

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    try:
        # =================================================
        # 1. PLATFORM FINANCIAL SUMMARY
        # =================================================

        financial = get_platform_financial_summary()

        total_revenue = financial.get("total_verified_revenue", 0)
        total_withdrawn = financial.get("total_withdrawn", 0)
        reserved_withdrawals = financial.get("reserved_withdrawals", 0)
        available_balance = financial.get("available_balance", 0)

        # =================================================
        # 2. PLATFORM WITHDRAWAL STATISTICS
        # =================================================

        pending_count = Withdrawal.query.filter(
            func.lower(Withdrawal.status) == "pending"
        ).count()

        processing_count = Withdrawal.query.filter(
            func.lower(Withdrawal.status) == "processing"
        ).count()

        paid_count = Withdrawal.query.filter(
            func.lower(Withdrawal.status) == "paid"
        ).count()

        rejected_count = Withdrawal.query.filter(
            func.lower(Withdrawal.status) == "rejected"
        ).count()

        total_requests = Withdrawal.query.count()

        total_requested = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            ).scalar()
        ) or 0

        pending_amount = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            )
            .filter(func.lower(Withdrawal.status) == "pending")
            .scalar()
        ) or 0

        processing_amount = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            )
            .filter(func.lower(Withdrawal.status) == "processing")
            .scalar()
        ) or 0

        paid_amount = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            )
            .filter(func.lower(Withdrawal.status) == "paid")
            .scalar()
        ) or 0

        rejected_amount = (
            db.session.query(
                func.coalesce(func.sum(Withdrawal.amount), 0)
            )
            .filter(func.lower(Withdrawal.status) == "rejected")
            .scalar()
        ) or 0

        # =================================================
        # 3. PLATFORM WITHDRAWAL FILTER AND PAGINATION
        # =================================================

        selected_status = (
            request.args.get("status", "all").strip().lower()
        )

        valid_statuses = [
            "all", "pending", "processing", "paid", "rejected"
        ]

        if selected_status not in valid_statuses:
            selected_status = "all"

        withdrawal_query = Withdrawal.query

        if selected_status != "all":
            withdrawal_query = withdrawal_query.filter(
                func.lower(Withdrawal.status) == selected_status
            )

        page = max(request.args.get("page", 1, type=int) or 1, 1)

        pagination = (
            withdrawal_query
            .order_by(
                Withdrawal.created_at.desc(),
                Withdrawal.id.desc()
            )
            .paginate(
                page=page,
                per_page=20,
                error_out=False
            )
        )

        withdrawals = pagination.items

        # =================================================
        # 4. STUDENT WITHDRAWAL STATISTICS
        # =================================================

        student_pending_count = StudentWithdrawal.query.filter(
            func.lower(StudentWithdrawal.status) == "pending"
        ).count()

        student_processing_count = StudentWithdrawal.query.filter(
            func.lower(StudentWithdrawal.status) == "processing"
        ).count()

        student_paid_count = StudentWithdrawal.query.filter(
            func.lower(StudentWithdrawal.status) == "paid"
        ).count()

        student_rejected_count = StudentWithdrawal.query.filter(
            func.lower(StudentWithdrawal.status) == "rejected"
        ).count()

        student_total_requests = StudentWithdrawal.query.count()

        student_pending_amount = (
            db.session.query(
                func.coalesce(func.sum(StudentWithdrawal.amount), 0)
            )
            .filter(
                func.lower(StudentWithdrawal.status) == "pending"
            )
            .scalar()
        ) or 0

        student_processing_amount = (
            db.session.query(
                func.coalesce(func.sum(StudentWithdrawal.amount), 0)
            )
            .filter(
                func.lower(StudentWithdrawal.status) == "processing"
            )
            .scalar()
        ) or 0

        student_paid_amount = (
            db.session.query(
                func.coalesce(func.sum(StudentWithdrawal.amount), 0)
            )
            .filter(
                func.lower(StudentWithdrawal.status) == "paid"
            )
            .scalar()
        ) or 0

        student_rejected_amount = (
            db.session.query(
                func.coalesce(func.sum(StudentWithdrawal.amount), 0)
            )
            .filter(
                func.lower(StudentWithdrawal.status) == "rejected"
            )
            .scalar()
        ) or 0

        # =================================================
        # 5. STUDENT WITHDRAWAL FILTER
        # =================================================

        selected_student_status = (
            request.args.get(
                "student_status", "all"
            ).strip().lower()
        )

        if selected_student_status not in valid_statuses:
            selected_student_status = "all"

        student_query = StudentWithdrawal.query

        if selected_student_status != "all":
            student_query = student_query.filter(
                func.lower(StudentWithdrawal.status)
                == selected_student_status
            )

        # Keep student records separate from platform pagination.
        student_withdrawals = (
            student_query
            .order_by(
                StudentWithdrawal.created_at.desc(),
                StudentWithdrawal.id.desc()
            )
            .limit(100)
            .all()
        )

        # =================================================
        # 6. RENDER MANAGEMENT PAGE
        # =================================================

        return render_template(
            "admin/withdrawals.html",

            # Platform financial summary
            financial=financial,
            total_revenue=total_revenue,
            total_withdrawn=total_withdrawn,
            reserved_withdrawals=reserved_withdrawals,
            available_balance=available_balance,

            # Platform withdrawal statistics
            pending_count=pending_count,
            processing_count=processing_count,
            paid_count=paid_count,
            rejected_count=rejected_count,
            total_requests=total_requests,

            total_requested=total_requested,
            pending_amount=pending_amount,
            processing_amount=processing_amount,
            paid_amount=paid_amount,
            rejected_amount=rejected_amount,

            # Platform withdrawal records
            withdrawals=withdrawals,
            pagination=pagination,
            selected_status=selected_status,
            valid_statuses=valid_statuses,

            # Student withdrawal statistics
            student_pending_count=student_pending_count,
            student_processing_count=student_processing_count,
            student_paid_count=student_paid_count,
            student_rejected_count=student_rejected_count,
            student_total_requests=student_total_requests,

            student_pending_amount=student_pending_amount,
            student_processing_amount=student_processing_amount,
            student_paid_amount=student_paid_amount,
            student_rejected_amount=student_rejected_amount,

            # Student withdrawal records
            student_withdrawals=student_withdrawals,
            selected_student_status=selected_student_status
        )

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Admin withdrawal management page failed."
        )

        flash(
            "Unable to load withdrawal information. Please try again.",
            "danger"
        )

        return redirect(url_for("admin_dashboard"))


@app.route(
    "/admin/withdrawals/<int:withdrawal_id>/update",
    methods=["POST"]
)
@login_required
def admin_update_withdrawal(withdrawal_id):

    # 1. Administrator authorization.
    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    # 2. Find withdrawal.
    withdrawal = db.session.get(
        Withdrawal,
        withdrawal_id
    )

    if not withdrawal:
        abort(404)

    # 3. Get submitted form data.
    new_status = (
        request.form.get("status", "")
        .strip()
        .lower()
    )

    payout_reference = (
        request.form.get("payout_reference", "")
        .strip()
    )

    allowed_statuses = [
        "processing",
        "paid",
        "rejected"
    ]

    # 4. Validate status.
    if new_status not in allowed_statuses:
        flash(
            "Invalid withdrawal status.",
            "danger"
        )
        return redirect(
            url_for("admin_withdrawals")
            + "#revenue-management"
        )

    current_status = (
        withdrawal.status or ""
    ).strip().lower()

    if current_status not in ("pending", "processing"):
        flash(
            "This withdrawal has already been finalized.",
            "warning"
        )
        return redirect(
            url_for("admin_withdrawals")
            + "#revenue-management"
        )

    # 5. Require payout reference for completed payments.
    if new_status == "paid" and not payout_reference:
        flash(
            "Enter the verified payout transaction reference before marking Paid.",
            "danger"
        )
        return redirect(
            url_for("admin_withdrawals")
            + "#revenue-management"
        )

    # 6. Update withdrawal.
    try:

        withdrawal.status = new_status
        withdrawal.reviewed_by_id = current_user.id
        withdrawal.updated_at = datetime.utcnow()

        if new_status == "paid":
            withdrawal.payout_reference = payout_reference

        elif new_status == "rejected":
            withdrawal.payout_reference = None

        db.session.commit()

        flash(
            f"Withdrawal status updated to {new_status.title()}.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Withdrawal update failed for ID %s",
            withdrawal_id
        )

        flash(
            "Could not update the withdrawal. Please try again.",
            "danger"
        )

    return redirect(
        url_for("admin_withdrawals")
        + "#revenue-management"
    )


@app.route("/verify-certificate", methods=["GET", "POST"])
@app.route("/verify-certificate/<string:certificate_number>", methods=["GET"])
def verify_certificate(certificate_number=None):

    # Get certificate number from URL or search form.
    if request.method == "POST":
        certificate_number = request.form.get(
            "certificate_number", ""
        ).strip()
    else:
        certificate_number = (
            certificate_number
            or request.args.get("certificate_number", "")
        ).strip()

    certificate = None
    searched = bool(certificate_number)

    completed_lessons = 0
    required_lessons = 10
    remaining_lessons = required_lessons
    progress_percent = 0

    if certificate_number:

        certificate = Certificate.query.filter_by(
            certificate_number=certificate_number
        ).first()

        if certificate:

            # Count actual completed lessons from the database.
            # DISTINCT prevents counting the same lesson more than once.
            completed_lessons = (
                db.session.query(
                    db.func.count(
                        db.distinct(Progress.lesson_id)
                    )
                )
                .filter(
                    Progress.user_id == certificate.student_id,
                    Progress.completed.is_(True)
                )
                .scalar()
            ) or 0

            # Calculate certificate progress.
            remaining_lessons = max(
                required_lessons - completed_lessons,
                0
            )

            progress_percent = min(
                int((completed_lessons / required_lessons) * 100),
                100
            )

    return render_template(
        "verify_certificate.html",
        certificate=certificate,
        searched=searched,
        certificate_number=certificate_number,
        completed_lessons=completed_lessons,
        required_lessons=required_lessons,
        remaining_lessons=remaining_lessons,
        progress_percent=progress_percent
    )



@app.route("/admin/reset-learning-data", methods=["GET", "POST"])
@login_required
def reset_learning_data():

    # Only administrators can access this page
    if (current_user.role or "").strip().lower() != "admin":
        abort(403)

    if request.method == "POST":

        # Require explicit confirmation
        if request.form.get("confirm_reset") != "YES":
            flash(
                "Reset cancelled. Please confirm before resetting learning data.",
                "warning"
            )
            return redirect(url_for("reset_learning_data"))

        try:
            deleted_counts = {}

            # Delete learning and reward records only.
            # Preserve users, courses, lessons and subscriptions.
            models_to_clear = [
                ("Progress records", Progress),
                ("Course completions", CourseCompletion),
                ("Certificates", Certificate),
                ("Coin transactions", CoinTransaction),
                ("Quiz rewards", QuizReward),
                ("Reward requests", RewardRequest),
                ("AI tutor messages", AITutorMessage),
            ]

            for model_name, model in models_to_clear:
                deleted_counts[model_name] = model.query.delete(
                    synchronize_session=False
                )

            # Reset student coin balances
            updated_students = User.query.filter(
                db.func.lower(User.role) == "student"
            ).update(
                {User.coins: 0},
                synchronize_session=False
            )

            # Save all changes
            db.session.commit()

            total_deleted = sum(deleted_counts.values())

            flash(
                f"Learning data reset successfully! "
                f"{total_deleted} records deleted and "
                f"{updated_students} student coin balances reset to zero.",
                "success"
            )

            app.logger.info(
                "Learning data reset completed by admin ID %s. "
                "Deleted records: %s. Students updated: %s",
                current_user.id,
                deleted_counts,
                updated_students
            )

        except Exception as e:
            db.session.rollback()

            app.logger.exception("LEARNING DATA RESET FAILED")

            flash(
                f"Reset failed. Database error: {str(e)}",
                "danger"
            )

        return redirect(url_for("reset_learning_data"))

    return render_template(
        "admin/reset_learning_data.html"
    )

@app.route("/student/certificate", methods=["GET"])
@login_required
def student_certificate():

    if current_user.role != "student":
        flash(
            "This page is available to students only.",
            "warning"
        )
        return redirect(url_for("dashboard"))

    required_lessons = 10

    # Count all distinct completed lessons across every course.
    completed_lessons = (
        db.session.query(
            db.func.count(
                db.func.distinct(Progress.lesson_id)
            )
        )
        .filter(
            Progress.user_id == current_user.id,
            Progress.completed.is_(True)
        )
        .scalar()
        or 0
    )

    completed_lessons = int(completed_lessons)

    # Calculate learning progress.
    progress_percentage = min(
        round(
            (completed_lessons / required_lessons) * 100
        ),
        100
    )

    remaining_lessons = max(
        required_lessons - completed_lessons,
        0
    )

    # Check whether the student qualifies for a certificate.
    certificate = check_student_certificate(
        current_user.id
    )

    return render_template(
    "student/certificate.html",

    # Certificate information
    certificate=certificate,

    # Student identification
    student_name=current_user.full_name,
    student_email=current_user.email,

    # Learning progress across all courses
    completed_lessons=completed_lessons,
    required_lessons=required_lessons,
    progress_percentage=progress_percentage,
    remaining_lessons=remaining_lessons
)
    

@app.route("/student/certificate/download")
@login_required
def download_certificate():

    

    certificate = Certificate.query.filter_by(
        student_id=current_user.id
    ).first()

    if not certificate:
        flash("Certificate not found.", "warning")
        return redirect(url_for("student_certificate"))

    buffer = BytesIO()

    pdf = canvas.Canvas(
        buffer,
        pagesize=landscape(A4)
    )

    width, height = landscape(A4)

    pdf.setTitle("SmartLearn Rwanda Certificate")

    pdf.setFont("Helvetica-Bold", 25)
    pdf.drawCentredString(
        width / 2, height - 100,
        "SMARTLEARN RWANDA"
    )

    pdf.setFont("Helvetica-Bold", 22)
    pdf.drawCentredString(
        width / 2, height - 160,
        "CERTIFICATE OF COMPLETION"
    )

    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(
        width / 2, height - 220,
        "This certificate is proudly awarded to"
    )

    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawCentredString(
        width / 2, height - 270,
        current_user.full_name
    )

    pdf.setFont("Helvetica", 13)
    pdf.drawCentredString(
        width / 2, height - 320,
        "For successfully completing at least 10 lessons"
    )

    pdf.drawCentredString(
        width / 2, height - 345,
        "across SmartLearn Rwanda courses."
    )

    pdf.drawCentredString(
        width / 2, height - 400,
        f"Certificate Number: {certificate.certificate_number}"
    )

    pdf.drawCentredString(
        width / 2, height - 425,
        f"Issued: {certificate.issued_at.strftime('%d %B %Y')}"
    )

    pdf.save()
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="SmartLearn_Certificate.pdf",
        mimetype="application/pdf"
    )
    # =====================================================
# PUBLIC CERTIFICATE VERIFICATION PAGE
# =====================================================

@app.route("/verify-certificate-page")
def verify_certificate_page():

    return render_template(
        "verify_certificate.html",
        certificate=None
    )


@app.route(
    "/admin/course/<int:course_id>/lesson/new",
    methods=["GET", "POST"]
)
@login_required
def new_lesson(course_id):

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator", "teacher"):
        abort(403)

    course = Course.query.get_or_404(course_id)

    def get_next_lesson_details():

        last_order = (
            db.session.query(db.func.max(Lesson.order_number))
            .filter_by(course_id=course.id)
            .scalar()
        )

        next_order = (last_order or 0) + 1

        next_lesson_code = (
            f"LSN-{course.id:03d}-{next_order:03d}"
        )

        return next_order, next_lesson_code

    next_order, next_lesson_code = get_next_lesson_details()

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        video_url = request.form.get("video_url", "").strip()

        if not title or not content:

            flash(
                "Lesson title and content are required.",
                "danger"
            )

            return render_template(
                "admin/new_lesson.html",
                course=course,
                next_order=next_order,
                next_lesson_code=next_lesson_code
            )

        image_filename = None

        try:

            uploaded_image = request.files.get("image")

            if uploaded_image and uploaded_image.filename:
                image_filename = save_lesson_image(uploaded_image)

            next_order, next_lesson_code = get_next_lesson_details()

            lesson_item = Lesson(
                title=title,
                content=content,
                video_url=video_url or None,
                image=image_filename,
                order_number=next_order,
                lesson_code=next_lesson_code,
                course_id=course.id
            )

            db.session.add(lesson_item)
            db.session.commit()

            flash(
                f"Lesson added successfully: {next_lesson_code}",
                "success"
            )

            return redirect(
                url_for("course_detail", course_id=course.id)
            )

        except ValueError as error:

            db.session.rollback()

            if image_filename:
                delete_lesson_image_file(image_filename)

            flash(str(error), "danger")

        except Exception:

            db.session.rollback()

            if image_filename:
                delete_lesson_image_file(image_filename)

            current_app.logger.exception(
                "Lesson creation failed."
            )

            flash(
                "Unable to save the lesson. Check the application logs.",
                "danger"
            )

    return render_template(
        "admin/new_lesson.html",
        course=course,
        next_order=next_order,
        next_lesson_code=next_lesson_code
    )

# =====================================================
# EDIT LESSON
# =====================================================

@app.route(
    "/admin/lesson/<int:lesson_id>/edit",
    methods=["GET", "POST"]
)
@login_required
def edit_lesson(lesson_id):

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator", "teacher"):
        abort(403)

    lesson_item = Lesson.query.get_or_404(lesson_id)
    course = Course.query.get_or_404(lesson_item.course_id)

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        video_url = request.form.get("video_url", "").strip()

        if not title or not content:

            flash(
                "Lesson title and content are required.",
                "danger"
            )

            return redirect(
                url_for("edit_lesson", lesson_id=lesson_item.id)
            )

        old_image = lesson_item.image
        new_image = None

        try:

            uploaded_image = request.files.get("image")

            if uploaded_image and uploaded_image.filename:
                new_image = save_lesson_image(uploaded_image)

            lesson_item.title = title
            lesson_item.content = content
            lesson_item.video_url = video_url or None

            # Replace existing image if a new one was uploaded.
            if new_image:
                lesson_item.image = new_image

            # Remove the current image if the checkbox was selected.
            elif request.form.get("remove_image") == "yes":
                lesson_item.image = None

            db.session.commit()

            # Delete the old image only after the database update succeeds.
            if old_image and old_image != lesson_item.image:
                delete_lesson_image_file(old_image)

            flash(
                "Lesson updated successfully.",
                "success"
            )

            return redirect(
                url_for("course_detail", course_id=course.id)
            )

        except ValueError as error:

            db.session.rollback()

            if new_image:
                delete_lesson_image_file(new_image)

            flash(str(error), "danger")

        except Exception:

            db.session.rollback()

            if new_image:
                delete_lesson_image_file(new_image)

            current_app.logger.exception(
                "Lesson update failed."
            )

            flash(
                "Unable to update the lesson. Check the application logs.",
                "danger"
            )

    return render_template(
        "admin/edit_lesson.html",
        lesson=lesson_item,
        course=course
    )


# =====================================================
# DELETE LESSON SAFELY
# =====================================================

@app.route(
    "/admin/lesson/<int:lesson_id>/delete",
    methods=["POST"]
)
@login_required
def delete_lesson(lesson_id):

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator", "teacher"):
        abort(403)

    lesson_item = Lesson.query.get_or_404(lesson_id)
    course_id = lesson_item.course_id

    # Protect student learning records and certificates.
    has_progress = Progress.query.filter_by(
        lesson_id=lesson_item.id
    ).first()

    has_study_records = LessonStudy.query.filter_by(
        lesson_id=lesson_item.id
    ).first()

    has_quiz_attempts = QuizAttempt.query.filter_by(
        lesson_id=lesson_item.id
    ).first()

    has_linked_quiz = LessonQuiz.query.filter_by(
        lesson_id=lesson_item.id
    ).first()

    if (
        has_progress
        or has_study_records
        or has_quiz_attempts
        or has_linked_quiz
    ):

        flash(
            "This lesson cannot be permanently deleted because "
            "it has student progress, study records or assessment "
            "records. Keeping it protects learning history and certificates.",
            "warning"
        )

        return redirect(
            url_for("course_detail", course_id=course_id)
        )

    old_image = lesson_item.image

    try:

        db.session.delete(lesson_item)
        db.session.commit()

        if old_image:
            delete_lesson_image_file(old_image)

        flash(
            "Lesson deleted successfully.",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Lesson deletion failed."
        )

        flash(
            "Unable to delete this lesson. Check the application logs.",
            "danger"
        )

    return redirect(
        url_for("course_detail", course_id=course_id)
    )
@app.route("/teacher/student/<int:student_id>/progress")
@login_required
def teacher_student_learning_progress(student_id):

   

    # Access control
    if current_user.role not in [
        "teacher", "admin", "administrator"
    ]:
        abort(403)

    # Find student
    student = User.query.filter_by(
        id=student_id,
        role="student"
    ).first_or_404()

    # Get courses
    my_courses = Course.query.all()

    course_ids = [course.id for course in my_courses]

    # Get lessons
    lessons = (
        Lesson.query.filter(
            Lesson.course_id.in_(course_ids)
        ).all()
        if course_ids else []
    )

    lesson_ids = [lesson.id for lesson in lessons]

    # Get progress records
    progress_records = (
        Progress.query.filter(
            Progress.user_id == student.id,
            Progress.lesson_id.in_(lesson_ids)
        ).all()
        if lesson_ids else []
    )

    # Map progress by lesson
    progress_by_lesson = {
        record.lesson_id: record
        for record in progress_records
    }

    # Individual lesson reports
    lesson_reports = []

    for lesson in lessons:

        record = progress_by_lesson.get(lesson.id)

        lesson_reports.append({
            "lesson": lesson,
            "completed": bool(record and record.completed),
            "completed_at": record.completed_at if record else None
        })

    # Statistics
    total_lessons = len(lessons)

    completed_lessons = sum(
        1 for item in lesson_reports
        if item["completed"]
    )

    remaining_lessons = max(
        total_lessons - completed_lessons, 0
    )

    progress_percentage = (
        round(
            completed_lessons / total_lessons * 100, 1
        )
        if total_lessons else 0
    )

    return render_template(
        "teacher/student_learning_progress.html",
        student=student,
        lesson_reports=lesson_reports,
        total_lessons=total_lessons,
        completed_lessons=completed_lessons,
        remaining_lessons=remaining_lessons,
        progress_percentage=progress_percentage
    )


@app.route("/teacher/my-teaching")
@login_required
def teacher_my_teaching():

    # --------------------------------------------------
    # 1. ACCESS CONTROL
    # --------------------------------------------------

    if current_user.role not in [
        "teacher", "admin", "administrator"
    ]:
        abort(403)

    # --------------------------------------------------
    # 2. GET COURSES
    # --------------------------------------------------

    # Course model does not have teacher_id.
    my_courses = Course.query.order_by(
        Course.id.asc()
    ).all()

    course_ids = [course.id for course in my_courses]

    total_courses = len(my_courses)

    # --------------------------------------------------
    # 3. GET LESSONS
    # --------------------------------------------------

    lessons = (
        Lesson.query.filter(
            Lesson.course_id.in_(course_ids)
        ).order_by(Lesson.id.asc()).all()
        if course_ids else []
    )

    total_lessons = len(lessons)

    lesson_ids = [lesson.id for lesson in lessons]

    # --------------------------------------------------
    # 4. GET ALL REGISTERED STUDENTS
    # --------------------------------------------------

    # Include students even if they have not started
    # learning or have no Progress records.

    students = (
        User.query
        .filter(User.role == "student")
        .order_by(User.full_name.asc())
        .all()
    )

    total_students = len(students)

    # --------------------------------------------------
    # 5. BUILD STUDENT LEARNING REPORTS
    # --------------------------------------------------

    student_reports = []

    total_completed = 0

    for student in students:

        # Count distinct completed lessons belonging
        # to the available courses.

        completed = (
            db.session.query(
                func.count(
                    func.distinct(Progress.lesson_id)
                )
            )
            .filter(
                Progress.user_id == student.id,
                Progress.lesson_id.in_(lesson_ids),
                Progress.completed.is_(True)
            )
            .scalar() or 0
        ) if lesson_ids else 0

        completed = min(completed, total_lessons)

        remaining = max(
            total_lessons - completed,
            0
        )

        progress_percentage = (
            round(
                (completed / total_lessons) * 100,
                1
            )
            if total_lessons > 0 else 0
        )

        total_completed += completed

    student_reports.append({
    "student": student,
    "fullname": student.full_name or "Name not available",
    "student_id": student.id,
    "completed": completed,
    "remaining": remaining,
    "total_lessons": total_lessons,
    "progress": progress_percentage
})

    # --------------------------------------------------
    # 6. AVERAGE STUDENT PROGRESS
    # --------------------------------------------------

    average_progress = (
        round(
            sum(
                report["progress"]
                for report in student_reports
            ) / total_students,
            1
        )
        if total_students > 0 else 0
    )

    # --------------------------------------------------
    # 7. SORT STUDENTS BY PROGRESS
    # --------------------------------------------------

    student_reports.sort(
        key=lambda item: (
            item["progress"],
            item["fullname"].lower()
        ),
        reverse=True
    )

    # --------------------------------------------------
    # 8. RENDER TEACHER DASHBOARD
    # --------------------------------------------------

    return render_template(
        "teacher/my_teaching.html",

        my_courses=my_courses,
        students=students,
        student_reports=student_reports,

        total_courses=total_courses,
        total_lessons=total_lessons,
        total_students=total_students,
        total_completed=total_completed,

        average_progress=average_progress
    )


@app.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit_user(user_id):

    if current_user.role not in ["admin", "administrator"]:
        abort(403)

    user = User.query.get_or_404(user_id)

    if request.method == "POST":
        user.full_name = request.form.get("fullname", "").strip()
        user.email = request.form.get("email", "").strip()
        user.role = request.form.get("role", "").strip()

        if not user.full_name or not user.email or not user.role:
            flash("Please complete all required fields.", "danger")
            return redirect(url_for("edit_user", user_id=user.id))

        existing_user = User.query.filter(
            User.email == user.email,
            User.id != user.id
        ).first()

        if existing_user:
            flash("This email address is already registered.", "danger")
            return redirect(url_for("edit_user", user_id=user.id))

        db.session.commit()

        flash("User updated successfully!", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "admin/edit_user.html",
        user=user
    )
@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id):

    # Only administrators can delete users.
    if current_user.role not in ["admin", "administrator"]:
        abort(403)

    user = User.query.get_or_404(user_id)

    # Prevent an administrator from deleting their own account.
    if user.id == current_user.id:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("admin_dashboard"))

    try:
        db.session.delete(user)
        db.session.commit()

        flash("User deleted successfully!", "success")

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unable to delete user.")
        flash(
            "Unable to delete this user. Related records may prevent deletion.",
            "danger"
        )

    return redirect(url_for("admin_dashboard"))




@app.route("/teacher/dashboard")
@login_required
def teacher_dashboard():

    # ==================================================
    # 1. TEACHER ACCESS CONTROL
    # ==================================================

    if (current_user.role or "").strip().lower() != "teacher":
        abort(403)

    teacher_id = current_user.id

    # ==================================================
    # 2. COURSE STATISTICS
    # ==================================================

    courses = (
        Course.query
        .filter(Course.is_published.is_(True))
        .order_by(
            Course.grade.asc(),
            Course.subject.asc(),
            Course.title.asc()
        )
        .all()
    )

    total_courses = len(courses)

    total_lessons = (
        db.session.query(func.count(Lesson.id))
        .join(Course, Lesson.course_id == Course.id)
        .filter(Course.is_published.is_(True))
        .scalar() or 0
    )

    total_students = (
        User.query
        .filter(func.lower(User.role) == "student")
        .count()
    )

    completed_lessons = (
        Progress.query
        .filter(Progress.completed.is_(True))
        .count()
    )

    # ==================================================
    # 3. RECENT STUDENT LEARNING ACTIVITY
    # ==================================================

    progress_rows = (
        db.session.query(
            Progress,
            User.full_name.label("student_name"),
            Lesson.title.label("lesson_title"),
            Course.title.label("course_title"),
        )
        .join(
            User,
            Progress.user_id == User.id
        )
        .join(
            Lesson,
            Progress.lesson_id == Lesson.id
        )
        .join(
            Course,
            Lesson.course_id == Course.id
        )
        .filter(
            Progress.completed.is_(True)
        )
        .order_by(
            Progress.completed_at.desc()
        )
        .limit(10)
        .all()
    )

    recent_progress = []

    for progress, student_name, lesson_title, course_title in progress_rows:

        recent_progress.append({
            "completed": progress.completed,
            "completed_at": progress.completed_at,
            "student_name": student_name or "Student",
            "lesson_title": lesson_title or "Untitled lesson",
            "course_title": course_title or "Untitled course",
        })

    # ==================================================
    # 4. STUDENT QUESTIONS SENT TO THIS TEACHER
    # ==================================================

    question_rows = (
        db.session.query(
            TeacherSupportRequest,
            User.full_name.label("student_name"),
            User.email.label("student_email"),
            Lesson.title.label("lesson_title"),
            Course.title.label("course_title"),
        )
        .join(
            User,
            TeacherSupportRequest.student_id == User.id
        )
        .join(
            Lesson,
            TeacherSupportRequest.lesson_id == Lesson.id
        )
        .join(
            Course,
            Lesson.course_id == Course.id
        )
        .filter(
            TeacherSupportRequest.teacher_id == teacher_id
        )
        .order_by(
            TeacherSupportRequest.id.desc()
        )
        .all()
    )

    teacher_support_requests = []

    for (
        support_request,
        student_name,
        student_email,
        lesson_title,
        course_title
    ) in question_rows:

        teacher_support_requests.append({

            "id": support_request.id,

            "question": support_request.question or "",

            "teacher_response": (
                support_request.teacher_response or ""
            ),

            "status": (
                support_request.status or "pending"
            ).strip().lower(),

            "student_name": student_name or "Student",

            "student_email": student_email or "",

            "lesson_title": lesson_title or "Untitled lesson",

            "course_title": course_title or "Untitled course",

            "created_at": getattr(
                support_request,
                "created_at",
                None
            ),
        })

    total_questions = len(teacher_support_requests)

    pending_questions = sum(
        1
        for item in teacher_support_requests
        if item["status"] == "pending"
    )

    answered_questions = sum(
        1
        for item in teacher_support_requests
        if item["teacher_response"].strip()
    )

    # ==================================================
    # 5. VIDEO MEETING REQUESTS SENT TO THIS TEACHER
    # ==================================================

    meeting_rows = (
        db.session.query(
            VideoMeeting,
            User.full_name.label("student_name"),
            User.email.label("student_email"),
        )
        .join(
            User,
            VideoMeeting.student_id == User.id
        )
        .filter(
            VideoMeeting.teacher_id == teacher_id
        )
        .order_by(
            VideoMeeting.id.desc()
        )
        .all()
    )

    video_meetings = []

    for meeting, student_name, student_email in meeting_rows:

        video_meetings.append({

            "id": meeting.id,

            "scheduled_at": meeting.scheduled_at,

            "status": (
                meeting.status or "pending"
            ).strip().lower(),

            "meet_url": meeting.meet_url or "",

            "teacher_note": meeting.teacher_note or "",

            "student_name": student_name or "Student",

            "student_email": student_email or "",

            "created_at": meeting.created_at,
        })

    total_meetings = len(video_meetings)

    pending_meetings = sum(
        1
        for item in video_meetings
        if item["status"] == "pending"
    )

    # ==================================================
    # 6. COURSE DISTRIBUTION BY GRADE
    # ==================================================

    grade_labels = [
        "S1",
        "S2",
        "S3",
        "S4",
        "S5",
        "S6"
    ]

    grade_values = []

    for grade in grade_labels:

        count = (
            Course.query
            .filter(
                Course.grade == grade,
                Course.is_published.is_(True)
            )
            .count()
        )

        grade_values.append(count)

    course_chart = {
        "labels": grade_labels,
        "values": grade_values,
    }

    # ==================================================
    # 7. DASHBOARD DATABASE DIAGNOSTICS
    # ==================================================

    app.logger.info(
        "Teacher dashboard loaded | Teacher ID: %s | "
        "Courses: %s | Questions: %s | Meetings: %s",
        teacher_id,
        total_courses,
        total_questions,
        total_meetings
    )

    # ==================================================
    # 8. RENDER TEACHER DASHBOARD
    # ==================================================

    return render_template(

        "teacher/dashboard.html",

        # Course information
        courses=courses,
        total_courses=total_courses,
        total_lessons=total_lessons,
        total_students=total_students,
        completed_lessons=completed_lessons,

        # Recent student activity
        recent_progress=recent_progress,

        # Student questions
        teacher_support_requests=teacher_support_requests,
        total_questions=total_questions,
        pending_questions=pending_questions,
        answered_questions=answered_questions,

        # Video meetings
        video_meetings=video_meetings,
        total_meetings=total_meetings,
        pending_meetings=pending_meetings,

        # Course chart
        course_chart=course_chart,
    )
@app.route("/register", methods=["GET", "POST"])
def register():

    # -------------------------------------------------
    # REDIRECT ALREADY AUTHENTICATED USERS
    # -------------------------------------------------
    if current_user.is_authenticated:
        return dashboard(current_user)

    # -------------------------------------------------
    # PROCESS REGISTRATION FORM
    # -------------------------------------------------
    if request.method == "POST":

        name = request.form.get(
            "full_name", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        grade = request.form.get(
            "grade", ""
        ).strip()

        language = request.form.get(
            "language", "en"
        ).strip()

        # ---------------------------------------------
        # VALIDATE REQUIRED FIELDS
        # ---------------------------------------------
        if not name or not email or not password:
            flash(
                "Please complete all required fields.",
                "danger"
            )
            return redirect(url_for("register"))

        # ---------------------------------------------
        # VALIDATE EMAIL
        # ---------------------------------------------
        if "@" not in email or "." not in email.split("@")[-1]:
            flash(
                "Please enter a valid email address.",
                "danger"
            )
            return redirect(url_for("register"))

        # ---------------------------------------------
        # VALIDATE PASSWORD
        # ---------------------------------------------
        if len(password) < 8:
            flash(
                "Your password must contain at least 8 characters.",
                "danger"
            )
            return redirect(url_for("register"))

        # ---------------------------------------------
        # VALIDATE CLASS
        # ---------------------------------------------
        if grade not in [f"S{i}" for i in range(1, 7)]:
            flash(
                "Please select a valid class.",
                "danger"
            )
            return redirect(url_for("register"))

        # ---------------------------------------------
        # VALIDATE LANGUAGE
        # ---------------------------------------------
        if language not in ("en", "rw"):
            language = "en"

        # ---------------------------------------------
        # CHECK EXISTING EMAIL
        # ---------------------------------------------
        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:
            flash(
                "This email is already registered.",
                "warning"
            )
            return redirect(url_for("register"))

        # ---------------------------------------------
        # CREATE STUDENT ACCOUNT
        # ACCOUNT REQUIRES ADMIN APPROVAL
        # ---------------------------------------------
        user = User(
            full_name=name,
            email=email,
            grade=grade,
            language=language,
            role="student",
            account_status="pending"
        )

        user.set_password(password)

        try:
            db.session.add(user)
            db.session.commit()

            # Do not automatically log in pending students.
            flash(
                "Registration successful! Your account is "
                "waiting for administrator approval. "
                "You can log in after your account has been approved.",
                "success"
            )

            return redirect(url_for("login"))

        except Exception:
            db.session.rollback()

            current_app.logger.exception(
                "Student registration failed."
            )

            flash(
                "Registration could not be completed. "
                "Please try again.",
                "danger"
            )

            return redirect(url_for("register"))

    # -------------------------------------------------
    # DISPLAY REGISTRATION PAGE
    # -------------------------------------------------
    return render_template("auth/register.html")
    
@app.route(
    "/teacher/support/<int:request_id>/reply",
    methods=["POST"]
)
@login_required
def teacher_reply_support(request_id):

    # Only teachers can answer student questions.
    if (current_user.role or "").strip().lower() != "teacher":
        abort(403)

    support_request = TeacherSupportRequest.query.get_or_404(request_id)

    # Ensure the question belongs to the logged-in teacher.
    if support_request.teacher_id != current_user.id:
        abort(403)

    teacher_response = (request.form.get("teacher_response") or "").strip()

    if not teacher_response:
        flash("Please enter an answer before submitting.", "warning")
        return redirect(url_for("teacher_dashboard"))

    try:
        support_request.teacher_response = teacher_response
        support_request.status = "answered"

        db.session.commit()

        flash("Your answer was successfully sent to the student.", "success")

    except Exception:
        db.session.rollback()
        app.logger.exception("Unable to save teacher support response.")
        flash("Unable to save your answer. Please try again.", "danger")

    return redirect(url_for("teacher_dashboard"))



@app.route("/teacher/registered-students", methods=["GET"])
@login_required
def teacher_registered_students():

    # =====================================================
    # 1. ACCESS CONTROL
    # =====================================================

    role = (current_user.role or "").strip().lower()

    if role not in [
        "teacher",
        "admin",
        "administrator"
    ]:
        abort(403)

    # =====================================================
    # 2. GET ALL REGISTERED STUDENTS
    # Include pending and rejected accounts.
    # =====================================================

    students = (
        User.query
        .filter_by(role="student")
        .order_by(User.full_name.asc())
        .all()
    )

    registered_students = []

    # =====================================================
    # 3. PROCESS EACH STUDENT
    # =====================================================

    for student in students:

        # -------------------------------------------------
        # A. GET COURSES ASSIGNED DIRECTLY TO THE STUDENT
        # -------------------------------------------------

        assigned_course_ids = (
            db.session.query(CourseAssignment.course_id)
            .filter_by(student_id=student.id)
        )

        # -------------------------------------------------
        # B. GET ACTIVE AUTOMATIC ENROLLMENTS
        # -------------------------------------------------

        enrolled_course_ids = (
            db.session.query(CourseEnrollment.course_id)
            .filter_by(
                student_id=student.id,
                status="active"
            )
        )

        # -------------------------------------------------
        # C. GET PUBLISHED COURSES FOR THE STUDENT'S GRADE
        # -------------------------------------------------

        grade_courses = Course.query.filter(
            Course.grade == student.grade,
            Course.is_published.is_(True)
        )

        # -------------------------------------------------
        # D. GET ALL ELIGIBLE COURSES
        # Grade courses, assigned courses and active
        # enrollments are included without duplicates.
        # -------------------------------------------------

        courses = (
            Course.query
            .filter(
                Course.is_published.is_(True),
                db.or_(
                    Course.grade == student.grade,
                    Course.id.in_(assigned_course_ids),
                    Course.id.in_(enrolled_course_ids)
                )
            )
            .order_by(
                Course.subject.asc(),
                Course.title.asc()
            )
            .all()
        )

        course_ids = [
            course.id for course in courses
        ]

        # -------------------------------------------------
        # E. COUNT TOTAL LESSONS
        # -------------------------------------------------

        if course_ids:

            total_lessons = (
                Lesson.query
                .filter(
                    Lesson.course_id.in_(course_ids)
                )
                .count()
            )

        else:
            total_lessons = 0

        # -------------------------------------------------
        # F. COUNT DISTINCT COMPLETED LESSONS
        # -------------------------------------------------

        if course_ids:

            completed_lessons = (
                db.session.query(
                    db.func.count(
                        db.distinct(Progress.lesson_id)
                    )
                )
                .join(
                    Lesson,
                    Progress.lesson_id == Lesson.id
                )
                .filter(
                    Progress.user_id == student.id,
                    Progress.completed.is_(True),
                    Lesson.course_id.in_(course_ids)
                )
                .scalar()
            ) or 0

        else:
            completed_lessons = 0

        # -------------------------------------------------
        # G. CALCULATE REMAINING LESSONS
        # -------------------------------------------------

        remaining_lessons = max(
            total_lessons - completed_lessons,
            0
        )

        # -------------------------------------------------
        # H. CALCULATE LEARNING PROGRESS
        # -------------------------------------------------

        progress_percentage = (
            round(
                (completed_lessons / total_lessons) * 100,
                1
            )
            if total_lessons > 0
            else 0
        )

        # -------------------------------------------------
        # I. DETERMINE LEARNING STATUS
        # -------------------------------------------------

        if total_lessons == 0:

            learning_status = "No Courses"

        elif completed_lessons == 0:

            learning_status = "Not Started"

        elif completed_lessons >= total_lessons:

            learning_status = "Completed"

        else:

            learning_status = "In Progress"

        # -------------------------------------------------
        # J. ACCOUNT APPROVAL STATUS
        # -------------------------------------------------

        account_status = (
            getattr(student, "account_status", None)
            or "approved"
        )

        account_status = (
            account_status.strip().lower()
            if isinstance(account_status, str)
            else "approved"
        )

        # -------------------------------------------------
        # K. BUILD STUDENT RECORD
        # Keep existing template variable names.
        # -------------------------------------------------

        registered_students.append({

            "id": student.id,

            "full_name": student.full_name,

            "email": student.email,

            "grade": student.grade or "Not assigned",

            "language": student.language or "en",

            "account_status": account_status,

            "created_at": student.created_at,

            "courses": [
                course.title for course in courses
            ],

            "course_count": len(courses),

            "completed_lessons": completed_lessons,

            "total_lessons": total_lessons,

            "remaining_lessons": remaining_lessons,

            "progress_percentage": progress_percentage,

            "learning_status": learning_status
        })

    # =====================================================
    # 4. DASHBOARD SUMMARY
    # =====================================================

    total_students = len(registered_students)

    active_students = sum(
        1 for student in registered_students
        if student["account_status"] == "approved"
    )

    pending_students = sum(
        1 for student in registered_students
        if student["account_status"] == "pending"
    )

    rejected_students = sum(
        1 for student in registered_students
        if student["account_status"] == "rejected"
    )

    students_in_progress = sum(
        1 for student in registered_students
        if student["learning_status"] == "In Progress"
    )

    students_completed = sum(
        1 for student in registered_students
        if student["learning_status"] == "Completed"
    )

    # =====================================================
    # 5. RENDER REGISTERED STUDENTS
    # =====================================================

    return render_template(
        "teacher/registered_students.html",

        registered_students=registered_students,

        total_students=total_students,

        active_students=active_students,

        pending_students=pending_students,

        rejected_students=rejected_students,

        students_in_progress=students_in_progress,

        students_completed=students_completed
    )

@app.route("/admin/wallet-deposits")
@login_required
def admin_wallet_deposits():

    if get_user_role() not in ("admin", "administrator"):
        abort(403)

    deposits = (
        WalletDeposit.query
        .order_by(WalletDeposit.created_at.desc())
        .all()
    )

    return render_template(
        "admin/wallet_deposits.html",
        deposits=deposits
    )
    


@app.route("/student/wallet")
@login_required
def student_wallet():

    if (current_user.role or "").strip().lower() != "student":
        abort(403)

    wallet_transactions = (
        WalletTransaction.query
        .filter_by(user_id=current_user.id)
        .order_by(WalletTransaction.created_at.desc())
        .all()
    )

    wallet_deposits = (
        WalletDeposit.query
        .filter_by(user_id=current_user.id)
        .order_by(WalletDeposit.created_at.desc())
        .all()
    )

    student_withdrawals = (
        StudentWithdrawal.query
        .filter_by(student_id=current_user.id)
        .order_by(
            StudentWithdrawal.created_at.desc(),
            StudentWithdrawal.id.desc()
        )
        .all()
    )

    eligibility = get_student_withdrawable_balance(
        current_user.id
    )

    return render_template(
        "student/wallet.html",
        wallet_balance=current_user.wallet_balance or 0,
        wallet_deposits=wallet_deposits,
        wallet_transactions=wallet_transactions,
        student_withdrawals=student_withdrawals,
        withdrawal_eligibility=eligibility
    )

@app.route("/student/payment-history")
@login_required
def student_payment_history():

    if get_user_role() != "student":
        abort(403)

    payments = (
        Payment.query
        .filter_by(user_id=current_user.id)
        .order_by(Payment.created_at.desc())
        .all()
    )

    return render_template(
        "student/payment_history.html",
        payments=payments
    )
    
def get_user_role():
    """Return the normalized role of the logged-in user."""

    if not current_user.is_authenticated:
        return None

    return (current_user.role or "").strip().lower()



@app.route("/subscribe", methods=["GET", "POST"])
@login_required
def subscribe():

    # Only students can subscribe.
    if get_user_role() != "student":
        abort(403)

    # SmartLearn Rwanda subscription plans.
    plans = {
        "monthly": {
            "amount": Decimal("3000.00"),
            "duration_days": 30,
            "name": "Monthly Subscription"
        },
        "term": {
            "amount": Decimal("8000.00"),
            "duration_days": 90,
            "name": "Term Subscription"
        }
    }

    # ==========================================
    # GET: DISPLAY ACTUAL DATABASE WALLET BALANCE
    # ==========================================

    if request.method == "GET":

        student = db.session.get(User, current_user.id)

        if student is None:
            flash("Student account not found.", "danger")
            return redirect(url_for("logout"))

        wallet_balance = Decimal(
            str(student.wallet_balance or "0.00")
        )

        return render_template(
            "subscribe.html",
            plans=plans,
            wallet_balance=wallet_balance
        )

    # ==========================================
    # POST: PROCESS WALLET SUBSCRIPTION
    # ==========================================

    plan = request.form.get("plan", "").strip().lower()

    if plan not in plans:
        flash(
            "Please select a valid subscription plan.",
            "danger"
        )
        return redirect(url_for("subscribe"))

    selected_plan = plans[plan]
    amount = selected_plan["amount"]

    try:

        # --------------------------------------
        # Retrieve actual student database record
        # --------------------------------------

        student = (
            User.query
            .filter_by(id=current_user.id)
            .with_for_update()
            .first()
        )

        if student is None:
            raise ValueError("Student account not found.")

        # --------------------------------------
        # Read actual stored wallet balance
        # --------------------------------------

        wallet_balance = Decimal(
            str(student.wallet_balance or "0.00")
        )

        if not wallet_balance.is_finite() or wallet_balance < 0:
            raise ValueError("Invalid wallet balance.")

        # --------------------------------------
        # Validate available funds
        # --------------------------------------

        if wallet_balance < amount:

            remaining = amount - wallet_balance

            raise ValueError(
                f"Insufficient wallet balance. "
                f"Your current balance is {wallet_balance:,.0f} RWF. "
                f"You need another {remaining:,.0f} RWF."
            )

        # --------------------------------------
        # Check active subscription
        # --------------------------------------

        now = datetime.utcnow()

        active_subscription = (
            Subscription.query
            .filter(
                Subscription.user_id == student.id,
                db.func.lower(Subscription.status) == "approved",
                Subscription.end_date >= now
            )
            .order_by(Subscription.end_date.desc())
            .first()
        )

        if active_subscription:

            raise ValueError(
                "You already have an active subscription. "
                "You can subscribe again after it expires."
            )

        # --------------------------------------
        # Generate unique payment reference
        # --------------------------------------

        payment_reference = (
            f"WALLET-SUB-{student.id}-"
            f"{uuid.uuid4().hex[:12].upper()}"
        )

        # --------------------------------------
        # Calculate subscription dates
        # --------------------------------------

        start_date = now

        end_date = now + timedelta(
            days=selected_plan["duration_days"]
        )

        # --------------------------------------
        # Calculate new wallet balance
        # --------------------------------------

        new_wallet_balance = wallet_balance - amount

        # Update the actual User database record.
        student.wallet_balance = new_wallet_balance

        # --------------------------------------
        # Create approved subscription
        # --------------------------------------

        subscription = Subscription(
            user_id=student.id,
            plan=plan,
            amount=int(amount),
            payment_reference=payment_reference,
            status="approved",
            start_date=start_date,
            end_date=end_date
        )

        db.session.add(subscription)

        # --------------------------------------
        # Record payment
        # --------------------------------------

        payment = Payment(
            user_id=student.id,
            amount=amount,
            payment_type="subscription",
            payment_method="Wallet",
            payment_reference=payment_reference,
            status="completed",
            description=(
                f"{selected_plan['name']} payment "
                f"through student wallet."
            ),
            completed_at=now
        )

        db.session.add(payment)

        # --------------------------------------
        # Record wallet transaction
        # --------------------------------------

        wallet_transaction = WalletTransaction(
            user_id=student.id,
            amount=amount,
            transaction_type="subscription_payment",
            description=(
                f"{selected_plan['name']} subscription payment. "
                f"Reference: {payment_reference}"
            ),
            status="completed"
        )

        db.session.add(wallet_transaction)

        # --------------------------------------
        # Commit all changes together
        # --------------------------------------

        db.session.commit()

        # --------------------------------------
        # Success message
        # --------------------------------------

        flash(
            f"{selected_plan['name']} activated successfully! "
            f"{amount:,.0f} RWF was deducted from your wallet. "
            f"Remaining balance: {new_wallet_balance:,.0f} RWF. "
            f"Your subscription expires on "
            f"{end_date.strftime('%d/%m/%Y')}.",
            "success"
        )

        return redirect(url_for("dashboard"))

    except ValueError as error:

        db.session.rollback()

        flash(str(error), "warning")

        return redirect(url_for("subscribe"))

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "SmartLearn Rwanda wallet subscription payment failed."
        )

        flash(
            "Your subscription payment could not be completed. "
            "Please try again or contact the administrator.",
            "danger"
        )

        return redirect(url_for("subscribe"))


@app.route("/wallet/request-deposit", methods=["POST"])
@login_required
def request_wallet_deposit():

    # Only students can request wallet deposits.
    if current_user.role != "student":
        flash("Only students can request wallet deposits.", "danger")
        return redirect(url_for("dashboard"))

    amount_input = request.form.get("amount", "").strip()
    payment_method = request.form.get("payment_method", "Manual").strip()
    payment_reference = request.form.get("payment_reference", "").strip()

    # Validate the amount.
    try:
        amount = Decimal(amount_input)
    except (InvalidOperation, TypeError):
        flash("Please enter a valid deposit amount.", "danger")
        return redirect(url_for("student_wallet"))

    if not amount.is_finite() or amount <= Decimal("0"):
        flash("The deposit amount must be greater than zero.", "danger")
        return redirect(url_for("student_wallet"))

    # Set a reasonable maximum for an individual request.
    if amount > Decimal("1000000"):
        flash("The maximum deposit request is 1,000,000 RWF.", "danger")
        return redirect(url_for("student_wallet"))

    if not payment_method:
        flash("Please select a payment method.", "danger")
        return redirect(url_for("student_wallet"))

    # Check whether the payment reference is already in use.
    if payment_reference:
        existing_reference = WalletDeposit.query.filter_by(
            payment_reference=payment_reference
        ).first()

        if existing_reference:
            flash("This payment reference has already been submitted.", "danger")
            return redirect(url_for("student_wallet"))

    try:
        deposit = WalletDeposit(
            user_id=current_user.id,
            amount=amount,
            payment_method=payment_method,
            payment_reference=payment_reference or None,
            status="pending",
            description="Student wallet deposit request"
        )

        db.session.add(deposit)
        db.session.commit()

        flash(
            "Your deposit request has been submitted successfully. "
            "Your wallet will be updated after administrator approval.",
            "success"
        )

    except Exception:
        db.session.rollback()
        app.logger.exception("Wallet deposit request failed.")
        flash("Unable to submit your deposit request. Please try again.", "danger")

    return redirect(url_for("student_wallet"))

@app.route(
    "/admin/subscription/<int:subscription_id>/<action>",
    methods=["POST"]
)
@login_required
def subscription_action(subscription_id, action):

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    subscription = Subscription.query.get_or_404(subscription_id)

    if (subscription.status or "").strip().lower() != "pending":
        flash("This request has already been processed.", "warning")
        return redirect(url_for("admin_dashboard") + "#subscriptions")

    if action == "approve":
        now = datetime.utcnow()

        subscription.status = "approved"
        subscription.start_date = now

        plan = (subscription.plan or "").strip().lower()
        days = 30 if plan == "monthly" else 90

        subscription.end_date = now + timedelta(days=days)

    elif action == "reject":
        subscription.status = "rejected"

    else:
        abort(400)

    try:
        db.session.commit()
        flash("Subscription request updated successfully.", "success")

    except Exception:
        db.session.rollback()
        current_app.logger.exception("Subscription action failed")
        flash("Could not update the subscription request.", "danger")

    return redirect(url_for("admin_dashboard") + "#subscriptions")

# =====================================================
# ADMIN - SYSTEM SETTINGS
# =====================================================


# ============================================================
# ADMIN - SYSTEM SETTINGS
# ============================================================

@app.route("/admin/system-settings", methods=["GET", "POST"])
@login_required
def admin_system_settings():

    # Only Admin and Administrator can manage system settings
    if current_user.role not in ["admin", "administrator"]:
        flash(
            "You are not authorized to access System Settings.",
            "danger"
        )
        return redirect(url_for("dashboard_redirect"))

    if request.method == "POST":

        try:
            for setting_key, details in DEFAULT_SYSTEM_SETTINGS.items():

                submitted_value = request.form.get(setting_key)

                if submitted_value is None:
                    continue

                submitted_value = submitted_value.strip()

                # Validate numeric settings
                numeric_settings = [
                    "required_study_minutes",
                    "quiz_question_count",
                    "quiz_pass_percentage",
                    "lesson_completion_coins",
                    "minimum_reward_coins",
                    "certificate_required_lessons",
                    "monthly_subscription_price",
                    "term_subscription_price",
                    "session_timeout_minutes"
                ]

                if setting_key in numeric_settings:

                    try:
                        numeric_value = int(submitted_value)
                    except (TypeError, ValueError):
                        raise ValueError(
                            f"Invalid number for {setting_key}."
                        )

                    if numeric_value < 1:
                        raise ValueError(
                            f"{setting_key} must be greater than zero."
                        )

                    if setting_key == "quiz_pass_percentage":
                        if numeric_value > 100:
                            raise ValueError(
                                "Quiz pass percentage cannot exceed 100."
                            )

                    submitted_value = str(numeric_value)

                # Validate Boolean settings
                boolean_settings = [
                    "maintenance_mode",
                    "automatic_lesson_completion",
                    "require_previous_lesson",
                    "quiz_randomize_questions",
                    "quiz_randomize_options",
                    "quiz_unlimited_attempts",
                    "certificate_require_passed_quizzes",
                    "certificate_enabled",
                    "subscriptions_enabled",
                    "student_registration_enabled"
                ]

                if setting_key in boolean_settings:

                    if submitted_value.lower() not in ["true", "false"]:
                        raise ValueError(
                            f"Invalid Boolean value for {setting_key}."
                        )

                    submitted_value = submitted_value.lower()

                # Validate default language
                if setting_key == "default_language":

                    if submitted_value not in ["en", "rw"]:
                        raise ValueError(
                            "Select English or Kinyarwanda."
                        )

                # Validate platform name
                if setting_key == "platform_name":

                    if not submitted_value:
                        raise ValueError(
                            "Platform name cannot be empty."
                        )

                    if len(submitted_value) > 100:
                        raise ValueError(
                            "Platform name is too long."
                        )

                # Save setting
                set_system_setting(
                    setting_key=setting_key,
                    setting_value=submitted_value,
                    category=details["category"],
                    description=details.get("description"),
                    updated_by_id=current_user.id
                )

            db.session.commit()

            flash(
                "System settings updated successfully.",
                "success"
            )

        except ValueError as error:
            db.session.rollback()

            flash(str(error), "danger")

        except Exception:
            db.session.rollback()

            current_app.logger.exception(
                "Error updating SmartLearn system settings."
            )

            flash(
                "Unable to update system settings. Please check the application logs.",
                "danger"
            )

        return redirect(url_for("admin_system_settings"))

    # Load settings from database
    settings = SystemSetting.query.order_by(
        SystemSetting.category.asc(),
        SystemSetting.setting_key.asc()
    ).all()

    # Organize settings by category
    settings_by_category = {}

    for setting in settings:

        if setting.category not in settings_by_category:
            settings_by_category[setting.category] = []

        settings_by_category[setting.category].append(setting)

    # Include default settings that may not yet exist in database
    for setting_key, details in DEFAULT_SYSTEM_SETTINGS.items():

        exists = any(
            setting.setting_key == setting_key
            for setting in settings
        )

        if not exists:

            if details["category"] not in settings_by_category:
                settings_by_category[details["category"]] = []

            settings_by_category[details["category"]].append({
                "setting_key": setting_key,
                "setting_value": details["value"],
                "category": details["category"],
                "description": details.get("description")
            })

    return render_template(
        "admin/system_settings.html",
        settings_by_category=settings_by_category
    )

# ============================================================
# INITIALIZE SMARTLEARN SYSTEM SETTINGS
# ============================================================

# ============================================================
# GET SYSTEM SETTING
# ============================================================

def get_system_setting(setting_key, default=None):
    """
    Retrieve a system setting from the database.

    If the setting is not found, use the default value
    from DEFAULT_SYSTEM_SETTINGS.

    Args:
        setting_key (str): Setting name.
        default: Optional fallback value.

    Returns:
        str: The saved or default setting value.
    """

    setting = SystemSetting.query.filter_by(
        setting_key=setting_key
    ).first()

    # Return database value when available
    if setting is not None:
        return setting.setting_value

    # Return predefined default when available
    if setting_key in DEFAULT_SYSTEM_SETTINGS:
        return DEFAULT_SYSTEM_SETTINGS[setting_key]["value"]

    # Return custom fallback
    return default

def initialize_smartlearn_settings():

    with app.app_context():

        try:
            db.create_all()

            initialize_system_settings()

            app.logger.info(
                "SmartLearn system settings initialized successfully."
            )

        except Exception:
            db.session.rollback()

            app.logger.exception(
                "Failed to initialize SmartLearn system settings."
            )


initialize_smartlearn_settings()




@app.route("/admin/password-management", methods=["GET"])
@login_required
def admin_password_management():

    if current_user.role not in ["admin", "administrator"]:
        flash("You are not authorized to manage user passwords.", "danger")
        return redirect(url_for("dashboard_redirect"))

    search = request.args.get("search", "").strip()

    query = User.query

    if search:
        query = query.filter(
            db.or_(
                User.full_name.ilike(f"%{search}%"),
                User.email.ilike(f"%{search}%"),
                User.role.ilike(f"%{search}%")
            )
        )

    users = query.order_by(User.full_name.asc()).all()

    return render_template(
        "admin/password_management.html",
        users=users,
        search=search
    )
@app.route(
    "/admin/password-management/reset/<int:user_id>",
    methods=["POST"]
)
@login_required
def admin_reset_user_password(user_id):

    if current_user.role not in ["admin", "administrator"]:
        flash("Access denied.", "danger")
        return redirect(url_for("dashboard_redirect"))

    user = db.session.get(User, user_id)

    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin_password_management"))

    password = request.form.get("new_password", "").strip()
    confirm_password = request.form.get(
        "confirm_password", ""
    ).strip()

    if len(password) < 8:
        flash(
            "Password must contain at least 8 characters.",
            "danger"
        )
        return redirect(url_for("admin_password_management"))

    if password != confirm_password:
        flash("Passwords do not match.", "danger")
        return redirect(url_for("admin_password_management"))

    try:
        # Use the existing secure password hashing method.
        user.set_password(password)

        db.session.commit()

        current_app.logger.info(
            "Password reset by administrator ID %s for user ID %s",
            current_user.id,
            user.id
        )

        flash(
            f"Password successfully changed for {user.full_name}.",
            "success"
        )

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Administrator password reset failed."
        )

        flash(
            "Unable to reset password. Please check application logs.",
            "danger"
        )

    return redirect(url_for("admin_password_management"))
# =====================================================
# LESSON IMAGE UPLOAD HELPER
# =====================================================

ALLOWED_LESSON_IMAGE_EXTENSIONS = {
    "png", "jpg", "jpeg", "webp"
}

MAX_LESSON_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB


def save_lesson_image(uploaded_file):

    if not uploaded_file or not uploaded_file.filename:
        return None

    original_name = secure_filename(uploaded_file.filename)

    if "." not in original_name:
        raise ValueError("Invalid image filename.")

    extension = original_name.rsplit(".", 1)[1].lower()

    if extension not in ALLOWED_LESSON_IMAGE_EXTENSIONS:
        raise ValueError(
            "Only PNG, JPG, JPEG and WEBP images are allowed."
        )

    uploaded_file.stream.seek(0, os.SEEK_END)
    file_size = uploaded_file.stream.tell()
    uploaded_file.stream.seek(0)

    if file_size <= 0 or file_size > MAX_LESSON_IMAGE_SIZE:
        raise ValueError("The image must be between 1 byte and 5 MB.")

    filename = f"{uuid4().hex}.{extension}"

    upload_folder = os.path.join(
        current_app.static_folder,
        "uploads",
        "lessons"
    )

    os.makedirs(upload_folder, exist_ok=True)

    file_path = os.path.join(upload_folder, filename)

    uploaded_file.save(file_path)

    return filename


def delete_lesson_image_file(filename):

    if not filename:
        return

    # Only delete simple filenames from the lesson upload directory.
    safe_name = os.path.basename(filename)

    if safe_name != filename:
        return

    upload_folder = os.path.join(
        current_app.static_folder,
        "uploads",
        "lessons"
    )

    file_path = os.path.join(upload_folder, safe_name)

    if os.path.isfile(file_path):
        os.remove(file_path)

# ============================================================
# ADMIN ASSESSMENT ATTEMPTS MANAGEMENT
# ============================================================

def assessment_admin_required():
    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)







@app.route("/admin/assessment-attempts", methods=["GET"])
@login_required
def assessment_attempts():

    # -------------------------------------------------
    # ACCESS CONTROL
    # -------------------------------------------------
    assessment_admin_required()

    # -------------------------------------------------
    # FILTERS
    # -------------------------------------------------
    search = request.args.get("search", "").strip()
    course_id = request.args.get("course_id", "").strip()
    lesson_id = request.args.get("lesson_id", "").strip()
    quiz_id = request.args.get("quiz_id", "").strip()
    status = request.args.get("status", "").strip().lower()

    selected_course = course_id
    selected_lesson = lesson_id
    selected_quiz = quiz_id
    selected_status = status

    # -------------------------------------------------
    # BASE QUERY
    # -------------------------------------------------
    query = (
        db.session.query(QuizAttempt)
        .join(User, QuizAttempt.user_id == User.id)
        .join(Lesson, QuizAttempt.lesson_id == Lesson.id)
        .join(Course, Lesson.course_id == Course.id)
        .join(LessonQuiz, QuizAttempt.quiz_id == LessonQuiz.id)
    )

    # -------------------------------------------------
    # STUDENT SEARCH
    # -------------------------------------------------
    if search:
        query = query.filter(
            or_(
                User.full_name.ilike(f"%{search}%"),
                User.email.ilike(f"%{search}%")
            )
        )

    # -------------------------------------------------
    # COURSE FILTER
    # -------------------------------------------------
    if course_id.isdigit():
        query = query.filter(
            Lesson.course_id == int(course_id)
        )

    # -------------------------------------------------
    # LESSON FILTER
    # -------------------------------------------------
    if lesson_id.isdigit():
        query = query.filter(
            QuizAttempt.lesson_id == int(lesson_id)
        )

    # -------------------------------------------------
    # ASSESSMENT FILTER
    # -------------------------------------------------
    if quiz_id.isdigit():
        query = query.filter(
            QuizAttempt.quiz_id == int(quiz_id)
        )

    # -------------------------------------------------
    # SAVE STUDENT/QUIZ PAIRS BEFORE STATUS FILTER
    # -------------------------------------------------
    allowance_query = query.with_entities(
        QuizAttempt.user_id,
        QuizAttempt.quiz_id
    ).distinct()

    # -------------------------------------------------
    # RESULT STATUS FILTER
    # -------------------------------------------------
    if status == "passed":
        query = query.filter(
            QuizAttempt.passed.is_(True)
        )
    elif status == "failed":
        query = query.filter(
            QuizAttempt.passed.is_(False)
        )

    # -------------------------------------------------
    # STATISTICS
    # -------------------------------------------------
    total_attempts = query.count()

    passed_count = query.filter(
        QuizAttempt.passed.is_(True)
    ).count()

    failed_count = query.filter(
        QuizAttempt.passed.is_(False)
    ).count()

    pass_percentage = (
        round((passed_count / total_attempts) * 100, 1)
        if total_attempts > 0 else 0
    )

    # -------------------------------------------------
    # PAGINATION - 3 RECORDS PER PAGE
    # -------------------------------------------------
    page = max(
        request.args.get("page", 1, type=int),
        1
    )

    pagination = (
        query
        .order_by(
            QuizAttempt.created_at.desc(),
            QuizAttempt.id.desc()
        )
        .paginate(
            page=page,
            per_page=3,
            error_out=False
        )
    )

    attempts = pagination.items

    # -------------------------------------------------
    # CURRENT ATTEMPT ALLOWANCES
    # -------------------------------------------------
    allowance_by_key = {}
    exhausted_count = 0

    student_quiz_pairs = allowance_query.all()

    for student_id, current_quiz_id in student_quiz_pairs:

        current_quiz = LessonQuiz.query.get(current_quiz_id)

        if not current_quiz:
            continue

        maximum_attempts = max(
            int(current_quiz.maximum_attempts or 2),
            1
        )

        # Latest administrator reset
        latest_reset = (
            QuizAttemptReset.query
            .filter_by(
                user_id=student_id,
                quiz_id=current_quiz_id
            )
            .order_by(
                QuizAttemptReset.id.desc()
            )
            .first()
        )

        last_attempt_id = (
            latest_reset.last_attempt_id
            if latest_reset else 0
        )

        # Attempts after the latest reset
        attempts_used = (
            QuizAttempt.query
            .filter(
                QuizAttempt.user_id == student_id,
                QuizAttempt.quiz_id == current_quiz_id,
                QuizAttempt.id > last_attempt_id
            )
            .count()
        )

        # Check whether the student has ever passed
        already_passed = (
            QuizAttempt.query
            .filter_by(
                user_id=student_id,
                quiz_id=current_quiz_id,
                passed=True
            )
            .first()
            is not None
        )

        attempts_remaining = max(
            maximum_attempts - attempts_used,
            0
        )

        attempts_exhausted = (
            attempts_used >= maximum_attempts
            and not already_passed
        )

        key = f"{student_id}:{current_quiz_id}"

        allowance_by_key[key] = {
            "maximum_attempts": maximum_attempts,
            "attempts_used": attempts_used,
            "attempts_remaining": attempts_remaining,
            "attempts_exhausted": attempts_exhausted,
            "already_passed": already_passed,
            "latest_reset": latest_reset
        }

        if attempts_exhausted:
            exhausted_count += 1

    # -------------------------------------------------
    # FILTER DROPDOWNS
    # -------------------------------------------------
    courses = Course.query.order_by(
        Course.title.asc()
    ).all()

    lessons = Lesson.query.order_by(
        Lesson.order_number.asc()
    ).all()

    assessments = LessonQuiz.query.order_by(
        LessonQuiz.title.asc()
    ).all()

    # -------------------------------------------------
    # RENDER PAGE
    # -------------------------------------------------
    return render_template(
        "admin/assessment_attempts.html",

        attempts=attempts,
        pagination=pagination,

        courses=courses,
        lessons=lessons,
        assessments=assessments,

        search=search,
        selected_course=selected_course,
        selected_lesson=selected_lesson,
        selected_quiz=selected_quiz,
        selected_status=selected_status,

        total_attempts=total_attempts,
        passed_count=passed_count,
        failed_count=failed_count,
        pass_percentage=pass_percentage,

        allowance_by_key=allowance_by_key,
        exhausted_count=exhausted_count
    )


@app.route(
    "/admin/assessment-attempts/<int:attempt_id>",
    methods=["GET"]
)
@login_required
def assessment_attempt_detail(attempt_id):

    assessment_admin_required()

    attempt = QuizAttempt.query.get_or_404(attempt_id)

    quiz = LessonQuiz.query.get_or_404(attempt.quiz_id)

    questions = (
        QuizQuestion.query
        .filter_by(quiz_id=quiz.id)
        .order_by(QuizQuestion.id.asc())
        .all()
    )

    try:
        submitted_answers = json.loads(
            attempt.answers or "{}"
        )

        if not isinstance(submitted_answers, dict):
            submitted_answers = {}

    except (ValueError, TypeError):
        submitted_answers = {}

    answer_details = []

    for question in questions:

        submitted = submitted_answers.get(
            str(question.id)
        )

        if submitted is None:
            submitted = submitted_answers.get(
                question.id
            )

        if submitted is not None:
            submitted = str(submitted).strip().upper()

        correct = (
            question.correct_option or ""
        ).strip().upper()

        answer_details.append({
            "question": question,
            "submitted": submitted,
            "correct": correct,
            "is_correct": submitted == correct,
            "explanation": question.explanation
        })

    percentage = 0

    if attempt.total_questions:
        percentage = round(
            (
                attempt.correct_answers /
                attempt.total_questions
            ) * 100,
            1
        )

    # -----------------------------------------
    # STUDENT QUIZ ATTEMPT HISTORY
    # -----------------------------------------

    student_history = (
        QuizAttempt.query
        .filter_by(
            user_id=attempt.user_id,
            quiz_id=quiz.id
        )
        .order_by(
            QuizAttempt.created_at.desc(),
            QuizAttempt.id.desc()
        )
        .all()
    )

    # -----------------------------------------
    # ATTEMPT LIMIT INFORMATION
    # -----------------------------------------

        # -----------------------------------------
    # ATTEMPT ALLOWANCE INFORMATION
    # -----------------------------------------

    maximum_attempts = max(
        int(quiz.maximum_attempts or 2),
        1
    )

    # Find the latest administrator reset.
    latest_reset = (
        QuizAttemptReset.query
        .filter_by(
            user_id=attempt.user_id,
            quiz_id=quiz.id
        )
        .order_by(
            QuizAttemptReset.id.desc()
        )
        .first()
    )

    # Attempts up to this ID are historical.
    last_attempt_id = (
        latest_reset.last_attempt_id
        if latest_reset else 0
    )

    # Count only attempts made after the latest reset.
    attempts_used = (
        QuizAttempt.query
        .filter(
            QuizAttempt.user_id == attempt.user_id,
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.id > last_attempt_id
        )
        .count()
    )

    # Check whether the student has ever passed.
    already_passed = (
        QuizAttempt.query
        .filter_by(
            user_id=attempt.user_id,
            quiz_id=quiz.id,
            passed=True
        )
        .first()
        is not None
    )

    attempts_remaining = max(
        maximum_attempts - attempts_used,
        0
    )

    attempts_exhausted = (
        attempts_used >= maximum_attempts
        and not already_passed
    )

    return render_template(
        "admin/assessment_attempt_detail.html",
        attempt=attempt,
        quiz=quiz,
        answer_details=answer_details,
        percentage=percentage,
        student_history=student_history,
        maximum_attempts=maximum_attempts,
        attempts_used=attempts_used,
        attempts_remaining=attempts_remaining,
        attempts_exhausted=attempts_exhausted,
        already_passed=already_passed
    )


# ============================================================
# EXPORT ASSESSMENT ATTEMPTS TO CSV
# ============================================================

# =====================================================
# STUDENT WITHDRAWAL ELIGIBILITY
# =====================================================

def get_student_withdrawable_balance(
    student_id,
    exclude_withdrawal_id=None
):
    """
    Calculate student earnings available for withdrawal.

    Eligible income:
        lesson_completion_reward

    Deduct:
        subscription_payment
        paid student withdrawals
        pending and processing reservations

    Deposits and default wallet funds are excluded.
    """

    zero = Decimal("0.00")

    reward_transactions = (
        WalletTransaction.query
        .filter_by(
            user_id=student_id,
            transaction_type="lesson_completion_reward"
        )
        .filter(
            func.lower(WalletTransaction.status) == "completed"
        )
        .all()
    )

    subscription_transactions = (
        WalletTransaction.query
        .filter_by(
            user_id=student_id,
            transaction_type="subscription_payment"
        )
        .filter(
            func.lower(WalletTransaction.status) == "completed"
        )
        .all()
    )

    total_rewards = sum(
        (
            Decimal(str(transaction.amount or 0))
            for transaction in reward_transactions
            if Decimal(str(transaction.amount or 0)) > zero
        ),
        zero
    )

    total_subscription_spending = sum(
        (
            abs(Decimal(str(transaction.amount or 0)))
            for transaction in subscription_transactions
        ),
        zero
    )

    paid_withdrawals = (
        StudentWithdrawal.query
        .filter_by(student_id=student_id)
        .filter(
            func.lower(StudentWithdrawal.status) == "paid"
        )
        .all()
    )

    total_paid_withdrawals = sum(
        (
            Decimal(str(item.amount or 0))
            for item in paid_withdrawals
        ),
        zero
    )

    active_withdrawals_query = (
        StudentWithdrawal.query
        .filter(
            StudentWithdrawal.student_id == student_id,
            func.lower(StudentWithdrawal.status).in_(
                ["pending", "processing"]
            )
        )
    )

    if exclude_withdrawal_id is not None:
        active_withdrawals_query = (
            active_withdrawals_query.filter(
                StudentWithdrawal.id != exclude_withdrawal_id
            )
        )

    active_withdrawals = active_withdrawals_query.all()

    total_reserved = sum(
        (
            Decimal(str(item.amount or 0))
            for item in active_withdrawals
        ),
        zero
    )

    lifetime_eligible = max(
        zero,
        total_rewards
        - total_subscription_spending
        - total_paid_withdrawals
    )

    available = max(
        zero,
        lifetime_eligible - total_reserved
    )

    return {
        "total_rewards": total_rewards,
        "subscription_spending": total_subscription_spending,
        "total_paid_withdrawals": total_paid_withdrawals,
        "reserved": total_reserved,
        "lifetime_eligible": lifetime_eligible,
        "available": available
    }

# =====================================================
# STUDENT WITHDRAWAL REQUEST
# =====================================================

@app.route(
    "/student/withdrawals/request",
    methods=["POST"]
)
@login_required
def request_student_withdrawal():

    if (current_user.role or "").strip().lower() != "student":
        abort(403)

    try:
        raw_amount = request.form.get("amount", "").strip()

        try:
            amount = Decimal(raw_amount)
        except (InvalidOperation, TypeError, ValueError):
            flash("Enter a valid withdrawal amount.", "danger")
            return redirect(url_for("student_wallet"))

        if not amount.is_finite() or amount <= 0:
            flash("The withdrawal amount must be greater than zero.", "danger")
            return redirect(url_for("student_wallet"))

        if amount != amount.to_integral_value():
            flash("Withdrawal amounts must be whole RWF amounts.", "danger")
            return redirect(url_for("student_wallet"))

        amount = amount.quantize(Decimal("0.01"))

        payment_method = (
            request.form.get("payment_method", "").strip()
        )

        account_details = (
            request.form.get("account_details", "").strip()
        )

        request_note = (
            request.form.get("request_note", "").strip()
        )

        allowed_methods = {
            "MTN Mobile Money",
            "Airtel Money",
            "Bank Transfer"
        }

        if payment_method not in allowed_methods:
            flash("Select a valid payment method.", "danger")
            return redirect(url_for("student_wallet"))

        if not account_details or len(account_details) > 150:
            flash("Enter valid payment account details.", "danger")
            return redirect(url_for("student_wallet"))

        if len(request_note) > 1000:
            flash("Your withdrawal note is too long.", "danger")
            return redirect(url_for("student_wallet"))

        student = (
            User.query
            .filter_by(id=current_user.id)
            .with_for_update()
            .first()
        )

        if not student:
            abort(404)

        eligibility = get_student_withdrawable_balance(
            student.id
        )

        wallet_balance = Decimal(
            str(student.wallet_balance or 0)
        )

        if amount > eligibility["available"]:
            flash(
                "Your request exceeds your available eligible "
                f"lesson earnings of RWF "
                f"{eligibility['available']:,.0f}.",
                "danger"
            )
            return redirect(url_for("student_wallet"))

        if amount > wallet_balance:
            flash(
                "Your current wallet balance is insufficient "
                "for this withdrawal.",
                "danger"
            )
            return redirect(url_for("student_wallet"))

        withdrawal = StudentWithdrawal(
            student_id=student.id,
            amount=amount,
            payment_method=payment_method,
            account_details=account_details,
            request_note=request_note or None,
            status="pending"
        )

        db.session.add(withdrawal)
        db.session.commit()

        flash(
            "Your student withdrawal request has been submitted. "
            "Your wallet will only be debited after administrator approval "
            "and payment confirmation.",
            "success"
        )

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Student withdrawal request failed."
        )

        flash(
            "Unable to submit your withdrawal request. Please try again.",
            "danger"
        )

    return redirect(url_for("student_wallet"))

# =====================================================
# ADMINISTRATOR: UPDATE STUDENT WITHDRAWAL
# =====================================================

@app.route(
    "/admin/student-withdrawals/<int:withdrawal_id>/update",
    methods=["POST"]
)
@login_required
def admin_update_student_withdrawal(withdrawal_id):

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    try:
        new_status = (
            request.form.get("status", "").strip().lower()
        )

        payout_reference = (
            request.form.get("payout_reference", "").strip()
        )

        admin_note = (
            request.form.get("admin_note", "").strip()
        )

        if new_status not in ("processing", "paid", "rejected"):
            flash("Invalid student withdrawal status.", "danger")
            return redirect(url_for("admin_withdrawals"))

        withdrawal = (
            StudentWithdrawal.query
            .filter_by(id=withdrawal_id)
            .with_for_update()
            .first()
        )

        if not withdrawal:
            flash("Student withdrawal request was not found.", "danger")
            return redirect(url_for("admin_withdrawals"))

        old_status = (withdrawal.status or "").lower()

        if old_status not in ("pending", "processing"):
            flash(
                "This student withdrawal has already been finalized.",
                "warning"
            )
            return redirect(url_for("admin_withdrawals"))

        student = (
            User.query
            .filter_by(id=withdrawal.student_id)
            .with_for_update()
            .first()
        )

        if not student:
            raise ValueError("The student account was not found.")

        amount = Decimal(str(withdrawal.amount))

        if new_status == "paid":

            if not payout_reference:
                flash(
                    "Enter a payout reference before marking the "
                    "student withdrawal as paid.",
                    "danger"
                )
                return redirect(url_for("admin_withdrawals"))

            if len(payout_reference) > 150:
                flash("Payout reference is too long.", "danger")
                return redirect(url_for("admin_withdrawals"))

            if not admin_note or len(admin_note) > 1000:
                if len(admin_note) > 1000:
                    flash("Administrator note is too long.", "danger")
                    return redirect(url_for("admin_withdrawals"))

            eligibility = get_student_withdrawable_balance(
                student.id,
                exclude_withdrawal_id=withdrawal.id
            )

            if amount > eligibility["available"]:
                raise ValueError(
                    "This request can no longer be paid because "
                    "the student's eligible earnings are insufficient."
                )

            wallet_balance = Decimal(
                str(student.wallet_balance or 0)
            )

            if amount > wallet_balance:
                raise ValueError(
                    "The student's current wallet balance is insufficient. "
                    "The request has not been paid."
                )

            new_balance = wallet_balance - amount

            # Deduct only at the point of confirmed payment.
            student.wallet_balance = new_balance

            withdrawal.status = "paid"
            withdrawal.payout_reference = payout_reference
            withdrawal.paid_at = datetime.utcnow()

            # Record a separate student-wallet debit.
            transaction = WalletTransaction(
                user_id=student.id,
                amount=-amount,
                transaction_type="student_withdrawal",
                description=(
                    f"Student withdrawal #{withdrawal.id} "
                    f"paid through {withdrawal.payment_method}"
                ),
                status="completed",
                reference=f"STDW-{uuid4().hex[:24].upper()}",
                balance_after=new_balance
            )

            db.session.add(transaction)

        elif new_status == "processing":
            withdrawal.status = "processing"

        elif new_status == "rejected":
            withdrawal.status = "rejected"

        withdrawal.reviewed_by_id = current_user.id
        withdrawal.reviewed_at = datetime.utcnow()
        withdrawal.admin_note = admin_note or None
        withdrawal.updated_at = datetime.utcnow()

        db.session.commit()

        flash(
            f"Student withdrawal #{withdrawal.id} updated successfully.",
            "success"
        )

    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Student withdrawal update failed."
        )

        flash(
            "Unable to update the student withdrawal. Please try again.",
            "danger"
        )

    return redirect(url_for("admin_withdrawals"))

@app.route(
    "/admin/assessment-attempts/export",
    methods=["GET"]
)
@login_required
def assessment_attempts_export():

    assessment_admin_required()

    search = request.args.get("search", "").strip()
    course_id = request.args.get("course_id", "").strip()
    lesson_id = request.args.get("lesson_id", "").strip()
    quiz_id = request.args.get("quiz_id", "").strip()
    status = request.args.get("status", "").strip().lower()

    query = (
        db.session.query(QuizAttempt)
        .join(User, QuizAttempt.user_id == User.id)
        .join(Lesson, QuizAttempt.lesson_id == Lesson.id)
        .join(Course, Lesson.course_id == Course.id)
        .join(LessonQuiz, QuizAttempt.quiz_id == LessonQuiz.id)
    )

    if search:
        query = query.filter(
            or_(
                User.full_name.ilike(f"%{search}%"),
                User.email.ilike(f"%{search}%")
            )
        )

    if course_id.isdigit():
        query = query.filter(
            Lesson.course_id == int(course_id)
        )

    if lesson_id.isdigit():
        query = query.filter(
            QuizAttempt.lesson_id == int(lesson_id)
        )

    if quiz_id.isdigit():
        query = query.filter(
            QuizAttempt.quiz_id == int(quiz_id)
        )

    if status == "passed":
        query = query.filter(QuizAttempt.passed.is_(True))

    elif status == "failed":
        query = query.filter(QuizAttempt.passed.is_(False))

    attempts = query.order_by(
        QuizAttempt.created_at.desc()
    ).all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Attempt ID",
        "Student Name",
        "Student Email",
        "Course",
        "Lesson",
        "Assessment",
        "Score",
        "Correct Answers",
        "Total Questions",
        "Percentage",
        "Result",
        "Submission Date"
    ])

    for attempt in attempts:

        percentage = 0

        if attempt.total_questions:
            percentage = round(
                (attempt.correct_answers / attempt.total_questions) * 100,
                1
            )

        writer.writerow([
            attempt.id,
            attempt.student.full_name,
            attempt.student.email,
            attempt.lesson.course.title,
            attempt.lesson.title,
            attempt.lesson.quiz.title
                if hasattr(attempt.lesson, "quiz")
                and attempt.lesson.quiz else attempt.quiz_id,
            attempt.score,
            attempt.correct_answers,
            attempt.total_questions,
            percentage,
            "Passed" if attempt.passed else "Failed",
            attempt.created_at.strftime("%Y-%m-%d %H:%M:%S")
        ])

    response = Response(
        output.getvalue(),
        mimetype="text/csv"
    )

    response.headers["Content-Disposition"] = (
        "attachment; filename=smartlearn_assessment_attempts.csv"
    )

    return response
        
if __name__ == "__main__":

    print(
        "OPENAI API KEY LOADED:",
        bool(OPENAI_API_KEY)
    )

    print(
        "OPENAI MODEL:",
        OPENAI_MODEL
    )

    app.run(debug=True)   
    