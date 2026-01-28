from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
import uuid



app = Flask(__name__, static_folder='static')



app.secret_key = "your_secret_key"

# Database helper
DB_NAME = "event_booking.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def add_is_active_column():
    conn = get_db()
    try:
        conn.execute("ALTER TABLE users ADD COLUMN is_active INTEGER DEFAULT 1")
        conn.commit()
        print("✅ is_active column added successfully")
    except sqlite3.OperationalError:
        print("⚠️ is_active column already exists")
    conn.close()

add_is_active_column()

# Initialize DB if not exists
# Database helper
DB_NAME = "event_booking.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    # Users table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT UNIQUE,
            password TEXT,
            role TEXT,
            is_active INTEGER DEFAULT 1
        )
    """)

    # Events table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            description TEXT,
            date TEXT,
            location TEXT,
            total_seats INTEGER,
            available_seats INTEGER,
            organizer_id INTEGER,
            status TEXT DEFAULT 'pending'
        )
    """)

    # Bookings table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            event_id INTEGER,
            ticket_id TEXT UNIQUE
        )
    """)

    conn.commit()
    conn.close()
    print("✅ Database tables ensured")


# Run DB init
init_db()


# ---------------- User Routes ----------------

@app.route("/")
def home():
    conn = get_db()
    events = conn.execute(
        "SELECT * FROM events WHERE status='approved'"
    ).fetchall()
    conn.close()
    return render_template("index.html", events=events)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

        conn = get_db()
        try:
            conn.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                         (name, email, password, role))
            conn.commit()
            flash("Registered successfully! Please login.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Email already registered!")
        finally:
            conn.close()
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE email=? AND password=?",
            (email, password)
        ).fetchone()
        conn.close()

        if user:
            # 🔒 BLOCKED USER CHECK
            if user["is_active"] == 0:
                flash("Your account has been blocked by admin")
                return redirect(url_for("login"))

            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["name"] = user["name"]

            flash("Login successful!")

            if user["role"] == "user":
                return redirect(url_for("home"))
            elif user["role"] == "organizer":
                return redirect(url_for("organizer_dashboard"))
            elif user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))

        else:
            flash("Invalid email or password")
            return render_template("login.html")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully")
    return redirect(url_for("home"))

# ---------------- User Booking ----------------


@app.route("/book/<int:event_id>", methods=["GET", "POST"])
def book_event(event_id):
    if "user_id" not in session or session.get("role") != "user":
        flash("You must be logged in as a user to book an event!")
        return redirect(url_for("login"))

    conn = get_db()   # ✅ FIXED (uses event_booking.db)
    event = conn.execute(
    "SELECT * FROM events WHERE id=? AND status='approved'",
    (event_id,)
).fetchone()


    if not event:
        conn.close()
        flash("Event not found!")
        return redirect(url_for("home"))

    if request.method == "POST":
        if event["available_seats"] <= 0:
            flash("Sorry, this event is fully booked!")
            conn.close()
            return redirect(url_for("home"))

        ticket_id = str(uuid.uuid4())[:8]

        conn.execute("""
            INSERT INTO bookings (user_id, event_id, ticket_id)
            VALUES (?, ?, ?)
        """, (session["user_id"], event_id, ticket_id))

        conn.execute("""
            UPDATE events
            SET available_seats = available_seats - 1
            WHERE id=?
        """, (event_id,))

        conn.commit()
        conn.close()

        return render_template(
            "booking_success.html",
            ticket_id=ticket_id,
            event=event
        )

    conn.close()
    return render_template("book_event.html", event=event)

@app.route("/my-bookings")
def my_bookings():
    if "user_id" not in session or session.get("role") != "user":
        flash("Please login as a user to view bookings")
        return redirect(url_for("login"))

    conn = get_db()
    bookings = conn.execute("""
        SELECT bookings.ticket_id, events.title, events.date, events.location
        FROM bookings
        JOIN events ON bookings.event_id = events.id
        WHERE bookings.user_id = ?
    """, (session["user_id"],)).fetchall()
    conn.close()

    return render_template("my_bookings.html", bookings=bookings)

@app.route("/cancel-booking/<ticket_id>")
def cancel_booking(ticket_id):
    if "user_id" not in session or session.get("role") != "user":
        flash("Unauthorized access")
        return redirect(url_for("login"))

    conn = get_db()

    booking = conn.execute("""
        SELECT * FROM bookings 
        WHERE ticket_id=? AND user_id=?
    """, (ticket_id, session["user_id"])).fetchone()

    if not booking:
        conn.close()
        flash("Booking not found")
        return redirect(url_for("my_bookings"))

    # Increase seat count
    conn.execute("""
        UPDATE events 
        SET available_seats = available_seats + 1 
        WHERE id=?
    """, (booking["event_id"],))

    # Delete booking
    conn.execute("""
        DELETE FROM bookings 
        WHERE ticket_id=?
    """, (ticket_id,))

    conn.commit()
    conn.close()

    flash("Booking cancelled successfully")
    return redirect(url_for("my_bookings"))


# ---------------- Organizer ----------------

@app.route("/organizer/dashboard")
def organizer_dashboard():
    if "user_id" not in session or session.get("role") != "organizer":
        flash("Access denied!")
        return redirect(url_for("login"))

    conn = get_db()
    events = conn.execute("SELECT * FROM events WHERE organizer_id=?", (session["user_id"],)).fetchall()
    conn.close()
    return render_template("organizer_dashboard.html", events=events)

@app.route("/organizer/create", methods=["GET", "POST"])
def create_event():
    if "user_id" not in session or session.get("role") != "organizer":
        flash("Access denied!")
        return redirect(url_for("login"))

    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]
        date = request.form["date"]
        location = request.form["location"]
        seats = int(request.form["seats"])

        conn = get_db()
        conn.execute("""
            INSERT INTO events (title, description, date, location, total_seats, available_seats, organizer_id, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (title, description, date, location, seats, seats, session["user_id"]))
        conn.commit()
        conn.close()
        flash("Event created successfully!")
        return redirect(url_for("organizer_dashboard"))

    return render_template("create_event.html")

