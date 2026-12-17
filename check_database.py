
from app import app
from extensions import db
from sqlalchemy import inspect, text

with app.app_context():

    inspector = inspect(db.engine)
    tables = inspector.get_table_names()

    if "lessons" not in tables:
        print("ERROR: lessons table does not exist.")
    else:
        columns = [
            column["name"]
            for column in inspector.get_columns("lessons")
        ]

        if "image" in columns:
            print("The image column already exists.")
        else:
            with db.engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE lessons "
                        "ADD COLUMN image VARCHAR(255)"
                    )
                )

            print("SUCCESS: image column added.")

