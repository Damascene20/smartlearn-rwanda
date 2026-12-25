
from app import app, db, Lesson, LessonQuiz, QuizQuestion

QUESTIONS_PER_LESSON = 10

with app.app_context():

    lessons = Lesson.query.order_by(
        Lesson.course_id,
        Lesson.order_number
    ).all()

    print("\nLESSON ASSESSMENT CREATION")
    print("=" * 65)

    created = 0
    existing = 0

    for lesson in lessons:

        quiz = LessonQuiz.query.filter_by(
            lesson_id=lesson.id
        ).first()

        if quiz:
            question_count = QuizQuestion.query.filter_by(
                quiz_id=quiz.id
            ).count()

            print(
                f"Lesson {lesson.id}: {lesson.title} "
                f"- Existing quiz ({question_count} questions)"
            )
            existing += 1
            continue

        quiz = LessonQuiz(
            lesson_id=lesson.id,
            title=f"{lesson.title} - End of Lesson Assessment"
        )

        db.session.add(quiz)
        db.session.flush()

        print(
            f"Lesson {lesson.id}: {lesson.title} "
            f"- Quiz record created (0 questions)"
        )

        created += 1

    db.session.commit()

    print("\n" + "=" * 65)
    print(f"Lessons checked: {len(lessons)}")
    print(f"Quiz records created: {created}")
    print(f"Existing quizzes preserved: {existing}")
    print("\nIMPORTANT:")
    print("Quiz records have been created, but questions")
    print("must still be added for each lesson.")
