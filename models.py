
from datetime import datetime

from uuid import uuid4
from flask import current_app
from decimal import Decimal
from werkzeug.security import (
    generate_password_hash,
    check_password_hash,
)

from flask_login import UserMixin
from extensions import db, login_manager


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    full_name = db.Column(
        db.String(120),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    # =========================================
    # USER ROLE
    # =========================================

    role = db.Column(
        db.String(20),
        default="student",
        nullable=False
    )

    # =========================================
    # ACCOUNT APPROVAL MANAGEMENT
    # =========================================

    account_status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
        server_default="approved",
        index=True
    )

    # =========================================
    # STUDENT CLASS AND LANGUAGE
    # =========================================

    grade = db.Column(
        db.String(10),
        nullable=True
    )

    language = db.Column(
        db.String(10),
        default="en"
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    # =========================================
    # LEARNING REWARDS
    # =========================================

    coins = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    # =========================================
    # STUDENT WALLET BALANCE (RWF)
    # =========================================

    wallet_balance = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=Decimal("500.00"),
        server_default="500.00"
    )

    # =========================================
    # STUDENT SUBSCRIPTIONS
    # =========================================

    subscriptions = db.relationship(
        "Subscription",
        backref="student",
        lazy=True,
        cascade="all, delete-orphan"
    )

    # =========================================
    # STUDENT LEARNING PROGRESS
    # =========================================

    progress_records = db.relationship(
        "Progress",
        backref="student",
        lazy=True,
        cascade="all, delete-orphan"
    )

    # =========================================
    # COIN TRANSACTIONS
    # =========================================

    coin_transactions = db.relationship(
        "CoinTransaction",
        backref="student",
        lazy=True,
        cascade="all, delete-orphan"
    )

    # =========================================
    # COURSE ASSIGNMENTS
    # =========================================

    course_assignments = db.relationship(
        "CourseAssignment",
        foreign_keys="CourseAssignment.student_id",
        back_populates="student",
        lazy=True,
        cascade="all, delete-orphan"
    )

    # =========================================
    # PASSWORD MANAGEMENT
    # =========================================

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(
            self.password_hash,
            password
        )

    # =========================================
    # ACCOUNT STATUS DISPLAY
    # =========================================

    @property
    def is_approved(self):
        return self.account_status == "approved"

    # =========================================
    # SUBSCRIPTION ACCESS
    # =========================================

    @property
    def has_access(self):
        now = datetime.utcnow()

        return any(
            sub.status == "approved"
            and sub.end_date is not None
            and sub.end_date > now
            for sub in self.subscriptions
        )

    # =========================================
    # WALLET DISPLAY
    # =========================================

    @property
    def formatted_wallet_balance(self):
        return f"{self.wallet_balance or 0:,.0f} RWF"


# =============================================
# FLASK-LOGIN USER LOADER
# =============================================

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Course(db.Model):
    __tablename__ = "course"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    subject = db.Column(db.String(100), nullable=False)
    grade = db.Column(db.String(10), nullable=False)
    language = db.Column(db.String(10), default="en")
    image = db.Column(db.String(255))
    is_published = db.Column(db.Boolean, default=True)

    # Course lessons
    # This creates Lesson.course automatically.
    lessons = db.relationship(
        "Lesson",
        backref="course",
        cascade="all, delete-orphan",
        lazy=True
    )

    # Student assignments
    student_assignments = db.relationship(
        "CourseAssignment",
        back_populates="course",
        lazy=True,
        cascade="all, delete-orphan"
    )


# =====================================================
# COURSE ASSIGNMENT MODEL
# =====================================================

class CourseAssignment(db.Model):
    __tablename__ = "course_assignments"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course.id"),
        nullable=False
    )

    assigned_by = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True
    )

    assigned_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        back_populates="course_assignments"
    )

    course = db.relationship(
        "Course",
        back_populates="student_assignments"
    )

    admin = db.relationship(
        "User",
        foreign_keys=[assigned_by]
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "course_id",
            name="unique_student_course_assignment"
        ),
    )


# =====================================================
# LESSON MODEL
# =====================================================

