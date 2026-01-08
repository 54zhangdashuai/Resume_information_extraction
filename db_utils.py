import sqlite3
import datetime
import os

DB_PATH = "resumes.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            upload_time TIMESTAMP,
            raw_text TEXT,
            clean_text TEXT
        )
    ''')
    conn.commit()
    conn.close()

def save_resume(filename, raw_text, clean_text):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        INSERT INTO resumes (filename, upload_time, raw_text, clean_text)
        VALUES (?, ?, ?, ?)
    ''', (filename, datetime.datetime.now(), raw_text, clean_text))
    conn.commit()
    conn.close()

def get_all_resumes():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT id, filename, upload_time FROM resumes ORDER BY upload_time DESC')
    rows = c.fetchall()
    conn.close()
    return rows

def get_resume_by_id(resume_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT * FROM resumes WHERE id = ?', (resume_id,))
    row = c.fetchone()
    conn.close()
    return row
