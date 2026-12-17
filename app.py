

import os
import json
from werkzeug.security import generate_password_hash
import random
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
    Certificate,
    LessonStudy,
    LessonQuiz,
    QuizQuestion,
    CoinTransaction,
    QuizAttempt,
    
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

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return dashboard_redirect(current_user)

        if request.method == "POST":
            name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            grade = request.form.get("grade", "").strip()
            language = request.form.get("language", "en").strip()

            if not name or not email or not password:
                flash("Please complete all required fields.", "danger")
                return redirect(url_for("register"))

            if len(password) < 8:
                flash(
                    "Your password must contain at least 8 characters.",
                    "danger",
                )
                return redirect(url_for("register"))

            if grade not in [f"S{i}" for i in range(1, 7)]:
                flash("Please select a valid class.", "danger")
                return redirect(url_for("register"))

            if language not in ("en", "rw"):
                language = "en"

            existing_user = User.query.filter_by(
                email=email
            ).first()

            if existing_user:
                flash("This email is already registered.", "warning")
                return redirect(url_for("register"))

            user = User(
                full_name=name,
                email=email,
                grade=grade,
                language=language,
                role="student",
            )
            user.set_password(password)

            db.session.add(user)
            db.session.commit()

            login_user(user)

            flash("Welcome to SmartLearn Rwanda!", "success")
            return redirect(url_for("dashboard"))

        return render_template("auth/register.html")

    # --------------------------------------------------
    # LOGIN
    # --------------------------------------------------

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return dashboard_redirect(current_user)

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            user = User.query.filter_by(email=email).first()

            if user and user.check_password(password):
                login_user(user)

                target = request.args.get("next")

                if target and safe_next_url(target):
                    return redirect(target)

                return dashboard_redirect(user)

            flash("Incorrect email or password.", "danger")

        return render_template("auth/login.html")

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
        create_default_users()

    return app


app = create_app()

