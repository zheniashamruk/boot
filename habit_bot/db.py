import sqlite3
from config import DB_PATH

def get_connection():
    return sqlite3.connect(DB_PATH)

def init_database():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                created_date TEXT
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS habits (
                habit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT,
                created_date TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS habit_entries (
                entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
                habit_id INTEGER,
                date TEXT,
                status TEXT DEFAULT 'completed',
                mark_type TEXT DEFAULT 'green',
                FOREIGN KEY (habit_id) REFERENCES habits (habit_id)
            )
        ''')
        conn.commit()

def add_user(user_id, username):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            'INSERT OR IGNORE INTO users (user_id, username, created_date) VALUES (?, ?, datetime("now"))',
            (user_id, username)
        )
        conn.commit()

def add_habit(user_id, name):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO habits (user_id, name, created_date) VALUES (?, ?, datetime("now"))',
            (user_id, name)
        )
        conn.commit()

def get_habits(user_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT habit_id, name FROM habits WHERE user_id = ?', (user_id,))
        return cursor.fetchall()

def add_entry(habit_id, date, mark_type):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            'INSERT OR REPLACE INTO habit_entries (habit_id, date, status, mark_type) VALUES (?, ?, "completed", ?)',
            (habit_id, date, mark_type)
        )
        conn.commit()

def clear_habits(user_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT habit_id FROM habits WHERE user_id = ?', (user_id,))
        habit_ids = [row[0] for row in cursor.fetchall()]
        for habit_id in habit_ids:
            cursor.execute('DELETE FROM habit_entries WHERE habit_id = ?', (habit_id,))
        cursor.execute('DELETE FROM habits WHERE user_id = ?', (user_id,))
        conn.commit()

def count_habits(user_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM habits WHERE user_id = ?', (user_id,))
        return cursor.fetchone()[0]

def get_habit_name(habit_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT name FROM habits WHERE habit_id = ?', (habit_id,))
        result = cursor.fetchone()
        return result[0] if result else None

def get_trained_dates(user_id, habit_id=None, start=None, end=None):
    with get_connection() as conn:
        cursor = conn.cursor()
        if habit_id:
            cursor.execute('''
                SELECT DISTINCT date, mark_type FROM habit_entries
                WHERE habit_id = ? AND date BETWEEN ? AND ?
                ORDER BY date
            ''', (habit_id, start, end))
        else:
            cursor.execute('''
                SELECT DISTINCT date, mark_type FROM habit_entries
                JOIN habits ON habit_entries.habit_id = habits.habit_id
                WHERE habits.user_id = ? AND date BETWEEN ? AND ?
                ORDER BY date
            ''', (user_id, start, end))
        return cursor.fetchall()

def get_stats(user_id, since):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT habit_id, name FROM habits WHERE user_id = ?', (user_id,))
        habits = cursor.fetchall()
        cursor.execute('''
            SELECT COUNT(DISTINCT date) FROM habit_entries
            JOIN habits ON habit_entries.habit_id = habits.habit_id
            WHERE habits.user_id = ? AND date >= ?
        ''', (user_id, since))
        days_trained = cursor.fetchone()[0]
        cursor.execute('''
            WITH dates AS (
                SELECT DISTINCT date FROM habit_entries
                JOIN habits ON habit_entries.habit_id = habits.habit_id
                WHERE habits.user_id = ?
                ORDER BY date DESC
            )
            SELECT COUNT(*) FROM (
                SELECT date, JULIANDAY(date) - JULIANDAY(LAG(date) OVER (ORDER BY date)) as diff
                FROM dates
            ) WHERE diff = 1
        ''', (user_id,))
        streak = cursor.fetchone()[0] or 0
        return habits, days_trained, streak

def delete_habit(habit_id):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM habit_entries WHERE habit_id = ?', (habit_id,))
        cursor.execute('DELETE FROM habits WHERE habit_id = ?', (habit_id,))
        conn.commit()