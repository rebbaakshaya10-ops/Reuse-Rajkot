
import os
import sqlite3
from contextlib import closing
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "reuse_rajkot_secret_key_2026"

DATABASE = "reuse_rajkot.db"
UPLOAD_FOLDER = os.path.join("static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_image(file):
    if file and file.filename and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        base, ext = os.path.splitext(filename)
        filename = f"{base}_{os.urandom(4).hex()}{ext}"
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
        return filename
    return None


def init_db():
    with closing(get_db()) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                phone_number TEXT
            )
        """)

        user_columns = [
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        ]

        if "phone_number" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN phone_number TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                price REAL NOT NULL,
                category TEXT NOT NULL,
                image TEXT,
                user_id INTEGER,
                pickup_location TEXT
            )
        """)

        item_columns = [
            row["name"] for row in conn.execute("PRAGMA table_info(items)").fetchall()
        ]

        if "user_id" not in item_columns:
            conn.execute("ALTER TABLE items ADD COLUMN user_id INTEGER")

        if "pickup_location" not in item_columns:
            conn.execute("ALTER TABLE items ADD COLUMN pickup_location TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS wishlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                UNIQUE(user_id, item_id)
            )
        """)

        conn.commit()


@app.route("/")
def index():
    with closing(get_db()) as conn:
        items = conn.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
    return render_template("index.html", items=items)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone_number = request.form.get("phone_number", "").strip()
        password = request.form.get("password", "")

        if not all([username, email, phone_number, password]):
            flash("Please fill all fields.")
            return redirect(url_for("register"))

        if not phone_number.isdigit() or len(phone_number) != 10:
            flash("Please enter a valid 10-digit phone number.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        try:
            with closing(get_db()) as conn:
                conn.execute("""
                    INSERT INTO users (username, email, password, phone_number)
                    VALUES (?, ?, ?, ?)
                """, (username, email, hashed_password, phone_number))
                conn.commit()

            flash("Registration successful. Please login.")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("This email is already registered.")
            return redirect(url_for("register"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with closing(get_db()) as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()

        if user:
            try:
                valid_password = check_password_hash(user["password"], password)
            except (ValueError, TypeError):
                valid_password = False

            if not valid_password:
                valid_password = user["password"] == password

            if valid_password:
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                return redirect(url_for("index"))

        flash("Invalid email or password.")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/add", methods=["GET", "POST"])
def add():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        pickup_location = request.form.get("pickup_location", "").strip()

        try:
            price = float(request.form.get("price", ""))
            if price < 0:
                raise ValueError
        except ValueError:
            flash("Please enter a valid price.")
            return redirect(url_for("add"))

        if not all([name, description, category, pickup_location]):
            flash("Please fill all fields.")
            return redirect(url_for("add"))

        image_name = save_image(request.files.get("image"))

        with closing(get_db()) as conn:
            conn.execute("""
                INSERT INTO items
                (name, description, price, category, image, user_id, pickup_location)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                name, description, price, category, image_name,
                session["user_id"], pickup_location
            ))
            conn.commit()

        flash("Item added successfully!")
        return redirect(url_for("index"))

    return render_template("add.html")


@app.route("/detail/<int:item_id>")
def detail(item_id):
    with closing(get_db()) as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

    if item is None:
        return "Item not found", 404

    return render_template("detail.html", item=item)