@app.route("/dashboard")
@login_required
def dashboard():

    # Redirect according to user role
    role = (current_user.role or "").strip().lower()

    if role in ("admin", "administrator"):
        return redirect(url_for("admin_dashboard"))

    if role == "teacher":
        return redirect(url_for("teacher_dashboard"))

    if role != "student":
        abort(403)

    # Courses assigned directly to this student
    assigned_courses = (
        Course.query
        .join(CourseAssignment)
        .filter(
            CourseAssignment.student_id == current_user.id,
            Course.is_published.is_(True)
        )
    )

    # Courses available to all students in the same grade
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

    # Get available course IDs
    course_ids = [course.id for course in courses]

    # Count total lessons
    total_lessons = (
        Lesson.query
        .filter(Lesson.course_id.in_(course_ids))
        .count()
        if course_ids else 0
    )

    # Count completed lessons
    completed_lessons = (
        Progress.query
        .join(Lesson, Progress.lesson_id == Lesson.id)
        .filter(
            Progress.user_id == current_user.id,
            Progress.completed.is_(True),
            Lesson.course_id.in_(course_ids)
        )
        .count()
        if course_ids else 0
    )

    # Calculate remaining lessons
    remaining_lessons = max(
        total_lessons - completed_lessons, 0
    )

    # Calculate learning progress
    progress_percent = (
        round((completed_lessons / total_lessons) * 100)
        if total_lessons > 0 else 0
    )

    # Get student's learning coins
    learning_coins = current_user.coins or 0

    # Get student's certificate, if already issued
    certificate = Certificate.query.filter_by(
        student_id=current_user.id
    ).first()

    # Display dashboard
    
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

    # Rewards and certificates
    learning_coins=learning_coins,
    certificate=certificate
)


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

    # =====================================================
    # SETTINGS
    # =====================================================

    REQUIRED_STUDY_SECONDS = 600
    MAX_HEARTBEAT_SECONDS = 20
    MAX_ALLOWED_INTERVAL = 30

    QUIZ_QUESTION_COUNT = 10
    QUIZ_PASS_PERCENTAGE = 70
    QUIZ_PASS_MARK = 7

    CERTIFICATE_REQUIRED_LESSONS = 10
    COINS_PER_COMPLETED_LESSON = 100

    # =====================================================
    # JSON HELPERS
    # =====================================================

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

    # =====================================================
    # REQUEST INFORMATION
    # =====================================================

    payload = request.get_json(silent=True) or {}

    action = ""

    if request.method == "POST":
        action = (
            request.form.get("action")
            or payload.get("action")
            or ""
        ).strip()

    # =====================================================
    # LOAD LESSON AND COURSE
    # =====================================================

    lesson_item = Lesson.query.get_or_404(lesson_id)
    course = Course.query.get_or_404(lesson_item.course_id)

    role = (current_user.role or "").strip().lower()

    # =====================================================
    # CHECK WHETHER TEACHER/ADMIN LINKED AN ASSESSMENT
    #
    # No automatic Lesson 9 assessment.
    # A checkpoint exists ONLY when LessonQuiz is linked
    # to this particular lesson through lesson_id.
    # =====================================================

    linked_lesson_quiz = LessonQuiz.query.filter_by(
        lesson_id=lesson_item.id
    ).first()

    is_quiz_checkpoint = linked_lesson_quiz is not None

    # =====================================================
    # LESSON POSITION
    # =====================================================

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

    # =====================================================
    # NEXT LESSON
    # =====================================================

    next_lesson = (
        course_lessons[lesson_position]
        if lesson_position < len(course_lessons)
        else None
    )

    next_lesson_url = (
        url_for("lesson", lesson_id=next_lesson.id)
        if next_lesson else None
    )

    # =====================================================
    # ACCESS CONTROL
    # =====================================================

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

        if (
            course.grade != current_user.grade
            and not assigned
        ):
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

    # =====================================================
    # STUDENT PROGRESS AND PREVIOUS LESSON REQUIREMENT
    # =====================================================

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
                    "Complete the previous lesson before continuing."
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

    # =====================================================
    # QUIZ SESSION KEY
    # =====================================================

    quiz_session_key = (
        f"checkpoint_quiz_{current_user.id}_{lesson_item.id}"
        if role == "student"
        else None
    )

    # =====================================================
    # LOAD TEACHER/ADMIN-LINKED QUIZ
    # =====================================================

    def load_lesson_quiz():

        if not is_quiz_checkpoint:
            return None

        # Use the quiz already linked to this lesson.
        # This function does not generate or assign quizzes.
        existing_quiz = linked_lesson_quiz

        if existing_quiz is None:
            return None

        question_count = QuizQuestion.query.filter_by(
            quiz_id=existing_quiz.id
        ).count()

        # Require 10 prepared questions.
        if question_count < QUIZ_QUESTION_COUNT:
            return None

        return existing_quiz

    # =====================================================
    # RANDOMIZE QUESTIONS AND ANSWER OPTIONS
    # =====================================================

    def prepare_randomized_quiz(quiz):

        all_questions = QuizQuestion.query.filter_by(
            quiz_id=quiz.id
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

    # =====================================================
    # RESTORE RANDOMIZED QUIZ
    # =====================================================

    def restore_randomized_quiz(quiz):

        if role != "student" or not quiz_session_key:
            return [], {}

        saved_mapping = session.get(quiz_session_key)

        if not isinstance(saved_mapping, dict):
            return [], {}

        randomized_questions = []
        verified_mapping = {}

        for question_id, option_mapping in saved_mapping.items():

            try:
                question_id = int(question_id)
            except (TypeError, ValueError):
                continue

            question = QuizQuestion.query.filter_by(
                id=question_id,
                quiz_id=quiz.id
            ).first()

            if question is None:
                continue

            if not isinstance(option_mapping, dict):
                continue

            if set(option_mapping.keys()) != {"A", "B", "C", "D"}:
                continue

            if set(option_mapping.values()) != {"A", "B", "C", "D"}:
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

            verified_mapping[str(question_id)] = option_mapping

        if len(randomized_questions) != QUIZ_QUESTION_COUNT:
            return [], {}

        return randomized_questions, verified_mapping

    # =====================================================
    # GET OR CREATE RANDOMIZED QUIZ
    # =====================================================

    def get_randomized_quiz(quiz):

        randomized_questions, answer_mapping = (
            restore_randomized_quiz(quiz)
        )

        if randomized_questions:
            return randomized_questions, answer_mapping

        randomized_questions, answer_mapping = (
            prepare_randomized_quiz(quiz)
        )

        if randomized_questions:
            session[quiz_session_key] = answer_mapping
            session.modified = True

        return randomized_questions, answer_mapping

    # =====================================================
    # CHECK WHETHER STUDENT PASSED LINKED ASSESSMENT
    # =====================================================

    def has_passed_checkpoint():

        if not is_quiz_checkpoint:
            return True

        return (
            QuizAttempt.query.filter_by(
                user_id=current_user.id,
                lesson_id=lesson_item.id,
                passed=True
            ).first()
            is not None
        )

    # =====================================================
    # UPDATE CERTIFICATE PROGRESS
    #
    # Counts completed lessons across ALL courses.
    # Any completed lesson with a linked quiz must have
    # at least one passed attempt.
    # =====================================================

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

        all_required_quizzes_passed = True

        completed_lessons = (
            Lesson.query.filter(
                Lesson.id.in_(completed_lesson_ids)
            ).all()
            if completed_lesson_ids
            else []
        )

        for completed_lesson in completed_lessons:

            linked_quiz = LessonQuiz.query.filter_by(
                lesson_id=completed_lesson.id
            ).first()

            # No linked assessment means no quiz requirement.
            if linked_quiz is None:
                continue

            passed_checkpoint = QuizAttempt.query.filter_by(
                user_id=current_user.id,
                lesson_id=completed_lesson.id,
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

    # =====================================================
    # COMPLETE LESSON AND AWARD 10 COINS ONLY ONCE
    # =====================================================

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

        if is_quiz_checkpoint and not has_passed_checkpoint():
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

        # Award 10 coins once only.
        current_user.coins = (
            int(current_user.coins or 0)
            + COINS_PER_COMPLETED_LESSON
        )

        db.session.add(
            CoinTransaction(
                user_id=current_user.id,
                amount=COINS_PER_COMPLETED_LESSON,
                description=f"Completed lesson: {lesson_item.title}"
            )
        )

        update_student_certificate()

        return "completed"

    # =====================================================
    # HANDLE POST REQUESTS
    # =====================================================

    if request.method == "POST":

        if role != "student":
            return json_error(
                "Only students can update lesson progress.",
                403
            )

        # =================================================
        # 1. STUDY TIMER HEARTBEAT
        # =================================================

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
                    assessment_unlocked=is_quiz_checkpoint,
                    can_complete=True,
                    quiz_required=is_quiz_checkpoint,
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
                    request.form.get(
                        "reading_position",
                        payload.get("reading_position", 0)
                    )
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

            # Assessment is available immediately when linked.
            assessment_unlocked = is_quiz_checkpoint

            checkpoint_passed = has_passed_checkpoint()

            # Lesson completion still requires the study timer.
            can_complete = (
                study_seconds >= REQUIRED_STUDY_SECONDS
                and (
                    not is_quiz_checkpoint
                    or checkpoint_passed
                )
            )

            return json_success(
                "Study progress saved.",
                completed=False,
                study_seconds=study_seconds,
                required_seconds=REQUIRED_STUDY_SECONDS,
                remaining_seconds=remaining_seconds,
                reading_position=study_record.reading_position,
                assessment_unlocked=assessment_unlocked,
                can_complete=can_complete,
                quiz_required=is_quiz_checkpoint,
                quiz_passed=checkpoint_passed
            )

        # =================================================
        # 2. SUBMIT TEACHER/ADMIN-LINKED ASSESSMENT
        # =================================================

        elif action == "submit_quiz":

            if not is_quiz_checkpoint:
                return json_error(
                    "There is no assessment linked to this lesson.",
                    403
                )

            # IMPORTANT:
            # There is deliberately NO 10-minute timer check here.
            # Students can take the linked assessment immediately.

            quiz = load_lesson_quiz()

            if quiz is None:
                return json_error(
                    "The assessment linked to this lesson must contain "
"at least 10 questions. Please contact your teacher.",
                    404
                )

            answer_mapping = session.get(quiz_session_key)

            if not isinstance(answer_mapping, dict):
                return json_error(
                    "Your assessment session has expired. "
                    "Refresh the page and try again.",
                    400
                )

            if len(answer_mapping) != QUIZ_QUESTION_COUNT:
                return json_error(
                    "The assessment session is invalid. "
                    "Please refresh the page.",
                    400
                )

            correct_answers = 0
            saved_answers = {}
            submitted_question_ids = set()

            answers_payload = payload.get("answers", {})

            if not isinstance(answers_payload, dict):
                answers_payload = {}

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
                    quiz_id=quiz.id
                ).first()

                if question is None:
                    return json_error(
                        "An assessment question could not be found.",
                        400
                    )

                submitted_question_ids.add(question_id_int)

                submitted_value = (
                    request.form.get(f"question_{question_id_int}")
                    or answers_payload.get(str(question_id_int))
                    or ""
                )

                selected_display = str(
                    submitted_value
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
                quiz_id=quiz.id,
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

                session.pop(quiz_session_key, None)
                session.modified = True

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

                can_complete = (
                    study_time_completed
                    and passed
                )

                if passed:

                    if completion_status == "completed":

                        message = (
                            f"Excellent! You scored {score}/10. "
                            "You passed, completed this lesson and "
                            "earned 10 learning coins."
                        )

                    elif completion_status == "already_completed":

                        message = (
                            f"You passed with {score}/10. "
                            "This lesson was already completed."
                        )

                    elif completion_status == "study_required":

                        message = (
                            f"Congratulations! You scored {score}/10 "
                            "and passed the assessment. Continue your "
                            "lesson study until you reach 10 minutes "
                            "to complete the lesson."
                        )

                    else:

                        message = (
                            f"You passed with {score}/10. "
                            "Your result has been saved."
                        )

                else:

                    message = (
                        f"You scored {score}/10. You need at least "
                        "14/10 (70%) to pass. You can try again."
                    )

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
                        can_complete=can_complete,
                        quiz_passed=passed,
                        study_seconds=study_seconds,
                        required_seconds=REQUIRED_STUDY_SECONDS,
                        remaining_seconds=max(
                            REQUIRED_STUDY_SECONDS - study_seconds,
                            0
                        ),
                        next_lesson_url=next_lesson_url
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
                        "Unable to save your assessment result. "
                        "Please try again.",
                        500
                    )

                flash(
                    "Unable to save your assessment result. "
                    "Please try again.",
                    "danger"
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        # =================================================
        # 3. COMPLETE LESSON
        # =================================================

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
                        "You must pass the assessment linked to this "
                        "lesson with at least 14/20 (70%) before "
                        "completing this lesson."
                    )

                    if wants_json_response():
                        return json_error(message, 400)

                    flash(message, "warning")

                else:

                    db.session.commit()

                    message = (
                        "Congratulations! Your lesson is complete "
                        "and you earned 10 learning coins."
                    )

                    if wants_json_response():
                        return json_success(
                            message,
                            completed=True,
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
                        "Unable to complete this lesson. "
                        "Please try again.",
                        500
                    )

                flash(
                    "Unable to complete this lesson. "
                    "Please try again.",
                    "danger"
                )

            return redirect(
                url_for("lesson", lesson_id=lesson_item.id)
            )

        return json_error(
            "Invalid lesson action.",
            400
        )

    # =====================================================
    # LOAD LINKED QUIZ FOR DISPLAY
    # =====================================================

    quiz = None
    quiz_questions = []
    quiz_attempts = []
    passed_attempt = None
    latest_attempt = None
    quiz_review = []
    quiz_status_message = None

    if role == "student" and is_quiz_checkpoint:

        quiz = load_lesson_quiz()

        if quiz:

            quiz_questions, answer_mapping = (
                get_randomized_quiz(quiz)
            )

            if not quiz_questions:
                quiz_status_message = (
                    "The assessment could not be prepared. "
                    "Please contact your teacher or administrator."
                )

        else:

            actual_question_count = QuizQuestion.query.filter_by(
                quiz_id=linked_lesson_quiz.id
            ).count()

            quiz_status_message = (
                f"The assessment linked to this lesson currently "
                f"contains {actual_question_count} questions. "
                f"It requires 20 questions before students can take it. "
                f"Please contact your teacher or administrator."
            )

        quiz_attempts = QuizAttempt.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).order_by(
            QuizAttempt.created_at.desc()
        ).all()

        passed_attempt = QuizAttempt.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id,
            passed=True
        ).order_by(
            QuizAttempt.created_at.desc()
        ).first()

        latest_attempt = (
            quiz_attempts[0]
            if quiz_attempts else None
        )

        # =================================================
        # QUIZ ANSWER REVIEW
        # =================================================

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

                    selected_text = {
                        "A": question.option_a,
                        "B": question.option_b,
                        "C": question.option_c,
                        "D": question.option_d
                    }.get(selected, "")

                    correct = (
                        question.correct_option or ""
                    ).strip().upper()

                    correct_text = {
                        "A": question.option_a,
                        "B": question.option_b,
                        "C": question.option_c,
                        "D": question.option_d
                    }.get(correct, "")

                    quiz_review.append({
                        "question": question,
                        "selected_answer": selected,
                        "selected_text": selected_text,
                        "correct_answer": correct,
                        "correct_text": correct_text,
                        "is_correct": selected == correct
                    })

            except (
                TypeError,
                ValueError,
                json.JSONDecodeError
            ):

                current_app.logger.exception(
                    "Could not load submitted quiz answers."
                )

    # =====================================================
    # STUDY INFORMATION
    # =====================================================

    progress = (
        Progress.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()
        if role == "student" else None
    )

    study_record = (
        LessonStudy.query.filter_by(
            user_id=current_user.id,
            lesson_id=lesson_item.id
        ).first()
        if role == "student" else None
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

    # =====================================================
    # ASSESSMENT UNLOCK AND LESSON COMPLETION
    # =====================================================

    # A linked assessment is available immediately.
    # The 10-minute timer applies to lesson completion only.
    assessment_unlocked = (
        is_quiz_checkpoint or completed
    )

    can_complete = (
        study_seconds >= REQUIRED_STUDY_SECONDS
        and (
            not is_quiz_checkpoint
            or quiz_passed
        )
    )

    if completed:
        assessment_unlocked = is_quiz_checkpoint
        can_complete = True

    # =====================================================
    # CERTIFICATE PROGRESS
    # =====================================================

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

    # =====================================================
    # CLEAN LESSON CONTENT
    # =====================================================

    lesson_content = lesson_item.content or ""

    lesson_content = lesson_content.replace(
        "",
        "•"
    )

    # =====================================================
    # DISPLAY LESSON
    # =====================================================

    return render_template(
        "lesson.html",

        lesson=lesson_item,
        lesson_content=lesson_content,
        course=course,

        # Lesson position
        lesson_position=lesson_position,
        is_quiz_checkpoint=is_quiz_checkpoint,
        quiz_required=is_quiz_checkpoint,

        # Next lesson
        next_lesson=next_lesson,
        next_lesson_url=next_lesson_url,

        # Completion
        progress=progress,
        completed=completed,

        # Timer
        study_seconds=study_seconds,
        required_study_seconds=REQUIRED_STUDY_SECONDS,
        reading_position=reading_position,
        can_complete=can_complete,

        # Assessment unlock
        assessment_unlocked=assessment_unlocked,

        # Quiz
        quiz=quiz,
        quiz_questions=quiz_questions,
        quiz_attempts=quiz_attempts,
        passed_attempt=passed_attempt,
        latest_attempt=latest_attempt,
        quiz_review=quiz_review,
        quiz_status_message=quiz_status_message,
        quiz_passed=quiz_passed,

        # Quiz settings
        quiz_pass_mark=QUIZ_PASS_MARK,
        quiz_pass_percentage=QUIZ_PASS_PERCENTAGE,
        quiz_question_count=QUIZ_QUESTION_COUNT,

        # Certificate
        certificate_progress=certificate_progress,
        certificate_required=CERTIFICATE_REQUIRED_LESSONS,
        certificate=certificate
    )




@app.route(
    "/admin/wallet-deposits/<int:deposit_id>/approve",
    methods=["POST"]
)
@login_required
def approve_wallet_deposit(deposit_id):

    # Only administrators can approve deposits.
    role = (current_user.role or "").strip().lower()

    if role not in ["admin", "administrator"]:
        abort(403)

    deposit = WalletDeposit.query.get_or_404(deposit_id)

    # Prevent duplicate wallet credit.
    status = (deposit.status or "").strip().lower()

    if status == "approved":
        flash("This deposit has already been approved.", "info")
        return redirect(url_for("admin_wallet_deposits"))

    if status != "pending":
        flash("Only pending deposits can be approved.", "warning")
        return redirect(url_for("admin_wallet_deposits"))

    try:
        # Get the student who submitted the deposit.
        student = User.query.get(deposit.user_id)

        if student is None:
            flash(
                "The student associated with this deposit was not found.",
                "danger"
            )
            return redirect(url_for("admin_wallet_deposits"))

        # Validate deposit amount.
        amount = Decimal(str(deposit.amount or "0"))

        if not amount.is_finite() or amount <= Decimal("0"):
            flash(
                "Invalid deposit amount. The wallet was not credited.",
                "danger"
            )
            return redirect(url_for("admin_wallet_deposits"))

        # Read current wallet balance.
        current_balance = Decimal(
            str(student.wallet_balance or "0")
        )

        if not current_balance.is_finite():
            raise InvalidOperation("Invalid existing wallet balance.")

        # Credit the student's wallet.
        new_balance = current_balance + amount
        student.wallet_balance = new_balance

        # Mark the deposit as approved.
        deposit.status = "approved"

        # Record the administrator who approved it if the field exists.
        if hasattr(deposit, "reviewed_by_id"):
            deposit.reviewed_by_id = current_user.id

        # Save wallet balance and deposit status together.
        db.session.commit()

        flash(
            f"Deposit of {amount:,.0f} RWF approved successfully. "
            f"New wallet balance: {new_balance:,.0f} RWF.",
            "success"
        )

    except (InvalidOperation, ValueError, TypeError):
        db.session.rollback()
        current_app.logger.exception(
            "Invalid wallet deposit amount or wallet balance."
        )
        flash(
            "Invalid deposit amount or wallet balance. "
            "The wallet was not updated.",
            "danger"
        )

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Wallet deposit approval failed."
        )
        flash(
            "Could not approve the deposit or update the wallet.",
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

    if (current_user.role or "").strip().lower() not in (
        "admin", "administrator"
    ):
        abort(403)

    requests_list = RewardRequest.query.order_by(
        RewardRequest.created_at.desc()
    ).all()

    return render_template(
        "admin/reward_requests.html",
        reward_requests=requests_list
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
    # GENERAL STATISTICS
    # =====================================================

    total_students = User.query.filter(
        db.func.lower(User.role) == "student"
    ).count()

    total_teachers = User.query.filter(
        db.func.lower(User.role) == "teacher"
    ).count()

    total_courses = Course.query.count()
    total_lessons = Lesson.query.count()

    # =====================================================
    # TEACHER COMMUNICATION CENTRE
    # =====================================================

    teachers = User.query.filter(
        db.func.lower(User.role) == "teacher"
    ).order_by(
        User.full_name.asc()
    ).all()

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
    # APPROVED SUBSCRIPTION REVENUE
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
    # WITHDRAWAL TOTALS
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
    # AVAILABLE PLATFORM BALANCE
    # =====================================================

    available_balance = max(
        Decimal("0"),
        total_verified_revenue
        - total_withdrawn
        - reserved_withdrawals
    )

    # =====================================================
    # COIN STATISTICS
    # =====================================================

    total_coins = db.session.query(
        db.func.coalesce(
            db.func.sum(User.coins), 0
        )
    ).filter(
        db.func.lower(User.role) == "student"
    ).scalar()

    students_with_coins = User.query.filter(
        db.func.lower(User.role) == "student",
        User.coins > 0
    ).count()

    total_coins_earned = db.session.query(
        db.func.coalesce(
            db.func.sum(CoinTransaction.amount), 0
        )
    ).filter(
        CoinTransaction.amount > 0,
        CoinTransaction.user_id.in_(
            db.session.query(User.id).filter(
                db.func.lower(User.role) == "student"
            )
        )
    ).scalar()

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
    # LESSON COMPLETION WALLET REWARDS
    # 100 RWF FOR EACH REWARDED LESSON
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

    # Number of successful lesson reward transactions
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

    # Include students who have not earned rewards yet.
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
        .filter(
            db.func.lower(User.role) == "student"
        )
        .order_by(
            User.full_name.asc()
        )
        .all()
    )

    # Recent lesson reward transactions.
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
    # AUTOMATIC COURSE COMPLETION STATISTICS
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
            rejected_count,
        ],
    }

    # =====================================================
    # STUDENTS BY CLASS CHART
    # =====================================================

    grade_labels = [f"S{i}" for i in range(1, 7)]

    grade_values = [
        User.query.filter(
            db.func.lower(User.role) == "student",
            User.grade == grade,
        ).count()
        for grade in grade_labels
    ]

    grade_chart = {
        "labels": grade_labels,
        "values": grade_values,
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

        # Teacher communication
        teachers=teachers,

        # Subscription statistics
        pending_count=pending_count,
        approved_count=approved_count,
        rejected_count=rejected_count,

        # Financial management
        total_verified_revenue=total_verified_revenue,
        total_withdrawn=total_withdrawn,
        reserved_withdrawals=reserved_withdrawals,
        available_balance=available_balance,

        # Records
        users=users,
        courses=courses,
        pending_subscriptions=pending_subscriptions,

        # Charts
        subscription_chart=subscription_chart,
        grade_chart=grade_chart,

        # Coin statistics
        total_coins=total_coins,
        total_coins_earned=total_coins_earned,
        students_with_coins=students_with_coins,

        # Reward management
        reward_requests=reward_requests,
        pending_reward_count=pending_reward_count,
        approved_reward_count=approved_reward_count,
        rejected_reward_count=rejected_reward_count,

        # Lesson completion wallet rewards
        total_lesson_rewards=total_lesson_rewards,
        total_rewarded_lessons=total_rewarded_lessons,
        student_reward_rows=student_reward_rows,
        lesson_reward_transactions=lesson_reward_transactions,

        # Course completion
        course_completions=course_completions,
        total_completed_courses=total_completed_courses,

        # Automatic enrollment
        total_automatic_enrollments=total_automatic_enrollments,
        total_active_enrollments=total_active_enrollments,
    )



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
            url_for("admin_dashboard") + "#revenue-management"
        )

    # Platform withdrawals are whole RWF amounts.
    if not amount.is_integer():
        flash("Enter a whole RWF amount.", "danger")
        return redirect(
            url_for("admin_dashboard") + "#revenue-management"
        )

    amount = int(amount)

    # 4. Validate payment method
    if method not in allowed_methods:
        flash("Select a valid withdrawal method.", "danger")
        return redirect(
            url_for("admin_dashboard") + "#revenue-management"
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
                url_for("admin_dashboard") + "#revenue-management"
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
        url_for("admin_dashboard") + "#revenue-management"
    )

