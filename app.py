from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os
from functools import wraps
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-in-production'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
ALLOWED_EXTENSIONS = {'pdf'}

# Database initialization
def init_db():
    conn = sqlite3.connect('vvision.db')
    c = conn.cursor()
    
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  email TEXT UNIQUE NOT NULL,
                  password TEXT NOT NULL,
                  role TEXT NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Books table
    c.execute('''CREATE TABLE IF NOT EXISTS books
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  title TEXT NOT NULL,
                  author TEXT,
                  genre TEXT NOT NULL,
                  filename TEXT NOT NULL,
                  teacher_id INTEGER NOT NULL,
                  uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (teacher_id) REFERENCES users(id))''')
    
    # Comments/Reviews table
    c.execute('''CREATE TABLE IF NOT EXISTS reviews
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  book_id INTEGER NOT NULL,
                  student_id INTEGER NOT NULL,
                  comment TEXT NOT NULL,
                  rating INTEGER CHECK(rating >= 1 AND rating <= 5),
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (book_id) REFERENCES books(id),
                  FOREIGN KEY (student_id) REFERENCES users(id))''')
    
    conn.commit()
    conn.close()

# Helper functions
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_db():
    conn = sqlite3.connect('vvision.db')
    conn.row_factory = sqlite3.Row
    return conn

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Role required decorator
def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('login'))
            if session.get('role') != role:
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        role = request.form.get('role')
        
        # Validation
        if not all([username, email, password, confirm_password, role]):
            flash('All fields are required.', 'danger')
            return redirect(url_for('signup'))
        
        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('signup'))
        
        if role not in ['teacher', 'student']:
            flash('Invalid role selected.', 'danger')
            return redirect(url_for('signup'))
        
        # Hash password
        hashed_password = generate_password_hash(password)
        
        try:
            conn = get_db()
            conn.execute('INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)',
                        (username, email, hashed_password, role))
            conn.commit()
            conn.close()
            flash('Account created successfully! Please log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists.', 'danger')
            return redirect(url_for('signup'))
    
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Please enter both username and password.', 'danger')
            return redirect(url_for('login'))
        
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash(f'Welcome back, {user["username"]}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
            return redirect(url_for('login'))
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        
        if not all([email, new_password, confirm_password]):
            flash('All fields are required.', 'danger')
            return redirect(url_for('forgot_password'))
        
        if new_password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('forgot_password'))
        
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        
        if user:
            hashed_password = generate_password_hash(new_password)
            conn.execute('UPDATE users SET password = ? WHERE email = ?', (hashed_password, email))
            conn.commit()
            flash('Password reset successfully! Please log in.', 'success')
            conn.close()
            return redirect(url_for('login'))
        else:
            flash('Email not found.', 'danger')
            conn.close()
            return redirect(url_for('forgot_password'))
    
    return render_template('forgot_password.html')

@app.route('/dashboard')
@login_required
def dashboard():
    if session['role'] == 'teacher':
        return redirect(url_for('teacher_dashboard'))
    else:
        return redirect(url_for('student_dashboard'))

# Teacher Routes
@app.route('/teacher/dashboard')
@role_required('teacher')
def teacher_dashboard():
    conn = get_db()
    books = conn.execute('SELECT * FROM books WHERE teacher_id = ? ORDER BY uploaded_at DESC', 
                        (session['user_id'],)).fetchall()
    conn.close()
    return render_template('teacher_dashboard.html', books=books)

@app.route('/teacher/upload', methods=['GET', 'POST'])
@role_required('teacher')
def upload_book():
    if request.method == 'POST':
        title = request.form.get('title')
        author = request.form.get('author')
        genre = request.form.get('genre')
        file = request.files.get('file')
        
        if not all([title, genre, file]):
            flash('Title, genre, and file are required.', 'danger')
            return redirect(url_for('upload_book'))
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Add timestamp to avoid filename conflicts
            timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
            filename = f"{timestamp}_{filename}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            conn = get_db()
            conn.execute('INSERT INTO books (title, author, genre, filename, teacher_id) VALUES (?, ?, ?, ?, ?)',
                        (title, author, genre, filename, session['user_id']))
            conn.commit()
            conn.close()
            
            flash('Book uploaded successfully!', 'success')
            return redirect(url_for('teacher_dashboard'))
        else:
            flash('Invalid file type. Only PDF files are allowed.', 'danger')
            return redirect(url_for('upload_book'))
    
    return render_template('upload_book.html')