class Lesson(db.Model):
    __tablename__ = "lessons"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(150),
        nullable=False
    )

    content = db.Column(
        db.Text,
        nullable=False
    )

    video_url = db.Column(
        db.String(500),
        nullable=True
    )

    # Optional image uploaded for this lesson
    image = db.Column(
        db.String(255),
        nullable=True
    )

    lesson_code = db.Column(
        db.String(30),
        unique=True,
        nullable=True,
        index=True
    )

    order_number = db.Column(
        db.Integer,
        nullable=False,
        default=1
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course.id"),
        nullable=False,
        index=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    # Do not define another course relationship here.
    # Course.lessons already creates Lesson.course.

    def __repr__(self):
        return f"<Lesson {self.title}>"

# =====================================================
# SUBSCRIPTION MODEL
# =====================================================

# =====================================================
# STUDENT-TEACHER SUPPORT REQUESTS
# =====================================================

class TeacherSupportRequest(db.Model):
    __tablename__ = "teacher_support_requests"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    teacher_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    lesson_id = db.Column(
        db.Integer,
        db.ForeignKey("lessons.id"),
        nullable=True,
        index=True
    )

    question = db.Column(
        db.Text,
        nullable=False
    )

    teacher_response = db.Column(
        db.Text,
        nullable=True
    )

    status = db.Column(
        db.String(30),
        default="pending",
        nullable=False,
        index=True
    )
    # pending, answered, closed

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref(
            "teacher_support_requests",
            lazy=True
        )
    )

    teacher = db.relationship(
        "User",
        foreign_keys=[teacher_id],
        backref=db.backref(
            "received_support_requests",
            lazy=True
        )
    )

    lesson = db.relationship(
        "Lesson",
        backref=db.backref(
            "support_requests",
            lazy=True
        )
    )


# =====================================================
# GOOGLE MEET VIDEO SUPPORT
# =====================================================
class SmartMessage(db.Model):
    __tablename__ = "smart_messages"

    id = db.Column(db.Integer, primary_key=True)

    sender_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    recipient_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    body = db.Column(db.Text, nullable=False)

    is_read = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False,
        index=True
    )

    sender = db.relationship(
        "User",
        foreign_keys=[sender_id]
    )

    recipient = db.relationship(
        "User",
        foreign_keys=[recipient_id]
    )

    def __repr__(self):
        return f"<SmartMessage {self.id}>"
class VideoMeeting(db.Model):
    __tablename__ = "video_meetings"

    id = db.Column(db.Integer, primary_key=True)

    support_request_id = db.Column(
        db.Integer,
        db.ForeignKey("teacher_support_requests.id"),
        nullable=True,
        index=True
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    teacher_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    scheduled_at = db.Column(
        db.DateTime,
        nullable=True
    )

    meet_url = db.Column(
        db.String(500),
        nullable=True
    )

    status = db.Column(
        db.String(30),
        default="pending",
        nullable=False,
        index=True
    )
    # pending, approved, rejected, completed, cancelled

    teacher_note = db.Column(
        db.Text,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    support_request = db.relationship(
        "TeacherSupportRequest",
        backref=db.backref(
            "video_meetings",
            lazy=True
        )
    )

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref(
            "requested_video_meetings",
            lazy=True
        )
    )

    teacher = db.relationship(
        "User",
        foreign_keys=[teacher_id],
        backref=db.backref(
            "teacher_video_meetings",
            lazy=True
        )
    )

class Subscription(db.Model):
    __tablename__ = "subscriptions"

    id = db.Column(db.Integer, primary_key=True)

    plan = db.Column(db.String(30), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    payment_reference = db.Column(db.String(120))

    status = db.Column(
        db.String(20),
        default="pending"
    )

    start_date = db.Column(db.DateTime)
    end_date = db.Column(db.DateTime)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )


# =====================================================
# PROGRESS MODEL
# =====================================================

class Progress(db.Model):
    __tablename__ = "progress"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    completed = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    completed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    # IMPORTANT: Correct table name is lessons, not lesson.
    lesson_id = db.Column(
        db.Integer,
        db.ForeignKey("lessons.id"),
        nullable=False,
        index=True
    )

    # Lesson relationship
    # This creates Lesson.progress_records.
    lesson = db.relationship(
        "Lesson",
        backref=db.backref(
            "progress_records",
            lazy=True
        )
    )

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "lesson_id",
            name="unique_student_lesson_progress"
        ),
    )

    def __repr__(self):
        return (
            f"<Progress User={self.user_id} "
            f"Lesson={self.lesson_id} "
            f"Completed={self.completed}>"
        )


