import sqlite3
import datetime
import os

DB_PATH = "resumes.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Create table with new columns if not exists
    # Note: For existing DB, we might need migration. 
    # For simplicity in this MVP, we'll check if columns exist or create new table.
    c.execute('''
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            upload_time TIMESTAMP,
            raw_text TEXT,
            clean_text TEXT,
            interview_questions TEXT,
            status TEXT DEFAULT 'pending'
        )
    ''')
    
    # Simple migration check: check if 'interview_questions' column exists
    try:
        c.execute('SELECT interview_questions FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN interview_questions TEXT')
        c.execute('ALTER TABLE resumes ADD COLUMN status TEXT DEFAULT "pending"')
    
    # v4 Migrations: score, tags, interview_notes
    try:
        c.execute('SELECT score FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN score INTEGER DEFAULT 0')
        c.execute('ALTER TABLE resumes ADD COLUMN tags TEXT')
        c.execute('ALTER TABLE resumes ADD COLUMN interview_notes TEXT')
        print("Database migrated: Added v4 columns (score, tags, interview_notes).")

    conn.commit()
    conn.close()

def save_resume(filename, raw_text, clean_text):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Check if file already exists to avoid duplicates (optional but good)
    c.execute('SELECT id FROM resumes WHERE filename = ?', (filename,))
    exists = c.fetchone()
    
    if exists:
        # Update existing
        c.execute('''
            UPDATE resumes 
            SET upload_time = ?, raw_text = ?, clean_text = ?, status = 'scrubbed'
            WHERE filename = ?
        ''', (datetime.datetime.now(), raw_text, clean_text, filename))
    else:
        # Insert new
        c.execute('''
            INSERT INTO resumes (filename, upload_time, raw_text, clean_text, status)
            VALUES (?, ?, ?, ?, 'scrubbed')
        ''', (filename, datetime.datetime.now(), raw_text, clean_text))
        
    conn.commit()
    conn.close()

def update_resume_questions(resume_id, questions):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        UPDATE resumes 
        SET interview_questions = ?, status = 'analyzed'
        WHERE id = ?
    ''', (questions, resume_id))
    conn.commit()
    conn.close()

def update_resume_analysis(resume_id, score, tags):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        UPDATE resumes 
        SET score = ?, tags = ?
        WHERE id = ?
    ''', (score, tags, resume_id))
    conn.commit()
    conn.close()

def update_interview_notes(resume_id, notes):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        UPDATE resumes 
        SET interview_notes = ?
        WHERE id = ?
    ''', (notes, resume_id))
    conn.commit()
    conn.close()

def get_all_resumes():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Return basic info for list
    c.execute('SELECT id, filename, upload_time, status, score, tags FROM resumes ORDER BY upload_time DESC')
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
