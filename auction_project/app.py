from flask import Flask, render_template, request, redirect, session, flash
import mysql.connector
from datetime import datetime

app = Flask(__name__)
app.secret_key = "auction_secret_key"

# ─── CHANGE YOUR MYSQL PASSWORD HERE ─────────────────────
DB_CONFIG = {
    "host":     "localhost",
    "user":     "root",
    "password": "root",        # <-- YOUR MYSQL PASSWORD
    "database": "auction_system"
}


def get_db():
    return mysql.connector.connect(**DB_CONFIG)


def fix_auction(row):
    """Convert MySQL row to plain dict, end_time as clean string."""
    d = dict(row)
    if d.get("end_time"):
        d["end_time"] = str(d["end_time"])[:16].replace(" ", "T")
    return d


def init_db():
    """Auto-create database and all tables on startup."""
    # Connect without specifying database first
    base = mysql.connector.connect(
        host=DB_CONFIG["host"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"]
    )
    cur = base.cursor()

    # Create database if missing
    cur.execute("CREATE DATABASE IF NOT EXISTS auction_system")
    cur.execute("USE auction_system")

    # Create users table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id       INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(100) NOT NULL UNIQUE,
            password VARCHAR(100) NOT NULL,
            role     VARCHAR(20)  DEFAULT 'user'
        )
    """)

    # Create auctions table (no extra columns needed)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS auctions (
            id            INT AUTO_INCREMENT PRIMARY KEY,
            title         VARCHAR(200) NOT NULL,
            description   TEXT,
            starting_price DECIMAL(10,2),
            highest_bid   DECIMAL(10,2),
            end_time      VARCHAR(50)
        )
    """)

    # Create bids table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS bids (
            id         INT AUTO_INCREMENT PRIMARY KEY,
            amount     DECIMAL(10,2),
            user_id    INT,
            auction_id INT
        )
    """)

    # Create default admin if not exists
    cur.execute("SELECT id FROM users WHERE username = 'admin'")
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin')"
        )

    base.commit()
    base.close()
    print("✅ Database ready!")


# ─── HOME ─────────────────────────────────────────────────
@app.route("/")
def home():
    if "user_id" in session:
        return redirect("/dashboard")
    return render_template("home.html")


# ─── REGISTER ─────────────────────────────────────────────
@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect("/dashboard")
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        if not username or not password:
            flash("All fields are required.", "error")
            return render_template("register.html")
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            flash("Username already taken.", "error")
            conn.close()
            return render_template("register.html")
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (%s, %s, 'user')",
            (username, password)
        )
        conn.commit()
        conn.close()
        flash("Registration successful! Please login.", "success")
        return redirect("/login")
    return render_template("register.html")


# ─── LOGIN ────────────────────────────────────────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect("/dashboard")
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        conn.close()
        if user and user["password"] == password:
            session["user_id"]  = user["id"]
            session["username"] = user["username"]
            session["role"]     = user["role"]
            return redirect("/dashboard")
        flash("Invalid username or password.", "error")
    return render_template("login.html")


# ─── LOGOUT ───────────────────────────────────────────────
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ─── DASHBOARD ────────────────────────────────────────────
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if session["role"] == "admin":
        cursor.execute("SELECT COUNT(*) AS cnt FROM auctions")
        total_auctions = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE role='user'")
        total_users = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM bids")
        total_bids = cursor.fetchone()["cnt"]
        cursor.execute("SELECT * FROM auctions ORDER BY id DESC LIMIT 5")
        recent_auctions = [fix_auction(r) for r in cursor.fetchall()]
        conn.close()
        return render_template("dashboard.html",
                               total_auctions=total_auctions,
                               total_users=total_users,
                               total_bids=total_bids,
                               recent_auctions=recent_auctions)
    else:
        cursor.execute("""
            SELECT auctions.title, bids.amount
            FROM bids JOIN auctions ON bids.auction_id = auctions.id
            WHERE bids.user_id = %s
            ORDER BY bids.amount DESC
        """, (session["user_id"],))
        my_bids = cursor.fetchall()
        conn.close()
        return render_template("dashboard.html", my_bids=my_bids)


# ─── ALL AUCTIONS ─────────────────────────────────────────
@app.route("/auctions")
def auctions():
    if "user_id" not in session:
        return redirect("/login")
    search    = request.args.get("search", "")
    min_price = request.args.get("min_price", "")
    conn   = get_db()
    cursor = conn.cursor(dictionary=True)
    query  = "SELECT * FROM auctions WHERE 1=1"
    params = []
    if search:
        query += " AND title LIKE %s"
        params.append(f"%{search}%")
    if min_price:
        query += " AND highest_bid >= %s"
        params.append(float(min_price))
    query += " ORDER BY id DESC"
    cursor.execute(query, params)
    all_auctions = [fix_auction(r) for r in cursor.fetchall()]
    conn.close()
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    return render_template("auctions.html", auctions=all_auctions, now=now)


# ─── AUCTION DETAIL + BID ─────────────────────────────────
@app.route("/auction/<int:id>", methods=["GET", "POST"])
def auction_detail(id):
    if "user_id" not in session:
        return redirect("/login")
    conn   = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM auctions WHERE id = %s", (id,))
    row = cursor.fetchone()
    if not row:
        flash("Auction not found.", "error")
        conn.close()
        return redirect("/auctions")
    auction = fix_auction(row)

    auction_ended = False
    if auction["end_time"]:
        try:
            end_dt = datetime.strptime(auction["end_time"], "%Y-%m-%dT%H:%M")
            if datetime.now() > end_dt:
                auction_ended = True
        except ValueError:
            pass

    if request.method == "POST":
        if session["role"] == "admin":
            flash("Admins cannot place bids.", "error")
        elif auction_ended:
            flash("This auction has ended.", "error")
        else:
            try:
                bid = float(request.form["bid"])
                if bid > float(auction["highest_bid"]):
                    cursor.execute(
                        "UPDATE auctions SET highest_bid = %s WHERE id = %s",
                        (bid, id))
                    cursor.execute(
                        "INSERT INTO bids (amount, user_id, auction_id) VALUES (%s, %s, %s)",
                        (bid, session["user_id"], id))
                    conn.commit()
                    flash("Bid placed successfully!", "success")
                    cursor.execute("SELECT * FROM auctions WHERE id = %s", (id,))
                    auction = fix_auction(cursor.fetchone())
                else:
                    flash(f"Bid must be higher than Rs.{auction['highest_bid']}.", "error")
            except ValueError:
                flash("Invalid bid amount.", "error")

    cursor.execute("""
        SELECT bids.amount, users.username
        FROM bids JOIN users ON bids.user_id = users.id
        WHERE bids.auction_id = %s
        ORDER BY bids.amount DESC
    """, (id,))
    bid_history = cursor.fetchall()
    conn.close()
    return render_template("auction_detail.html", auction=auction,
                           bid_history=bid_history, auction_ended=auction_ended)


# ─── CREATE AUCTION (admin only) ──────────────────────────
@app.route("/create", methods=["GET", "POST"])
def create():
    if session.get("role") != "admin":
        flash("Access denied. Admins only.", "error")
        return redirect("/dashboard")
    if request.method == "POST":
        title    = request.form["title"].strip()
        desc     = request.form["description"].strip()
        price    = float(request.form["starting_price"])
        end_time = request.form["end_time"]
        if not title or not price or not end_time:
            flash("All fields are required.", "error")
            now = datetime.now().strftime("%Y-%m-%dT%H:%M")
            return render_template("create_auction.html", now=now)
        conn   = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO auctions (title, description, starting_price, highest_bid, end_time)
            VALUES (%s, %s, %s, %s, %s)
        """, (title, desc, price, price, end_time))
        conn.commit()
        conn.close()
        flash("Auction created successfully!", "success")
        return redirect("/auctions")
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    return render_template("create_auction.html", now=now)