# =====================================================
# COIN TRANSACTION MODEL
# =====================================================

class CoinTransaction(db.Model):
    __tablename__ = "coin_transactions"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    amount = db.Column(
        db.Integer,
        nullable=False
    )

    description = db.Column(
        db.String(255)
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# =====================================================
# AI TUTOR MESSAGES
# =====================================================

class AITutorMessage(db.Model):
    __tablename__ = "ai_tutor_messages"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course.id"),
        nullable=False,
        index=True
    )

    role = db.Column(
        db.String(20),
        nullable=False
    )

    content = db.Column(
        db.Text,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )


# =====================================================
# REWARD REQUEST MODEL
# =====================================================

class RewardRequest(db.Model):
    __tablename__ = "reward_requests"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    reward_name = db.Column(
        db.String(150),
        nullable=False
    )

    coins_requested = db.Column(
        db.Integer,
        nullable=False
    )

    reason = db.Column(db.Text)

    status = db.Column(
        db.String(20),
        default="pending",
        nullable=False
    )

    admin_note = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    reviewed_at = db.Column(db.DateTime)

    reviewed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True
    )

    student = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref(
            "reward_requests",
            lazy=True
        )
    )

    reviewer = db.relationship(
        "User",
        foreign_keys=[reviewed_by_id]
    )


# =====================================================
# AUTOMATIC COURSE ENROLLMENT
# =====================================================

class CourseEnrollment(db.Model):
    __tablename__ = "course_enrollments"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course.id"),
        nullable=False
    )

    status = db.Column(
        db.String(30),
        default="active",
        nullable=False
    )

    enrollment_type = db.Column(
        db.String(30),
        default="automatic",
        nullable=False
    )

    enrolled_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "course_id",
            name="unique_student_course_enrollment"
        ),
    )

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref(
            "enrollments",
            lazy=True
        )
    )

    course = db.relationship(
        "Course",
        foreign_keys=[course_id],
        backref=db.backref(
            "enrollments",
            lazy=True
        )
    )


# =====================================================
# COURSE COMPLETION RECORD
# =====================================================

class CourseCompletion(db.Model):
    __tablename__ = "course_completions"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course.id"),
        nullable=False
    )

    completed_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "course_id",
            name="unique_student_course_completion"
        ),
    )

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref(
            "course_completions",
            lazy=True
        )
    )

    course = db.relationship(
        "Course",
        foreign_keys=[course_id],
        backref=db.backref(
            "completion_records",
            lazy=True
        )
    )


# =====================================================
# PLATFORM WITHDRAWAL MODEL
# =====================================================

class PlatformWithdrawal(db.Model):
    __tablename__ = "platform_withdrawals"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    # Amount in Rwandan francs
    amount = db.Column(
        db.Integer,
        nullable=False
    )

    method = db.Column(
        db.String(40),
        nullable=False
    )

    status = db.Column(
        db.String(20),
        default="pending",
        nullable=False
    )

    payout_reference = db.Column(
        db.String(150)
    )

    note = db.Column(db.Text)

    requested_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    processed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    processed_at = db.Column(db.DateTime)

    requested_by = db.relationship(
        "User",
        foreign_keys=[requested_by_id]
    )

    processed_by = db.relationship(
        "User",
        foreign_keys=[processed_by_id]
    )


# =====================================================
# WITHDRAWAL MODEL
# =====================================================

class Withdrawal(db.Model):
    __tablename__ = "withdrawals"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    amount = db.Column(
        db.Float,
        nullable=False
    )

    method = db.Column(
        db.String(50),
        nullable=False
    )

    note = db.Column(
        db.Text,
        nullable=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending"
    )

    payout_reference = db.Column(
        db.String(150),
        nullable=True
    )

    requested_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    reviewed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    requested_by = db.relationship(
        "User",
        foreign_keys=[requested_by_id]
    )

    reviewed_by = db.relationship(
        "User",
        foreign_keys=[reviewed_by_id]
    )


# =====================================================
# CERTIFICATE MODEL
# =====================================================


# =====================================================
# CERTIFICATE MODEL
# =====================================================