@app.route("/edit/<int:item_id>", methods=["GET", "POST"])
def edit(item_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

        if item is None:
            return "Item not found", 404

        if item["user_id"] != session["user_id"]:
            return "You are not allowed to edit this item.", 403

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            description = request.form.get("description", "").strip()
            category = request.form.get("category", "").strip()
            pickup_location = request.form.get(
                "pickup_location", item["pickup_location"] or ""
            ).strip()

            try:
                price = float(request.form.get("price", ""))
                if price < 0:
                    raise ValueError
            except ValueError:
                flash("Please enter a valid price.")
                return redirect(url_for("edit", item_id=item_id))

            if not all([name, description, category, pickup_location]):
                flash("Please fill all fields.")
                return redirect(url_for("edit", item_id=item_id))

            new_image = save_image(request.files.get("image"))
            image_name = new_image if new_image else item["image"]

            conn.execute("""
                UPDATE items
                SET name=?, description=?, price=?, category=?,
                    image=?, pickup_location=?
                WHERE id=?
            """, (
                name, description, price, category,
                image_name, pickup_location, item_id
            ))
            conn.commit()

            flash("Item updated successfully!")
            return redirect(url_for("detail", item_id=item_id))

    return render_template("edit.html", item=item)


@app.route("/delete/<int:item_id>", methods=["POST", "GET"])
def delete(item_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

        if item is None:
            return "Item not found", 404

        if item["user_id"] != session["user_id"]:
            return "You are not allowed to delete this item.", 403

        conn.execute("DELETE FROM orders WHERE item_id = ?", (item_id,))
        conn.execute("DELETE FROM wishlist WHERE item_id = ?", (item_id,))
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()

    flash("Item deleted successfully!")
    return redirect(url_for("index"))


@app.route("/order/<int:item_id>", methods=["POST"])
def place_order(item_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

        if item is None:
            return "Item not found", 404

        if item["user_id"] is None:
            flash("This item cannot be ordered.")
            return redirect(url_for("detail", item_id=item_id))

        if item["user_id"] == session["user_id"]:
            flash("You cannot order your own item.")
            return redirect(url_for("detail", item_id=item_id))

        conn.execute("""
            INSERT INTO orders (item_id, buyer_id, status)
            VALUES (?, ?, 'Pending')
        """, (item_id, session["user_id"]))
        conn.commit()

    flash("Order placed successfully!")
    return redirect(url_for("my_orders"))


@app.route("/my-orders")
def my_orders():
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        orders = conn.execute("""
            SELECT orders.id, orders.status, orders.created_at,
                   orders.created_at AS date, items.name, items.price,
                   items.image, items.pickup_location,
                   users.username AS seller_name,
                   users.email AS seller_email,
                   users.phone_number AS seller_phone
            FROM orders
            JOIN items ON orders.item_id = items.id
            JOIN users ON items.user_id = users.id
            WHERE orders.buyer_id = ?
            ORDER BY orders.id DESC
        """, (session["user_id"],)).fetchall()

    return render_template("my_orders.html", orders=orders)


@app.route("/seller-orders")
def seller_orders():
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        orders = conn.execute("""
            SELECT orders.id, orders.status, orders.created_at,
                   orders.created_at AS date, items.name, items.price,
                   items.pickup_location, users.username AS buyer_name
            FROM orders
            JOIN items ON orders.item_id = items.id
            JOIN users ON orders.buyer_id = users.id
            WHERE items.user_id = ?
            ORDER BY orders.id DESC
        """, (session["user_id"],)).fetchall()

    return render_template("seller_orders.html", orders=orders)


@app.route("/order-status/<int:order_id>", methods=["POST"])
def update_order_status(order_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    new_status = request.form.get("status")

    if new_status not in ["Accepted", "Rejected"]:
        return "Invalid order status.", 400

    with closing(get_db()) as conn:
        order = conn.execute("""
            SELECT orders.id FROM orders
            JOIN items ON orders.item_id = items.id
            WHERE orders.id = ? AND items.user_id = ?
        """, (order_id, session["user_id"])).fetchone()

        if order is None:
            return "Order not found or not allowed.", 404

        conn.execute(
            "UPDATE orders SET status = ? WHERE id = ?",
            (new_status, order_id)
        )
        conn.commit()

    return redirect(url_for("seller_orders"))


@app.route("/wishlist/toggle/<int:item_id>", methods=["POST"])
def toggle_wishlist(item_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        item = conn.execute(
            "SELECT id FROM items WHERE id = ?", (item_id,)
        ).fetchone()

        if item is None:
            return "Item not found", 404

        existing = conn.execute("""
            SELECT id FROM wishlist
            WHERE user_id = ? AND item_id = ?
        """, (session["user_id"], item_id)).fetchone()

        if existing:
            conn.execute("""
                DELETE FROM wishlist
                WHERE user_id = ? AND item_id = ?
            """, (session["user_id"], item_id))
            flash("Item removed from Wishlist.")
        else:
            conn.execute("""
                INSERT INTO wishlist (user_id, item_id)
                VALUES (?, ?)
            """, (session["user_id"], item_id))
            flash("Item added to Wishlist!")

        conn.commit()

    return redirect(request.referrer or url_for("index"))


@app.route("/wishlist")
def wishlist():
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        items = conn.execute("""
            SELECT items.*
            FROM wishlist
            JOIN items ON wishlist.item_id = items.id
            WHERE wishlist.user_id = ?
            ORDER BY wishlist.id DESC
        """, (session["user_id"],)).fetchall()

    return render_template("wishlist.html", items=items)


@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        user = conn.execute(
            "SELECT id, username, email, phone_number FROM users WHERE id = ?",
            (session["user_id"],)
        ).fetchone()

        items = conn.execute(
            "SELECT * FROM items WHERE user_id = ? ORDER BY id DESC",
            (session["user_id"],)
        ).fetchall()

        orders = conn.execute(
            "SELECT * FROM orders WHERE buyer_id = ? ORDER BY id DESC",
            (session["user_id"],)
        ).fetchall()

        wishlist_count = conn.execute(
            "SELECT COUNT(*) FROM wishlist WHERE user_id = ?",
            (session["user_id"],)
        ).fetchone()[0]

    return render_template(
        "profile.html",
        user=user,
        items=items,
        orders=orders,
        wishlist_count=wishlist_count
    )


@app.route("/edit-profile", methods=["GET", "POST"])
def edit_profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    with closing(get_db()) as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (session["user_id"],)
        ).fetchone()

        if user is None:
            session.clear()
            return redirect(url_for("login"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            phone_number = request.form.get("phone_number", "").strip()

            if not username or not phone_number:
                flash("Please fill all fields.")
                return redirect(url_for("edit_profile"))

            if not phone_number.isdigit() or len(phone_number) != 10:
                flash("Please enter a valid 10-digit phone number.")
                return redirect(url_for("edit_profile"))

            conn.execute("""
                UPDATE users
                SET username = ?, phone_number = ?
                WHERE id = ?
            """, (username, phone_number, session["user_id"]))
            conn.commit()

            session["username"] = username
            flash("Profile updated successfully!")
            return redirect(url_for("profile"))

    return render_template("edit_profile.html", user=user)


@app.route("/about")
def about():
    return render_template("about.html")


init_db()

if __name__ == "__main__":
    app.run(debug=True)
