
import sqlite3
import os

DATABASE = "smartlearn.db"

if not os.path.exists(DATABASE):
    print("Database file not found:", DATABASE)
    raise SystemExit(1)

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

try:
    cursor.execute("PRAGMA table_info(lessons)")
    columns = [column[1] for column in cursor.fetchall()]

    if "image" in columns:
        print("The image column already exists.")
    else:
        cursor.execute(
            "ALTER TABLE lessons ADD COLUMN image VARCHAR(255)"
        )
        conn.commit()
        print("SUCCESS: image column added to lessons.")

    cursor.execute("PRAGMA table_info(lessons)")
    print("\nCurrent lessons table columns:")
    for column in cursor.fetchall():
        print("-", column[1])

except sqlite3.Error as error:
    conn.rollback()
    print("Database error:", error)

finally:
    conn.close()
