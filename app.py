from flask import Flask, render_template, request, redirect, url_for, jsonify, session
import sqlite3
import os
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import re
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev")  # Use a secure secret key in production
DB_PATH = Path(__file__).parent / "foodlist.db"
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db()
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
                )
            """)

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
                    remaining INTEGER NOT NULL,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE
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
    foods = []
    now = datetime.now()
    try:
        rows = conn.execute(
            """
            SELECT foodlist.id, foodlist.foodname, foodlist.location, foodlist.description,
                foodlist.startTime, foodlist.endTime, foodlist.ingredients,
                foodlist.total, foodlist.remaining, foodlist.user_id,
                users.username AS username
            FROM foodlist
            JOIN users ON foodlist.user_id = users.id
            ORDER BY foodlist.id DESC
            """
        ).fetchall()
        for row in rows:
            item = dict(row)
            item["minutes_left"] = None
            item["expiring_soon"] = False
            try:
                end_time = datetime.strptime((item["endTime"] or "").strip(), "%H:%M").time()
                end_datetime = datetime.combine(now.date(), end_time)
                mins = (end_datetime - now).total_seconds() / 60
                item["minutes_left"] = mins
                item["expiring_soon"] = 0 < mins <= 20
            except ValueError:
                pass
            foods.append(item)
    finally:
        conn.close()
    return render_template("foodlist.html", foods=foods)

def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper

def login_api_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error":"Authentication required"}), 401
        return func(*args, **kwargs)
    return wrapper


@app.route("/form", methods=["GET", "POST"])
@login_required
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

        user_id = session.get("user_id")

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
                        foodname, location, description, startTime, endTime, ingredients, total, remaining, user_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (foodname, location, description, startTime, endTime, ingredients, foodCount, foodCount, user_id))
        except sqlite3.Error as e:
            return f"An error occurred while inserting the food information: {e}"
        finally:
            conn.close()

        return redirect(url_for("foodlist"))
    return render_template("form.html")

@app.route("/<int:food_id>", methods=["POST"])
@login_api_required
def updateFoodCount(food_id):
    data = request.get_json(silent=True) or {} # get JSON data from request, or empty dict if none
    delta = data.get("delta") # get delta value from JSON data
    if isinstance (delta, bool) or delta not in [-1,1]: # check if delta is not a boolean and is either -1 or 1
        return jsonify({"error": "Invalid delta value"}), 400 # return error response if delta is invalid
    conn = get_db()
    conn.row_factory = sqlite3.Row
    try:
        # read current item from db
        row = conn.execute( # execute SQL query to get the food item by id
            "SELECT id, total, remaining, user_id FROM foodlist WHERE id = ?",
            (food_id,),
        ).fetchone()

        if row is None: # check if the food item exists in the database
            return jsonify({"error": "Food item not found"}), 404
        
        if int(row["user_id"]) != int(session.get("user_id")):
            return jsonify({"error":"Forbidden"}), 403
        
        # calculate new remaining count, between 0 and total
        raw_remaining = row["remaining"] + delta # calculate the new remaining count by adding delta to the current remaining count
        
        new_remaining = max(0,min(row["total"],raw_remaining)) # ensure the new remaining count is between 0 and total

        # save updated count in db
        with conn:
            conn.execute(
                "UPDATE foodlist SET remaining = ? WHERE id = ?",
                (new_remaining, food_id),
            )
        
        # send updated numbers back as JSON
        return jsonify({
            "id": food_id,
            "remaining": new_remaining,
            "total": row["total"],
        }), 200
    finally:
        conn.close()

@app.route("/signup", methods=["GET", "POST"])
def signup():
    """
    Handle the signup form submission.
    """
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip()
        password = (request.form.get("password") or "").strip()

        if not username or not email or not password:
            return render_template("signup.html", error = "All fields are required.")
            
        if not re.fullmatch(r"^[A-Za-z0-9_]{3,20}$", username):
                return render_template("signup.html", error = "Username must contain alphanumeric characters, minimum length of 3 & maximum length of 20")
        password_hash = generate_password_hash(password)
        conn = get_db()
        try:
            with conn:
                conn.execute("INSERT INTO users (username, email, password_hash) VALUES (?, ? , ?)",
                (username,email,password_hash),
                )
        except sqlite3.IntegrityError:
            return render_template("signup.html", error = "Username or email already exists")
        finally:
            conn.close()

        return redirect(url_for("login"))
    return render_template("signup.html")
        

@app.route("/login", methods=["GET", "POST"])
def login():
    """
    Handle the login form submission.
    """
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = (request.form.get("password") or "").strip()

        if not username or not password:
            return render_template("login.html", error = "Username and password are required")

        conn = get_db()
        conn.row_factory = sqlite3.Row
        try:
            user = conn.execute("SELECT id, username, password_hash FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        finally:
            conn.close()

        if user is None or not check_password_hash(user["password_hash"], password):
            return render_template("login.html", error="Invalid username or password.")
        
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        return redirect(url_for("foodlist"))
    
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("foodlist"))

if __name__ == "__main__":
    app.run(debug=True)