class Certificate(db.Model):
    __tablename__ = "certificates"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    certificate_number = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        unique=True,
        nullable=False
    )

    # Required by the existing SQLite certificates table.
    # Stores a valid course associated with the student's
    # completed lessons. The certificate counts all courses.
    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course.id"),
        nullable=False
    )

    completed_lessons = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    issued_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    student = db.relationship(
        "User",
        backref=db.backref(
            "certificate",
            uselist=False
        )
    )

    course = db.relationship(
        "Course",
        backref="certificates"
    )


# =====================================================
# AUTOMATIC CERTIFICATE ISSUANCE
# =====================================================

def check_student_certificate(student_id):
    """
    Automatically issue one certificate after a student
    completes at least 10 distinct lessons across all courses.
    """

    required_lessons = 10

    # Check for an existing certificate.
    existing_certificate = Certificate.query.filter_by(
        student_id=student_id
    ).first()

    if existing_certificate:
        return existing_certificate

    # Retrieve all distinct completed lessons across all courses.
    completed_records = (
        db.session.query(
            Lesson.id,
            Lesson.course_id,
            Progress.completed_at
        )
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
            Progress.completed_at.asc(),
            Lesson.id.asc()
        )
        .distinct()
        .all()
    )

    total_completed = len(completed_records)

    # Require at least 10 completed lessons.
    if total_completed < required_lessons:
        return None

    # Use the course associated with the tenth completed lesson.
    tenth_lesson = completed_records[required_lessons - 1]

    course_id = tenth_lesson.course_id

    if not course_id:
        current_app.logger.error(
            "Certificate not issued: no valid course ID."
        )
        return None

    # Create certificate number.
    certificate_number = (
        f"SLR-{datetime.utcnow():%Y%m%d}-"
        f"{uuid4().hex[:8].upper()}"
    )

    # Create the certificate.
    certificate = Certificate(
        certificate_number=certificate_number,
        student_id=student_id,
        course_id=course_id,
        completed_lessons=total_completed,
        issued_at=datetime.utcnow()
    )

    try:
        db.session.add(certificate)
        db.session.commit()

        current_app.logger.info(
            "Certificate issued successfully for student ID %s",
            student_id
        )

        return certificate

    except Exception:
        db.session.rollback()

        current_app.logger.exception(
            "Automatic certificate creation failed."
        )

        raise


# =====================================================
# QUIZ REWARD MODEL
# =====================================================

class QuizReward(db.Model):
    __tablename__ = "quiz_rewards"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    quiz_key = db.Column(
        db.String(120),
        nullable=False
    )

    score_percent = db.Column(
        db.Integer,
        nullable=False
    )

    coins_awarded = db.Column(
        db.Integer,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "quiz_key",
            name="unique_student_quiz_reward"
        ),
    )
class LessonStudy(db.Model):
    __tablename__ = "lesson_study"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    lesson_id = db.Column(
        db.Integer,
        db.ForeignKey("lessons.id"),
        nullable=False
    )

    study_seconds = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    reading_position = db.Column(
        db.Float,
        default=0,
        nullable=False
    )

    started_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    last_activity_at = db.Column(
        db.DateTime,
        nullable=True
    )

    completed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "lesson_id",
            name="unique_student_lesson_study"
        ),
    )

# =====================================================
# AUTOMATIC LESSON QUIZ
# =====================================================


