from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from pathlib import Path

app = Flask(__name__)
DB_PATH = Path(__file__).parent / "foodlist.db"

def get_db():
    return sqlite3.connect(DB_PATH)

def init_db():
    # connect to foodlist.db
    conn = get_db()
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS foodlist (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    foodname TEXT NOT NULL,
                    location TEXT NOT NULL,
                    description TEXT NOT NULL,
                    startTime TEXT NOT NULL,
                    endTime TEXT NOT NULL,
                    ingredients TEXT NOT NULL,
                    total INTEGER NOT NULL,
                    remaining INTEGER NOT NULL
                )
            """)
    finally:
        conn.close()

init_db()

@app.route("/")
def hello_word():
    return "<h1>Hello, World!</h1>"


@app.route("/foodlist")
def foodlist():
    """
    Display the list of food items from the database.
    ORDER BY id DESC to show the most recent entries first.
    """
    conn = get_db()
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT id, foodname, location, description, startTime, endTime, ingredients, total, remaining
            FROM foodlist
            ORDER BY id DESC
            """
        ).fetchall()
    finally:
        conn.close()
    return render_template("foodlist.html", foods = rows)


@app.route("/form", methods=["GET", "POST"])
def form_post():
    """
    Handle the form submission for adding new food items.
    """

    if request.method == "POST":
        # get food information from the form
        foodname = (request.form.get("foodname") or "").strip()
        location = (request.form.get("location") or "").strip()
        description = (request.form.get("description") or "").strip() or "No description"
        startTime = request.form.get("starttime")
        endTime = request.form.get("endtime")
        ingredients = (request.form.get("ingredients") or "").strip()
        foodCount = request.form.get("foodcount")

        # convert foodCount to integer
        try:
            foodCount = int(foodCount)
            if foodCount <= 0:
                return "Food count must be a positive integer."
        except (ValueError, TypeError):
            return "Food count must be an integer."
        
        # connect to foodlist.db
        conn = get_db()
        try:
            with conn:
                conn.execute("""
                    INSERT INTO foodlist (
                        foodname, location, description, startTime, endTime, ingredients, total, remaining
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (foodname, location, description, startTime, endTime, ingredients, foodCount, foodCount))
        except sqlite3.Error as e:
            return f"An error occurred while inserting the food information: {e}"
        finally:
            conn.close()
        
        return redirect(url_for("foodlist"))

    return render_template("form.html")

if __name__ == "__main__":
    app.run(debug=True)