# ─── ADMIN RESULTS ────────────────────────────────────────
@app.route("/results")
def results():
    if session.get("role") != "admin":
        flash("Access denied. Admins only.", "error")
        return redirect("/dashboard")
    conn   = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT
            a.id,
            a.title,
            a.starting_price,
            a.highest_bid,
            a.end_time,
            (SELECT u.username FROM bids b
             JOIN users u ON b.user_id = u.id
             WHERE b.auction_id = a.id
             ORDER BY b.amount DESC LIMIT 1) AS winner,
            (SELECT COUNT(*) FROM bids b
             WHERE b.auction_id = a.id) AS total_bids
        FROM auctions a
        ORDER BY a.id DESC
    """)
    auction_results = [fix_auction(r) for r in cursor.fetchall()]
    conn.close()
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    return render_template("admin_results.html", results=auction_results, now=now)


# ─── DELETE AUCTION (admin only) ──────────────────────────
@app.route("/admin/delete/<int:id>")
def delete_auction(id):
    if session.get("role") != "admin":
        return redirect("/dashboard")
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM bids    WHERE auction_id = %s", (id,))
    cursor.execute("DELETE FROM auctions WHERE id        = %s", (id,))
    conn.commit()
    conn.close()
    flash("Auction deleted.", "success")
    return redirect("/results")


# ─── RUN ──────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()          # auto-creates DB + tables on every startup
    app.run(debug=True)