@app.route("/organizer/edit/<int:event_id>", methods=["GET", "POST"])
def edit_event(event_id):
    if "user_id" not in session or session.get("role") != "organizer":
        flash("Access denied!")
        return redirect(url_for("login"))

    conn = get_db()
    event = conn.execute("SELECT * FROM events WHERE id=? AND organizer_id=?",
                         (event_id, session["user_id"])).fetchone()

    if not event:
        flash("Event not found")
        return redirect(url_for("organizer_dashboard"))

    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]
        date = request.form["date"]
        location = request.form["location"]
        total_seats = int(request.form["seats"])
        available_seats = total_seats - (event["total_seats"] - event["available_seats"])

        conn.execute("""
            UPDATE events SET title=?, description=?, date=?, location=?, total_seats=?, available_seats=?
            WHERE id=? AND organizer_id=?
        """, (title, description, date, location, total_seats, available_seats, event_id, session["user_id"]))
        conn.commit()
        conn.close()
        flash("Event updated successfully!")
        return redirect(url_for("organizer_dashboard"))

    conn.close()
    return render_template("edit_event.html", event=event)

# ---------------- Admin ----------------
@app.route("/admin/dashboard")
def admin_dashboard():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Access denied!")
        return redirect(url_for("login"))

    conn = get_db()

    # ✅ COUNTS (for cards)
    total_users = conn.execute(
        "SELECT COUNT(*) FROM users"
    ).fetchone()[0]

    total_events = conn.execute(
        "SELECT COUNT(*) FROM events"
    ).fetchone()[0]

    total_bookings = conn.execute(
        "SELECT COUNT(*) FROM bookings"
    ).fetchone()[0]

    # ✅ FULL TABLE DATA (for tables)
    users = conn.execute(
        "SELECT * FROM users"
    ).fetchall()

    events = conn.execute(
        "SELECT * FROM events"
    ).fetchall()

    bookings = conn.execute(
        "SELECT * FROM bookings"
    ).fetchall()

    conn.close()

    return render_template(
        "admin_dashboard.html",
        total_users=total_users,
        total_events=total_events,
        total_bookings=total_bookings,
        users=users,
        events=events,
        bookings=bookings
    )



@app.route("/admin/approve-event/<int:event_id>")
def approve_event(event_id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute("UPDATE events SET status='approved' WHERE id=?", (event_id,))
    conn.commit()
    conn.close()

    flash("Event approved")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/reject-event/<int:event_id>")
def reject_event(event_id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute("UPDATE events SET status='rejected' WHERE id=?", (event_id,))
    conn.commit()
    conn.close()

    flash("Event rejected")
    return redirect(url_for("admin_dashboard"))

# Change user role
@app.route("/admin/change-role/<int:user_id>/<new_role>")
def change_user_role(user_id, new_role):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute(
        "UPDATE users SET role=? WHERE id=?",
        (new_role, user_id)
    )
    conn.commit()
    conn.close()

    flash("User role updated")
    return redirect(url_for("admin_dashboard"))


# Block user
@app.route("/admin/block-user/<int:user_id>")
def block_user(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute(
        "UPDATE users SET is_active=0 WHERE id=?",
        (user_id,)
    )
    conn.commit()
    conn.close()

    flash("User blocked")
    return redirect(url_for("admin_dashboard"))


# Unblock user
@app.route("/admin/unblock-user/<int:user_id>")
def unblock_user(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute(
        "UPDATE users SET is_active=1 WHERE id=?",
        (user_id,)
    )
    conn.commit()
    conn.close()

    flash("User unblocked")
    return redirect(url_for("admin_dashboard"))





# ---------------- Run App ----------------

if __name__ == "__main__":
    app.run(debug=True)