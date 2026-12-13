from flask import Flask, render_template, request, redirect, url_for, jsonify
import sqlite3
from pathlib import Path

app = Flask(__name__)
DB_PATH = Path(__file__).parent / "foodlist.db"

def get_db():
    return sqlite3.connect(DB_PATH)

def init_db():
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
def foodlist():
    """
    Main page: display the list of food items from the database.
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
    return render_template("foodlist.html", foods=rows)


@app.route("/form", methods=["GET", "POST"])
def form_post():
    """
    Handle the form submission for adding new food items.
    """
    if request.method == "POST":
        foodname = (request.form.get("foodname") or "").strip()
        location = (request.form.get("location") or "").strip()
        description = (request.form.get("description") or "").strip() or "No description"
        startTime = request.form.get("starttime")
        endTime = request.form.get("endtime")
        ingredients = (request.form.get("ingredients") or "").strip()
        foodCount = request.form.get("foodcount")

        try:
            foodCount = int(foodCount)
            if foodCount <= 0:
                return "Food count must be a positive integer."
        except (ValueError, TypeError):
            return "Food count must be an integer."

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

@app.route("/<int:food_id>", methods=["POST"])
def updateFoodCount(food_id):
    data = request.get_json(silent=True) or {}
    delta = data.get("delta")
    if isinstance (delta, bool) or delta not in [-1,1]:
        return jsonify({"error": "Invalid delta value"}), 400
    conn = get_db()
    conn.row_factory = sqlite3.Row
    try:
        # read current item from db
        row = conn.execute(
            "SELECT id, total, remaining FROM foodlist WHERE id = ?",
            (food_id,),
        ).fetchone()

        if row is None:
            return jsonify({"error": "Food item not found"}), 404
        

        # calculate new remaining count, between 0 and total
        raw_remaining = row["remaining"] + delta
        new_remaining = max(0,min(row["total"],raw_remaining))

        # save updated count in db
        with conn:
            conn.execute(
                "UPDATE foodlist SET remaining = ? WHERE id = ?",
                (new_remaining, food_id),
            )
        
        # send updated numebrs back as JSON
        return jsonify({
            "id": food_id,
            "remaining": new_remaining,
            "total": row["total"],
        }), 200
    finally:
        conn.close()



if __name__ == "__main__":
    app.run(debug=True)