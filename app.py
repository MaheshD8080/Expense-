from flask import Flask, render_template, request, redirect, url_for, flash, session, Response
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import csv

app = Flask(__name__)
app.secret_key = 'super-secret-key'

# ---------------- DATABASE ---------------- #

def get_db():
    conn = sqlite3.connect('expenses.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()

    conn.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        budget REAL DEFAULT 0
    )''')

    conn.execute('''CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        title TEXT NOT NULL,
        amount REAL NOT NULL,
        category TEXT NOT NULL,
        date TEXT NOT NULL,
        description TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )''')

    conn.commit()
    conn.close()

# ---------------- AUTH ---------------- #

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (request.form['username'],
                 generate_password_hash(request.form['password']))
            )
            conn.commit()
            flash('Registration successful!', 'success')
            return redirect(url_for('login'))
        except:
            flash('Username already exists!', 'danger')
        conn.close()

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (request.form['username'],)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], request.form['password']):
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ---------------- DASHBOARD ---------------- #

@app.route('/')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()

    # FILTERING
    category = request.args.get('category')
    start = request.args.get('start')
    end = request.args.get('end')

    query = "SELECT * FROM expenses WHERE user_id=?"
    params = [session['user_id']]

    if category:
        query += " AND category=?"
        params.append(category)

    if start:
        query += " AND date>=?"
        params.append(start)

    if end:
        query += " AND date<=?"
        params.append(end)

    query += " ORDER BY date DESC"

    expenses = conn.execute(query, params).fetchall()

    total = conn.execute(
        "SELECT SUM(amount) as total FROM expenses WHERE user_id=?",
        (session['user_id'],)
    ).fetchone()['total'] or 0

    monthly = conn.execute(
        """SELECT SUM(amount) as total FROM expenses
           WHERE user_id=? AND strftime('%Y-%m', date)=strftime('%Y-%m','now')""",
        (session['user_id'],)
    ).fetchone()['total'] or 0

    budget = conn.execute(
        "SELECT budget FROM users WHERE id=?",
        (session['user_id'],)
    ).fetchone()['budget'] or 0

    conn.close()

    categories = {}
    for e in expenses:
        categories[e['category']] = categories.get(e['category'], 0) + e['amount']

    return render_template(
        'dashboard.html',
        expenses=expenses,
        total=total,
        monthly=monthly,
        categories=categories,
        budget=budget
    )

# ---------------- ADD EXPENSE ---------------- #

@app.route('/add', methods=['POST'])
def add():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    conn.execute(
        '''INSERT INTO expenses
        (user_id, title, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?, ?)''',
        (session['user_id'],
         request.form['title'],
         request.form['amount'],
         request.form['category'],
         request.form['date'],
         request.form.get('description', ''))
    )
    conn.commit()
    conn.close()

    flash('Expense added!', 'success')
    return redirect(url_for('dashboard'))

# ---------------- EDIT EXPENSE ---------------- #

@app.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()

    if request.method == 'POST':
        conn.execute(
            '''UPDATE expenses SET
               title=?, amount=?, category=?, date=?, description=?
               WHERE id=? AND user_id=?''',
            (request.form['title'],
             request.form['amount'],
             request.form['category'],
             request.form['date'],
             request.form.get('description', ''),
             id,
             session['user_id'])
        )
        conn.commit()
        conn.close()
        flash('Expense updated!', 'success')
        return redirect(url_for('dashboard'))

    expense = conn.execute(
        "SELECT * FROM expenses WHERE id=? AND user_id=?",
        (id, session['user_id'])
    ).fetchone()

    conn.close()
    return render_template('edit_expense.html', expense=expense)

# ---------------- DELETE ---------------- #

@app.route('/delete/<int:id>')
def delete(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    conn.execute(
        "DELETE FROM expenses WHERE id=? AND user_id=?",
        (id, session['user_id'])
    )
    conn.commit()
    conn.close()

    flash('Expense deleted!', 'success')
    return redirect(url_for('dashboard'))

# ---------------- BUDGET ---------------- #

@app.route('/set_budget', methods=['POST'])
def set_budget():
    conn = get_db()
    conn.execute(
        "UPDATE users SET budget=? WHERE id=?",
        (request.form['budget'], session['user_id'])
    )
    conn.commit()
    conn.close()

    flash('Budget updated!', 'success')
    return redirect(url_for('dashboard'))

# ---------------- EXPORT CSV ---------------- #

@app.route('/export')
def export():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    expenses = conn.execute(
        "SELECT * FROM expenses WHERE user_id=?",
        (session['user_id'],)
    ).fetchall()
    conn.close()

    def generate():
        yield 'Title,Amount,Category,Date,Description\n'
        for e in expenses:
            yield f"{e['title']},{e['amount']},{e['category']},{e['date']},{e['description']}\n"

    return Response(generate(),
                    mimetype='text/csv',
                    headers={"Content-Disposition": "attachment;filename=expenses.csv"})

# ---------------- REPORTS ---------------- #

@app.route('/reports')
def reports():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()

    monthly_data = conn.execute("""
        SELECT strftime('%Y-%m', date) as month,
               SUM(amount) as total
        FROM expenses
        WHERE user_id=?
        GROUP BY month
        ORDER BY month
    """, (session['user_id'],)).fetchall()

    conn.close()

    months = [row['month'] for row in monthly_data]
    totals = [row['total'] for row in monthly_data]

    return render_template('reports.html', months=months, totals=totals)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
