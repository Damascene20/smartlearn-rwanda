
from decimal import Decimal

from app import app
from models import User, db

with app.app_context():
    students = User.query.filter(
        db.func.lower(User.role) == "student"
    ).all()

    updated_count = 0

    for student in students:
        balance = Decimal(str(student.wallet_balance or "0.00"))

        if balance == Decimal("0.00"):
            student.wallet_balance = Decimal("500.00")
            updated_count += 1

    try:
        db.session.commit()
        print("Wallet database update completed successfully.")
        print(f"Students credited with 500 RWF: {updated_count}")

    except Exception as error:
        db.session.rollback()
        print("Database update failed:", error)