@app.route(
    "/admin/withdrawals/<int:withdrawal_id>/update",
    methods=["POST"]
)
def check_student_certificate(student_id):
    completed_count = (
        db.session.query(
            db.func.count(db.distinct(Progress.lesson_id))
        )
        .filter(
            Progress.user_id == student_id,
            Progress.completed.is_(True)
        )
        .scalar()
    ) or 0

    if completed_count < 10:
        return None

    certificate = Certificate.query.filter_by(
    student_id=current_user.id
).first()

    if certificate:
        certificate.completed_lessons = completed_count
        db.session.commit()
        return certificate

    certificate = Certificate(
        student_id=student_id,
        completed_lessons=completed_count,
        certificate_number=f"SLR-{datetime.utcnow():%Y%m%d}-{uuid4().hex[:8].upper()}"
    )

    db.session.add(certificate)
    db.session.commit()

    return certificate
def check_student_certificate(student_id):
    required_lessons = 10

    # Count all completed lessons across all courses.
    completed_count = (
        db.session.query(
            db.func.count(db.distinct(Progress.lesson_id))
        )
        .filter(
            Progress.user_id == student_id,
            Progress.completed.is_(True)
        )
        .scalar()
    ) or 0

    if completed_count < required_lessons:
        return None

    # Check whether the student already has a certificate.
    certificate = Certificate.query.filter_by(
        student_id=student_id
    ).first()

    if certificate:
        certificate.completed_lessons = completed_count
        db.session.commit()
        return certificate

    # Get a valid course ID associated with a completed lesson.
    course_id = (
        db.session.query(Lesson.course_id)
        .join(Progress, Progress.lesson_id == Lesson.id)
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

    # Fallback: use an existing course if no completed lesson has a course ID.
    if course_id is None:
        course = Course.query.order_by(Course.id.asc()).first()
        if course:
            course_id = course.id

    if course_id is None:
        current_app.logger.error(
            "Cannot issue certificate: no valid course found for student %s.",
            student_id
        )
        return None

    # Create the certificate.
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


@app.route(
    "/admin/withdrawals/<int:withdrawal_id>/update",
    methods=["POST"]
)
@login_required
def admin_update_withdrawal(withdrawal_id):

    role = (current_user.role or "").strip().lower()

    if role not in ("admin", "administrator"):
        abort(403)

    withdrawal = db.session.get(
    Withdrawal,
    withdrawal_id
)

    if not withdrawal:
        abort(404)

    new_status = request.form.get("status", "").strip().lower()
    payout_reference = request.form.get(
        "payout_reference", ""
    ).strip()

    allowed_statuses = [
        "processing",
        "paid",
        "rejected"
    ]

    if new_status not in allowed_statuses:
        flash("Invalid withdrawal status.", "danger")
        return redirect(url_for("admin_dashboard") + "#revenue-management")

    if withdrawal.status not in ("pending", "processing"):
        flash("This withdrawal has already been finalized.", "warning")
        return redirect(url_for("admin_dashboard") + "#revenue-management")

    if new_status == "paid" and not payout_reference:
        flash(
            "Enter the verified payout transaction reference before marking Paid.",
            "danger"
        )
        return redirect(url_for("admin_dashboard") + "#revenue-management")

    # A paid status is a record of a transfer already completed
    # outside SmartLearn, not an instruction to transfer money.
    try:
        withdrawal.status = new_status
        withdrawal.processed_by_id = current_user.id

        if new_status == "paid":
            withdrawal.payout_reference = payout_reference
            withdrawal.processed_at = datetime.utcnow()

        elif new_status == "rejected":
            withdrawal.processed_at = datetime.utcnow()

        db.session.commit()

        flash(
            f"Withdrawal status updated to {new_status.title()}.",
            "success"
        )

    except Exception:
        db.session.rollback()
        app.logger.exception("Withdrawal update failed")
        flash("Could not update the withdrawal.", "danger")

    return redirect(url_for("admin_dashboard") + "#revenue-management")  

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

        # Require confirmation
        if request.form.get("confirm_reset") != "yes":
            flash(
                "Please confirm the learning data reset.",
                "warning"
            )
            return redirect(url_for("reset_learning_data"))

        try:
            # -----------------------------------------
            # DELETE LEARNING AND REWARD RECORDS
            # -----------------------------------------

            deleted_counts = {}

            models_to_clear = [
                ("Progress records", Progress),
                ("Course completions", CourseCompletion),
                ("Certificates", Certificate),
                ("Coin transactions", CoinTransaction),
                ("Quiz rewards", QuizReward),
                ("Reward requests", RewardRequest),
                ("AI tutor messages", AITutorMessage)
            ]

            for model_name, model in models_to_clear:
                deleted_counts[model_name] = (
                    model.query.delete(synchronize_session=False)
                )

            # -----------------------------------------
            # RESET STUDENT COINS
            # -----------------------------------------

            updated_students = User.query.filter(
                db.func.lower(User.role) == "student"
            ).update(
                {User.coins: 0},
                synchronize_session=False
            )

            # -----------------------------------------
            # SAVE DATABASE CHANGES
            # -----------------------------------------

            db.session.commit()

            total_deleted = sum(deleted_counts.values())

            flash(
                f"Learning data reset successfully! "
                f"{total_deleted} records deleted and "
                f"{updated_students} student coin balances reset to zero.",
                "success"
            )

            # Log reset statistics
            app.logger.info(
                "Learning data reset completed by admin ID %s. "
                "Deleted records: %s. Students updated: %s",
                current_user.id,
                deleted_counts,
                updated_students
            )

        except Exception as e:

            # Cancel all changes if an error occurs
            db.session.rollback()

            app.logger.exception(
                "LEARNING DATA RESET FAILED"
            )

            # Display the actual error to the administrator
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
        user.fullname = request.form.get("fullname", "").strip()
        user.email = request.form.get("email", "").strip()
        user.role = request.form.get("role", "").strip()

        if not user.fullname or not user.email or not user.role:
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
    

    # Get all published courses.
    courses = Course.query.filter_by(
        is_published=True
    ).order_by(
        Course.grade,
        Course.subject,
        Course.title,
    ).all()

    # Total published courses.
    total_courses = Course.query.filter_by(
        is_published=True
    ).count()

    # Total lessons in published courses.
    total_lessons = (
        Lesson.query
        .join(Course, Lesson.course_id == Course.id)
        .filter(Course.is_published.is_(True))
        .count()
    )

    # Total registered students.
    total_students = User.query.filter_by(
        role="student"
    ).count()

    # Total completed lessons.
    completed_lessons = Progress.query.filter_by(
        completed=True
    ).count()

    # Retrieve recent activity using database joins.
    # This avoids using record.user, which does not exist
    # in your Progress model.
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

    # Convert query results into dictionaries for the template.
    recent_progress = []

    for progress, student_name, lesson_title, course_title in progress_rows:
        recent_progress.append({
            "completed": progress.completed,
            "completed_at": progress.completed_at,
            "student_name": student_name or "Student",
            "lesson_title": lesson_title or "Untitled lesson",
            "course_title": course_title or "Untitled course",
        })

    # Course distribution by grade.
    grade_labels = [f"S{i}" for i in range(1, 7)]

    grade_values = [
        Course.query.filter_by(
            grade=grade,
            is_published=True,
        ).count()
        for grade in grade_labels
    ]

    course_chart = {
        "labels": grade_labels,
        "values": grade_values,
    }

    return render_template(
        "teacher/dashboard.html",
        courses=courses,
        total_courses=total_courses,
        total_lessons=total_lessons,
        total_students=total_students,
        completed_lessons=completed_lessons,
        recent_progress=recent_progress,
        course_chart=course_chart,
    )
    

@app.route("/teacher/registered-students", methods=["GET"])
@login_required
def teacher_registered_students():

    if current_user.role not in ["teacher", "admin", "administrator"]:
        abort(403)

    students = User.query.filter_by(
        role="student"
    ).order_by(User.full_name.asc()).all()

    registered_students = []

    for student in students:

        assignments = CourseAssignment.query.filter_by(
            student_id=student.id
        ).all()

        course_ids = list({
            assignment.course_id
            for assignment in assignments
        })

        courses = Course.query.filter(
            Course.id.in_(course_ids)
        ).all() if course_ids else []

        lessons = Lesson.query.filter(
            Lesson.course_id.in_(course_ids)
        ).all() if course_ids else []

        lesson_ids = [lesson.id for lesson in lessons]

        total_lessons = len(lesson_ids)

        completed_lessons = 0

        if lesson_ids:
            completed_lessons = (
                db.session.query(
                    db.func.count(
                        db.func.distinct(Progress.lesson_id)
                    )
                )
                .filter(
                    Progress.user_id == student.id,
                    Progress.lesson_id.in_(lesson_ids),
                    Progress.completed.is_(True)
                )
                .scalar() or 0
            )

        if total_lessons == 0 or completed_lessons == 0:
            learning_status = "Not Started"

        elif completed_lessons >= total_lessons:
            learning_status = "Completed"

        else:
            learning_status = "In Progress"

        registered_students.append({
            "id": student.id,
            "full_name": student.full_name,
            "email": student.email,
            "grade": student.grade or "Not assigned",
            "created_at": student.created_at,
            "courses": [course.title for course in courses],
            "completed_lessons": completed_lessons,
            "total_lessons": total_lessons,
            "learning_status": learning_status
        })

    return render_template(
        "teacher/registered_students.html",
        registered_students=registered_students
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

    if get_user_role() != "student":
        abort(403)

    # Get the student's wallet transactions
    wallet_transactions = (
        WalletTransaction.query
        .filter_by(user_id=current_user.id)
        .order_by(WalletTransaction.created_at.desc())
        .all()
    )

    # Get the student's wallet deposit requests
    wallet_deposits = (
        WalletDeposit.query
        .filter_by(user_id=current_user.id)
        .order_by(WalletDeposit.created_at.desc())
        .all()
    )

    return render_template(
        "student/wallet.html",
        wallet_balance=current_user.wallet_balance or 0,
        wallet_deposits=wallet_deposits,
        wallet_transactions=wallet_transactions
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

# ==========================================================
# ADMIN PASSWORD MANAGEMENT
# Only admin and administrator can access this feature.
# ==========================================================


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

    if len(password) < 12:
        flash(
            "Password must contain at least 12 characters.",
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
    