class LessonQuiz(db.Model):
    __tablename__ = "lesson_quizzes"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    lesson_id = db.Column(
        db.Integer,
        db.ForeignKey("lessons.id"),
        unique=True,
        nullable=False
    )

    title = db.Column(
        db.String(200),
        nullable=False,
        default="Lesson Assessment"
    )

    # Maximum number of attempts allowed for this quiz.
    # Default: 2 attempts.
    # Teachers and administrators can change this value.
    maximum_attempts = db.Column(
        db.Integer,
        nullable=False,
        default=2,
        server_default="2"
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    questions = db.relationship(
        "QuizQuestion",
        backref="quiz",
        lazy=True,
        cascade="all, delete-orphan",
        order_by="QuizQuestion.id"
    )


class QuizQuestion(db.Model):
    __tablename__ = "quiz_questions"

    id = db.Column(db.Integer, primary_key=True)

    quiz_id = db.Column(
        db.Integer,
        db.ForeignKey("lesson_quizzes.id"),
        nullable=False
    )

    question_text = db.Column(
        db.Text,
        nullable=False
    )

    option_a = db.Column(db.String(500), nullable=False)
    option_b = db.Column(db.String(500), nullable=False)
    option_c = db.Column(db.String(500), nullable=False)
    option_d = db.Column(db.String(500), nullable=False)

    correct_option = db.Column(
        db.String(1),
        nullable=False
    )

    explanation = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# =====================================================
# STUDENT QUIZ ATTEMPTS
# =====================================================

class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    lesson_id = db.Column(
        db.Integer,
        db.ForeignKey("lessons.id"),
        nullable=False
    )

    quiz_id = db.Column(
        db.Integer,
        db.ForeignKey("lesson_quizzes.id"),
        nullable=False
    )

    score = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    correct_answers = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    total_questions = db.Column(
        db.Integer,
        default=10,
        nullable=False
    )

    passed = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    # Stores the student's submitted answers as JSON text.
    answers = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    student = db.relationship(
        "User",
        backref=db.backref("quiz_attempts", lazy=True)
    )

    lesson = db.relationship(
        "Lesson",
        backref=db.backref("quiz_attempts", lazy=True)
    )

    __table_args__ = (
        db.Index(
            "idx_quiz_attempt_student_lesson",
            "user_id",
            "lesson_id"
        ),
    )
    
# ============================================================
# PRIVATE MESSAGING MODEL
# ADMINISTRATOR <-> TEACHER
# ============================================================
# =====================================================
# QUIZ ATTEMPT ALLOWANCE RESET HISTORY
# =====================================================

class QuizAttemptReset(db.Model):
    __tablename__ = "quiz_attempt_resets"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    quiz_id = db.Column(
        db.Integer,
        db.ForeignKey("lesson_quizzes.id"),
        nullable=False,
        index=True
    )

    # Attempts with IDs up to this value are historical.
    last_attempt_id = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    reason = db.Column(
        db.Text,
        nullable=False
    )

    reset_by = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    student = db.relationship(
        "User",
        foreign_keys=[user_id]
    )

    administrator = db.relationship(
        "User",
        foreign_keys=[reset_by]
    )

    quiz = db.relationship(
        "LessonQuiz"
    )

    __table_args__ = (
        db.Index(
            "idx_quiz_reset_student_quiz",
            "user_id",
            "quiz_id"
        ),
    )

# =====================================================
# STUDENT CASH-OUT WITHDRAWALS
# =====================================================

class StudentWithdrawal(db.Model):
    __tablename__ = "student_withdrawals"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    amount = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    payment_method = db.Column(
        db.String(50),
        nullable=False
    )

    account_details = db.Column(
        db.String(150),
        nullable=False
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
        index=True
    )

    request_note = db.Column(db.Text, nullable=True)
    admin_note = db.Column(db.Text, nullable=True)

    payout_reference = db.Column(
        db.String(150),
        nullable=True
    )

    reviewed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    reviewed_at = db.Column(db.DateTime, nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref(
            "student_withdrawals",
            lazy=True
        )
    )

    reviewed_by = db.relationship(
        "User",
        foreign_keys=[reviewed_by_id]
    )

    def __repr__(self):
        return (
            f"<StudentWithdrawal "
            f"id={self.id} "
            f"student_id={self.student_id} "
            f"amount={self.amount} "
            f"status={self.status}>"
        )
    
class Message(db.Model):

    __tablename__ = "messages"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    sender_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    receiver_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    content = db.Column(
        db.Text,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False,
        index=True
    )

    is_read = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    sender = db.relationship(
        "User",
        foreign_keys=[sender_id],
        backref=db.backref(
            "sent_messages",
            lazy="dynamic"
        )
    )

    receiver = db.relationship(
        "User",
        foreign_keys=[receiver_id],
        backref=db.backref(
            "received_messages",
            lazy="dynamic"
        )
    )

    __table_args__ = (
        db.Index(
            "idx_message_conversation",
            "sender_id",
            "receiver_id",
            "created_at"
        ),
    )

    def __repr__(self):
        return (
            f"<Message {self.id}: "
            f"{self.sender_id} -> {self.receiver_id}>"
        )

    
class WalletTransaction(db.Model):
    __tablename__ = "wallet_transactions"

    id = db.Column(db.Integer, primary_key=True)

    # Student who owns this transaction
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    # Transaction amount in RWF
    amount = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    # Transaction classification
    transaction_type = db.Column(
        db.String(50),
        nullable=False
    )
    # Examples:
    # deposit
    # lesson_charge
    # subscription_payment
    # refund

    description = db.Column(
        db.String(255),
        nullable=True
    )

    # completed, pending, failed, reversed
    status = db.Column(
        db.String(30),
        default="completed",
        nullable=False,
        index=True
    )

    # Unique payment or transaction reference
    reference = db.Column(
        db.String(100),
        unique=True,
        nullable=True,
        index=True
    )

    # Balance after this transaction
    balance_after = db.Column(
        db.Numeric(12, 2),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False,
        index=True
    )

    # Relationship with User
    user = db.relationship(
        "User",
        backref=db.backref(
            "wallet_transactions",
            lazy=True
        )
    )

    def __repr__(self):
        return (
            f"<WalletTransaction "
            f"id={self.id} "
            f"user_id={self.user_id} "
            f"type={self.transaction_type} "
            f"amount={self.amount}>"
        )


class WalletDeposit(db.Model):
    __tablename__ = "wallet_deposits"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    amount = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    # Manual, Mobile Money, Bank Transfer, etc.
    payment_method = db.Column(
        db.String(50),
        nullable=False,
        default="Manual"
    )

    payment_reference = db.Column(
        db.String(120),
        unique=True,
        nullable=True,
        index=True
    )

    # pending, approved, rejected, cancelled
    status = db.Column(
        db.String(30),
        nullable=False,
        default="pending",
        index=True
    )

    description = db.Column(
        db.String(255),
        nullable=True
    )

    reviewed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True,
        index=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False,
        index=True
    )

    reviewed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    # Relationships
    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref(
            "wallet_deposits",
            lazy=True
        )
    )

    reviewed_by = db.relationship(
        "User",
        foreign_keys=[reviewed_by_id],
        backref=db.backref(
            "reviewed_wallet_deposits",
            lazy=True
        )
    )

    def __repr__(self):
        return (
            f"<WalletDeposit "
            f"id={self.id} "
            f"user_id={self.user_id} "
            f"amount={self.amount} "
            f"payment_method={self.payment_method} "
            f"status={self.status}>"
        )


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
        index=True
    )

    amount = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    # deposit, subscription, lesson_charge
    payment_type = db.Column(
        db.String(50),
        nullable=False,
        index=True
    )

    payment_method = db.Column(
        db.String(50),
        nullable=True
    )

    payment_reference = db.Column(
        db.String(120),
        unique=True,
        nullable=True,
        index=True
    )

    # pending, completed, failed, refunded
    status = db.Column(
        db.String(30),
        default="pending",
        nullable=False,
        index=True
    )

    description = db.Column(
        db.String(255),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False,
        index=True
    )

    completed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    user = db.relationship(
        "User",
        backref=db.backref(
            "payments",
            lazy=True
        )
    )

    def __repr__(self):
        return (
            f"<Payment id={self.id} "
            f"user_id={self.user_id} "
            f"amount={self.amount} "
            f"type={self.payment_type} "
            f"status={self.status}>"
        )