@app.route('/teacher/edit/<int:book_id>', methods=['GET', 'POST'])
@role_required('teacher')
def edit_book(book_id):
    conn = get_db()
    book = conn.execute('SELECT * FROM books WHERE id = ? AND teacher_id = ?', 
                       (book_id, session['user_id'])).fetchone()
    
    if not book:
        flash('Book not found or you do not have permission to edit it.', 'danger')
        conn.close()
        return redirect(url_for('teacher_dashboard'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        author = request.form.get('author')
        genre = request.form.get('genre')
        
        if not all([title, genre]):
            flash('Title and genre are required.', 'danger')
            return redirect(url_for('edit_book', book_id=book_id))
        
        conn.execute('UPDATE books SET title = ?, author = ?, genre = ? WHERE id = ?',
                    (title, author, genre, book_id))
        conn.commit()
        conn.close()
        
        flash('Book updated successfully!', 'success')
        return redirect(url_for('teacher_dashboard'))
    
    conn.close()
    return render_template('edit_book.html', book=book)

@app.route('/teacher/delete/<int:book_id>')
@role_required('teacher')
def delete_book(book_id):
    conn = get_db()
    book = conn.execute('SELECT * FROM books WHERE id = ? AND teacher_id = ?', 
                       (book_id, session['user_id'])).fetchone()
    
    if not book:
        flash('Book not found or you do not have permission to delete it.', 'danger')
        conn.close()
        return redirect(url_for('teacher_dashboard'))
    
    # Delete file
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], book['filename'])
    if os.path.exists(filepath):
        os.remove(filepath)
    
    # Delete from database
    conn.execute('DELETE FROM reviews WHERE book_id = ?', (book_id,))
    conn.execute('DELETE FROM books WHERE id = ?', (book_id,))
    conn.commit()
    conn.close()
    
    flash('Book deleted successfully!', 'success')
    return redirect(url_for('teacher_dashboard'))

@app.route('/teacher/reviews/<int:book_id>')
@role_required('teacher')
def view_reviews(book_id):
    conn = get_db()
    book = conn.execute('SELECT * FROM books WHERE id = ? AND teacher_id = ?', 
                       (book_id, session['user_id'])).fetchone()
    
    if not book:
        flash('Book not found or you do not have permission to view it.', 'danger')
        conn.close()
        return redirect(url_for('teacher_dashboard'))
    
    reviews = conn.execute('''SELECT r.*, u.username 
                             FROM reviews r 
                             JOIN users u ON r.student_id = u.id 
                             WHERE r.book_id = ? 
                             ORDER BY r.created_at DESC''', (book_id,)).fetchall()
    conn.close()
    
    return render_template('view_reviews.html', book=book, reviews=reviews)

# Student Routes
@app.route('/student/dashboard')
@role_required('student')
def student_dashboard():
    conn = get_db()
    books = conn.execute('''SELECT b.*, u.username as teacher_name,
                           (SELECT AVG(rating) FROM reviews WHERE book_id = b.id) as avg_rating
                           FROM books b 
                           JOIN users u ON b.teacher_id = u.id 
                           ORDER BY b.uploaded_at DESC''').fetchall()
    conn.close()
    return render_template('student_dashboard.html', books=books)

@app.route('/student/book/<int:book_id>')
@role_required('student')
def view_book(book_id):
    conn = get_db()
    book = conn.execute('''SELECT b.*, u.username as teacher_name 
                          FROM books b 
                          JOIN users u ON b.teacher_id = u.id 
                          WHERE b.id = ?''', (book_id,)).fetchone()
    
    if not book:
        flash('Book not found.', 'danger')
        conn.close()
        return redirect(url_for('student_dashboard'))
    
    reviews = conn.execute('''SELECT r.*, u.username 
                             FROM reviews r 
                             JOIN users u ON r.student_id = u.id 
                             WHERE r.book_id = ? 
                             ORDER BY r.created_at DESC''', (book_id,)).fetchall()
    
    user_review = conn.execute('SELECT * FROM reviews WHERE book_id = ? AND student_id = ?',
                              (book_id, session['user_id'])).fetchone()
    
    conn.close()
    return render_template('view_book.html', book=book, reviews=reviews, user_review=user_review)

@app.route('/student/review/<int:book_id>', methods=['POST'])
@role_required('student')
def add_review(book_id):
    comment = request.form.get('comment')
    rating = request.form.get('rating')
    
    if not all([comment, rating]):
        flash('Comment and rating are required.', 'danger')
        return redirect(url_for('view_book', book_id=book_id))
    
    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            raise ValueError
    except ValueError:
        flash('Invalid rating. Please select between 1 and 5.', 'danger')
        return redirect(url_for('view_book', book_id=book_id))
    
    conn = get_db()
    
    # Check if user already reviewed
    existing = conn.execute('SELECT * FROM reviews WHERE book_id = ? AND student_id = ?',
                           (book_id, session['user_id'])).fetchone()
    
    if existing:
        # Update existing review
        conn.execute('UPDATE reviews SET comment = ?, rating = ? WHERE book_id = ? AND student_id = ?',
                    (comment, rating, book_id, session['user_id']))
        flash('Review updated successfully!', 'success')
    else:
        # Add new review
        conn.execute('INSERT INTO reviews (book_id, student_id, comment, rating) VALUES (?, ?, ?, ?)',
                    (book_id, session['user_id'], comment, rating))
        flash('Review added successfully!', 'success')
    
    conn.commit()
    conn.close()
    
    return redirect(url_for('view_book', book_id=book_id))

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # Create uploads folder if it doesn't exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    # Initialize database
    init_db()
    # Run app
    app.run(debug=True, host='0.0.0.0', port=5000)