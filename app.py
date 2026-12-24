import os
import re
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]  # No "dev" fallback in prod

DATABASE_URL = os.environ["DATABASE_URL"]
pool = ConnectionPool(conninfo=DATABASE_URL, min_size=1, max_size=5, open=False)

_db_initialized = False


def init_pool():
    if pool.closed:
        pool.open()


def get_db_conn():
    init_pool()
    return pool.connection()


def parse_utc_iso(iso_str: str | None) -> datetime | None:
    if not iso_str:
        return None
    raw = iso_str.strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_local_time_to_utc(time_str: str | None, tz_offset_min: int = 0) -> datetime | None:
    """Convert an HTML <input type="time"> string (HH:MM) + browser getTimezoneOffset() to UTC."""
    if not time_str:
        return None
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", time_str.strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None

    # JS getTimezoneOffset() is (UTC - local) in minutes, e.g. PST (UTC-8) => 480.
    local_tz = timezone(timedelta(minutes=-tz_offset_min))
    now_local = datetime.now(local_tz)
    local_dt = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return local_dt.astimezone(timezone.utc)


@app.route("/health")
def health():
    # Intentionally NO DB query so Neon can scale to zero and save CU-hours.
    return jsonify({"status": "ok"}), 200


def init_db():
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS foodlist (
                    id SERIAL PRIMARY KEY,
                    foodname TEXT NOT NULL,
                    location TEXT NOT NULL,
                    description TEXT NOT NULL,
                    start_at TIMESTAMPTZ NOT NULL,
                    end_at TIMESTAMPTZ NOT NULL,
                    ingredients TEXT NOT NULL,
                    total INTEGER NOT NULL,
                    remaining INTEGER NOT NULL,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    is_sample BOOLEAN NOT NULL DEFAULT FALSE
                )
            """)
        conn.commit()


def seed_demo_data():
    demo_pw = os.environ.get("DEMO_PASSWORD")
    if not demo_pw:
        return

    now = datetime.now(timezone.utc)
    samples = [
        (
            "Sample: Pizza",
            "Demo Hall",
            "Expired sample item",
            now - timedelta(minutes=90),
            now - timedelta(minutes=20),
            "Wheat, dairy",
            10,
            4,
        ),
        (
            "Sample: Tacos",
            "Demo Hall",
            "Expiring soon sample item",
            now - timedelta(minutes=40),
            now + timedelta(minutes=15),
            "Corn, beans",
            12,
            8,
        ),
        (
            "Sample: Salad Bowls",
            "Demo Hall",
            "Active sample item",
            now - timedelta(minutes=30),
            now + timedelta(minutes=90),
            "Greens, dressing",
            15,
            15,
        ),
    ]

    with get_db_conn() as conn:
        conn.row_factory = dict_row
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username = %s", ("demo",))
            user = cur.fetchone()
            if not user:
                cur.execute(
                    """
                    INSERT INTO users (username, email, password_hash)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    ("demo", "demo@slugbites.local", generate_password_hash(demo_pw)),
                )
                demo_id = cur.fetchone()["id"]
            else:
                demo_id = user["id"]

            for name, loc, desc, s_at, e_at, ing, tot, rem in samples:
                cur.execute(
                    """
                    SELECT id FROM foodlist
                    WHERE user_id = %s AND foodname = %s AND is_sample = TRUE
                    """,
                    (demo_id, name),
                )
                existing = cur.fetchone()
                if existing is None:
                    cur.execute(
                        """
                        INSERT INTO foodlist (
                            foodname, location, description, start_at, end_at,
                            ingredients, total, remaining, user_id, is_sample
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                        """,
                        (name, loc, desc, s_at, e_at, ing, tot, rem, demo_id),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE foodlist
                        SET start_at = %s, end_at = %s
                        WHERE id = %s
                        """,
                        (s_at, e_at, existing["id"]),
                    )
        conn.commit()


def ensure_db_ready():
    global _db_initialized
    if _db_initialized:
        return
    init_db()
    seed_demo_data()
    _db_initialized = True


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
            return jsonify({"error": "Authentication required"}), 401
        return func(*args, **kwargs)
    return wrapper


@app.route("/")
def foodlist():
    ensure_db_ready()
    now_utc = datetime.now(timezone.utc)
    foods = []

    with get_db_conn() as conn:
        conn.row_factory = dict_row
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    foodlist.id, foodlist.foodname, foodlist.location, foodlist.description,
                    foodlist.start_at, foodlist.end_at, foodlist.ingredients,
                    foodlist.total, foodlist.remaining, foodlist.user_id, foodlist.is_sample,
                    users.username AS username
                FROM foodlist
                JOIN users ON foodlist.user_id = users.id
                ORDER BY foodlist.id DESC
            """)
            rows = cur.fetchall()

    for row in rows:
        item = dict(row)
        end_at = item["end_at"]
        start_at = item["start_at"]

        if end_at.tzinfo is None:
            end_at = end_at.replace(tzinfo=timezone.utc)
        if start_at.tzinfo is None:
            start_at = start_at.replace(tzinfo=timezone.utc)

        if start_at.time() > end_at.time() and (end_at - start_at).total_seconds() < 0:
            end_at = end_at + timedelta(days=1)

        secs_left = (end_at - now_utc).total_seconds()
        mins_left = secs_left / 60
        item["minutes_left"] = mins_left
        item["is_expired"] = secs_left <= 0
        item["expiring_soon"] = (not item["is_expired"]) and (mins_left <= 20)
        foods.append(item)

    return render_template("foodlist.html", foods=foods)