# =====================================================
# SMARTLEARN RWANDA - SYSTEM SETTINGS MODEL
# =====================================================

class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    setting_key = db.Column(
        db.String(100),
        unique=True,
        nullable=False,
        index=True
    )

    setting_value = db.Column(
        db.Text,
        nullable=False
    )

    category = db.Column(
        db.String(80),
        nullable=False,
        default="General"
    )

    description = db.Column(
        db.String(255),
        nullable=True
    )

    updated_by_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    updated_by = db.relationship(
        "User",
        foreign_keys=[updated_by_id],
        backref=db.backref(
            "updated_system_settings",
            lazy=True
        )
    )

    def __repr__(self):
        return (
            f"<SystemSetting "
            f"{self.setting_key}="
            f"{self.setting_value}>"
        )


# =====================================================
# DEFAULT SMARTLEARN RWANDA SETTINGS
# =====================================================

DEFAULT_SYSTEM_SETTINGS = {
    # General
    "platform_name": {
        "value": "SmartLearn Rwanda",
        "category": "General",
        "description": "Name of the learning platform."
    },
    "platform_description": {
        "value": "Online learning platform for Rwanda.",
        "category": "General",
        "description": "Platform description."
    },
    "default_language": {
        "value": "en",
        "category": "General",
        "description": "Default platform language."
    },
    "maintenance_mode": {
        "value": "false",
        "category": "General",
        "description": "Temporarily restrict normal platform access."
    },

    # Learning
    "required_study_minutes": {
        "value": "10",
        "category": "Learning",
        "description": "Active study time required to complete a lesson."
    },
    "automatic_lesson_completion": {
        "value": "true",
        "category": "Learning",
        "description": "Allow automatic lesson completion when requirements are met."
    },
    "require_previous_lesson": {
        "value": "true",
        "category": "Learning",
        "description": "Require the previous lesson to be completed."
    },

    # Assessment
    "quiz_question_count": {
        "value": "20",
        "category": "Assessment",
        "description": "Number of questions in an assessment."
    },
    "quiz_pass_percentage": {
        "value": "70",
        "category": "Assessment",
        "description": "Minimum percentage required to pass."
    },
    "quiz_randomize_questions": {
        "value": "true",
        "category": "Assessment",
        "description": "Randomize assessment questions."
    },
    "quiz_randomize_options": {
        "value": "true",
        "category": "Assessment",
        "description": "Randomize assessment answer options."
    },
    "quiz_unlimited_attempts": {
        "value": "true",
        "category": "Assessment",
        "description": "Allow students to retry assessments."
    },

    # Rewards
    "lesson_completion_coins": {
        "value": "10",
        "category": "Rewards",
        "description": "Coins awarded for completing a lesson."
    },
    "minimum_reward_coins": {
        "value": "10",
        "category": "Rewards",
        "description": "Minimum coins required to request a reward."
    },

    # Certificates
    "certificate_required_lessons": {
        "value": "10",
        "category": "Certificates",
        "description": "Completed lessons required for a certificate."
    },
    "certificate_require_passed_quizzes": {
        "value": "true",
        "category": "Certificates",
        "description": "Require linked assessments to be passed."
    },
    "certificate_enabled": {
        "value": "true",
        "category": "Certificates",
        "description": "Enable automatic certificate issuance."
    },

    # Subscriptions
    "monthly_subscription_price": {
        "value": "3000",
        "category": "Subscriptions",
        "description": "Monthly subscription price in RWF."
    },
    "term_subscription_price": {
        "value": "8000",
        "category": "Subscriptions",
        "description": "Term subscription price in RWF."
    },
    "subscriptions_enabled": {
        "value": "true",
        "category": "Subscriptions",
        "description": "Enable student subscriptions."
    },

    # Security
    "session_timeout_minutes": {
        "value": "60",
        "category": "Security",
        "description": "User session timeout in minutes."
    },
    "student_registration_enabled": {
        "value": "true",
        "category": "Security",
        "description": "Allow new student registrations."
    }
}


