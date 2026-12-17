from app import app
from extensions import db
from sqlalchemy import inspect, text

with app.app_context():

    columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("user")
    }

    if "coins" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN coins INTEGER NOT NULL DEFAULT 0"
        ))
        db.session.commit()
        print("Coins column added successfully.")

    else:
        print("Coins column already exists.")