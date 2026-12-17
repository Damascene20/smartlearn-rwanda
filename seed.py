
import os
from app import app
from extensions import db
from models import User

with app.app_context():
    db.create_all()

    email = os.getenv("ADMIN_EMAIL", "admin@smartlearn.rw")
    password = os.getenv("ADMIN_PASSWORD")

    if not password:
        raise RuntimeError(
            "Set ADMIN_PASSWORD before creating the administrator."
        )

    admin = User.query.filter_by(email=email).first()

    if admin:
        print("Administrator already exists.")
    else:
        admin = User(
            full_name="SmartLearn Administrator",
            email=email,
            role="admin",
            language="en"
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        print("Administrator account created.")