# =====================================================
# SYSTEM SETTINGS HELPER FUNCTIONS
# =====================================================

def get_system_setting(setting_key, default=None):
    """
    Retrieve a setting from the database.
    Return the supplied default if it does not exist.
    """

    setting = SystemSetting.query.filter_by(
        setting_key=setting_key
    ).first()

    if setting:
        return setting.setting_value

    return default


def set_system_setting(
    setting_key,
    setting_value,
    category="General",
    description=None,
    updated_by_id=None
):
    """
    Create or update one system setting.
    The caller is responsible for committing the transaction.
    """

    setting = SystemSetting.query.filter_by(
        setting_key=setting_key
    ).first()

    if setting is None:
        setting = SystemSetting(
            setting_key=setting_key,
            setting_value=str(setting_value),
            category=category,
            description=description
        )

        db.session.add(setting)

    else:
        setting.setting_value = str(setting_value)
        setting.category = category

        if description is not None:
            setting.description = description

    if updated_by_id is not None:
        setting.updated_by_id = updated_by_id

    db.session.flush()

    return setting


def initialize_system_settings():
    """
    Insert default settings without overwriting
    values already configured by the administrator.
    """

    for key, details in DEFAULT_SYSTEM_SETTINGS.items():

        existing = SystemSetting.query.filter_by(
            setting_key=key
        ).first()

        if existing is None:

            db.session.add(
                SystemSetting(
                    setting_key=key,
                    setting_value=details["value"],
                    category=details["category"],
                    description=details["description"]
                )
            )

    db.session.commit()
