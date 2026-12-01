

from flask import Flask, render_template, request, redirect, url_for, session
import os
import sqlite3
import uuid
from functools import wraps
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'reuse_rajkot_secret_key_2026'

app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

DATABASE = 'reuse_rajkot.db'

categories = ["Bicycles", "Electronics", "Furniture", "Books", "Clothes"]
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                price REAL NOT NULL,
                category TEXT NOT NULL,
                image TEXT
            )
        """)

        columns = [row['name'] for row in conn.execute(
            "PRAGMA table_info(items)"
        ).fetchall()]

        if 'user_id' not in columns:
            conn.execute("ALTER TABLE items ADD COLUMN user_id INTEGER")


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return function(*args, **kwargs)
    return wrapper


def allowed_file(filename):
    return (
        '.' in filename
        and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def save_image(image):
    if image and image.filename:
        if not allowed_file(image.filename):
            return None

        extension = secure_filename(image.filename).rsplit('.', 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{extension}"
        image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        return filename
    return None


@app.route('/')
def home():
    selected_category = request.args.get('category')
    search_query = request.args.get('search', '').strip()

    sql = "SELECT * FROM items WHERE 1=1"
    values = []

    if selected_category in categories:
        sql += " AND category = ?"
        values.append(selected_category)

    if search_query:
        sql += """ AND (LOWER(name) LIKE ?
                   OR LOWER(description) LIKE ?
                   OR LOWER(category) LIKE ?)"""
        search_value = f"%{search_query.lower()}%"
        values.extend([search_value, search_value, search_value])

    with get_db() as conn:
        items = conn.execute(sql, values).fetchall()

    return render_template(
        'index.html',
        items=items,
        selected_category=selected_category,
        search_query=search_query
    )


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']

        if len(password) < 6:
            return "Password must contain at least 6 characters."

        try:
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                    (username, email, generate_password_hash(password))
                )
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return "This email is already registered."

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']

        with get_db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('home'))

        return "Invalid email or password."

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/add', methods=['GET', 'POST'])
@login_required
def add_item():
    if request.method == 'POST':
        image = save_image(request.files.get('image'))

        if request.files.get('image') and request.files['image'].filename and image is None:
            return "Invalid image format."

        with get_db() as conn:
            conn.execute("""
                INSERT INTO items
                (name, description, price, category, image, user_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                request.form['name'],
                request.form['description'],
                request.form['price'],
                request.form['category'],
                image,
                session['user_id']
            ))

        return redirect(url_for('home'))

    return render_template('add.html', categories=categories)


@app.route('/detail/<int:item_id>')
def detail(item_id):
    with get_db() as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

    if item is None:
        return "Item not found", 404

    return render_template('detail.html', item=item)


@app.route('/edit/<int:item_id>', methods=['GET', 'POST'])
@login_required
def edit_item(item_id):
    with get_db() as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

        if item is None:
            return "Item not found", 404

        if item['user_id'] is not None and item['user_id'] != session['user_id']:
            return "You cannot edit another user's item.", 403

        if request.method == 'POST':
            new_image = save_image(request.files.get('image'))

            if request.files.get('image') and request.files['image'].filename and new_image is None:
                return "Invalid image format."

            image = new_image if new_image else item['image']

            conn.execute("""
                UPDATE items
                SET name=?, description=?, price=?, category=?, image=?
                WHERE id=?
            """, (
                request.form['name'],
                request.form['description'],
                request.form['price'],
                request.form['category'],
                image,
                item_id
            ))

            return redirect(url_for('detail', item_id=item_id))

    return render_template('edit.html', item=item, categories=categories)


@app.route('/delete/<int:item_id>', methods=['POST'])
@login_required
def delete_item(item_id):
    with get_db() as conn:
        item = conn.execute(
            "SELECT * FROM items WHERE id = ?", (item_id,)
        ).fetchone()

        if item is None:
            return "Item not found", 404

        if item['user_id'] is not None and item['user_id'] != session['user_id']:
            return "You cannot delete another user's item.", 403

        image = item['image']
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))

    if image:
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], image)
        if os.path.exists(image_path):
            os.remove(image_path)

    return redirect(url_for('home'))


@app.route('/about')
def about():
    return render_template('about.html')


init_db()

if __name__ == '__main__':
    app.run(debug=True)