@app.route("/form", methods=["GET", "POST"])
@login_required
def form_post():
    ensure_db_ready()
    if request.method == "POST":
        foodname = (request.form.get("foodname") or "").strip()
        location = (request.form.get("location") or "").strip()
        description = (request.form.get("description") or "").strip() or "No description"
        start_raw = request.form.get("starttime")
        end_raw = request.form.get("endtime")
        start_utc_raw = request.form.get("starttime_utc")
        end_utc_raw = request.form.get("endtime_utc")
        ingredients = (request.form.get("ingredients") or "").strip()
        food_count_raw = request.form.get("foodcount")

        offset_raw = (
            request.form.get("client_tz_offset_minutes")
            or request.form.get("tz_offset_min")
            or "0"
        )
        try:
            tz_offset_min = int(offset_raw)
        except ValueError:
            tz_offset_min = 0

        start_at = parse_utc_iso(start_utc_raw) or parse_local_time_to_utc(start_raw, tz_offset_min)
        end_at = parse_utc_iso(end_utc_raw) or parse_local_time_to_utc(end_raw, tz_offset_min)
        if not start_at or not end_at:
            return "Valid start and end times are required.", 400

        if end_at <= start_at:
            end_at = end_at + timedelta(days=1)

        try:
            food_count = int(food_count_raw)
            if food_count <= 0:
                return "Food count must be a positive integer.", 400
        except (ValueError, TypeError):
            return "Food count must be an integer.", 400

        user_id = session.get("user_id")
        try:
            with get_db_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO foodlist (
                            foodname, location, description, start_at, end_at,
                            ingredients, total, remaining, user_id, is_sample
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE)
                        """,
                        (
                            foodname,
                            location,
                            description,
                            start_at,
                            end_at,
                            ingredients,
                            food_count,
                            food_count,
                            user_id,
                        ),
                    )
                conn.commit()
        except psycopg.Error as e:
            return f"An error occurred while inserting the food information: {e}", 500

        return redirect(url_for("foodlist"))

    return render_template("form.html")


@app.route("/<int:food_id>", methods=["POST"])
@login_api_required
def updateFoodCount(food_id):
    ensure_db_ready()
    data = request.get_json(silent=True) or {}
    delta = data.get("delta")
    if isinstance(delta, bool) or delta not in (-1, 1):
        return jsonify({"error": "Invalid delta value"}), 400

    with get_db_conn() as conn:
        conn.row_factory = dict_row
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, total, remaining, user_id FROM foodlist WHERE id = %s",
                (food_id,),
            )
            row = cur.fetchone()
            if row is None:
                return jsonify({"error": "Food item not found"}), 404

            if int(row["user_id"]) != int(session.get("user_id")):
                return jsonify({"error": "Forbidden"}), 403

            new_remaining = max(0, min(row["total"], row["remaining"] + delta))
            cur.execute(
                "UPDATE foodlist SET remaining = %s WHERE id = %s",
                (new_remaining, food_id),
            )
        conn.commit()

    return jsonify({
        "id": food_id,
        "remaining": new_remaining,
        "total": row["total"],
    }), 200


@app.route("/signup", methods=["GET", "POST"])
def signup():
    ensure_db_ready()
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip()
        password = (request.form.get("password") or "").strip()

        if not username or not email or not password:
            return render_template("signup.html", error="All fields are required.")

        if not re.fullmatch(r"^[A-Za-z0-9_]{3,20}$", username):
            return render_template(
                "signup.html",
                error="Username must contain alphanumeric characters, minimum length of 3 & maximum length of 20",
            )

        password_hash = generate_password_hash(password)
        try:
            with get_db_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                        (username, email, password_hash),
                    )
                conn.commit()
        except psycopg.IntegrityError:
            return render_template("signup.html", error="Username or email already exists")

        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    ensure_db_ready()
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = (request.form.get("password") or "").strip()

        if not username or not password:
            return render_template("login.html", error="Username and password are required")

        with get_db_conn() as conn:
            conn.row_factory = dict_row
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, password_hash FROM users WHERE username = %s",
                    (username,),
                )
                user = cur.fetchone()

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