import sqlite3
import datetime
import os# Database setup
DB_PATH = "resumes.db"

def get_db_connection():
    # Use a longer timeout (e.g., 30s) to handle concurrent writes better
    conn = sqlite3.connect(DB_PATH, timeout=30)
    return conn

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    
    # 1. Create Jobs Table (v5)
    c.execute('''
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            description TEXT,
            created_at TIMESTAMP,
            status TEXT DEFAULT 'open'
        )
    ''')
    
    # 2. Resumes Table
    c.execute('''
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            upload_time TIMESTAMP,
            raw_text TEXT,
            clean_text TEXT,
            interview_questions TEXT,
            status TEXT DEFAULT 'pending',
            score INTEGER DEFAULT 0,
            tags TEXT,
            interview_notes TEXT,
            job_id INTEGER,
            match_analysis TEXT
        )
    ''')
    
    # Migrations
    # v3: interview_questions, status
    try:
        c.execute('SELECT interview_questions FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN interview_questions TEXT')
        c.execute('ALTER TABLE resumes ADD COLUMN status TEXT DEFAULT "pending"')
    
    # v4: score, tags, interview_notes
    try:
        c.execute('SELECT score FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN score INTEGER DEFAULT 0')
        c.execute('ALTER TABLE resumes ADD COLUMN tags TEXT')
        c.execute('ALTER TABLE resumes ADD COLUMN interview_notes TEXT')
        
    # v5: job_id, match_analysis
    try:
        c.execute('SELECT job_id FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN job_id INTEGER DEFAULT 0')
        c.execute('ALTER TABLE resumes ADD COLUMN match_analysis TEXT')
        print("Database migrated: Added v5 columns (job_id, match_analysis).")

    # v6: structured_resume (for formatted display)
    try:
        c.execute('SELECT structured_resume FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN structured_resume TEXT')
        print("Database migrated: Added v6 columns (structured_resume).")

    # v7: candidate_name (extracted from LLM)
    try:
        c.execute('SELECT candidate_name FROM resumes LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE resumes ADD COLUMN candidate_name TEXT')
        print("Database migrated: Added v7 columns (candidate_name).")

    # v8: Interviewers Table
    c.execute('''
        CREATE TABLE IF NOT EXISTS interviewers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            identity TEXT,
            focus TEXT,
            is_default INTEGER DEFAULT 0
        )
    ''')
    
    # Insert default interviewers if empty
    c.execute('SELECT count(*) FROM interviewers')
    if c.fetchone()[0] == 0:
        default_interviewers = [
            ("技术初面", "技术组长", "基础技术栈掌握情况、编码规范、学习能力", 1),
            ("技术终面", "技术总监", "系统架构设计能力、解决复杂问题能力、技术视野", 0),
            ("HR 面试", "HRBP", "稳定性、沟通能力、薪资匹配度、文化价值观", 0)
        ]
        c.executemany('INSERT INTO interviewers (name, identity, focus, is_default) VALUES (?, ?, ?, ?)', default_interviewers)
        print("Database initialized: Added default interviewers.")

    conn.commit()
    conn.close()

# --- Interviewer CRUD ---
def get_all_interviewers():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT id, name, identity, focus, is_default FROM interviewers')
    rows = c.fetchall()
    conn.close()
    return rows

def create_interviewer(name, identity, focus):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('INSERT INTO interviewers (name, identity, focus) VALUES (?, ?, ?)', (name, identity, focus))
    conn.commit()
    conn.close()

def delete_interviewer(interviewer_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('DELETE FROM interviewers WHERE id = ?', (interviewer_id,))
    conn.commit()
    conn.close()

def update_resume_name(resume_id, name):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('UPDATE resumes SET candidate_name = ? WHERE id = ?', (name, resume_id))
    conn.commit()
    conn.close()

# --- Job CRUD ---
def create_job(title, description):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO jobs (title, description, created_at)
        VALUES (?, ?, ?)
    ''', (title, description, datetime.datetime.now()))
    job_id = c.lastrowid
    conn.commit()
    conn.close()
    return job_id

def get_all_jobs():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT id, title, description, created_at, status FROM jobs ORDER BY created_at DESC')
    rows = c.fetchall()
    conn.close()
    return rows

def get_job_by_id(job_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM jobs WHERE id = ?', (job_id,))
    row = c.fetchone()
    conn.close()
    return row

def update_job(job_id, title, description):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('UPDATE jobs SET title = ?, description = ? WHERE id = ?', (title, description, job_id))
    conn.commit()
    conn.close()

# --- Resume CRUD ---
def save_resume(filename, raw_text, clean_text, job_id=0):
    conn = get_db_connection()
    c = conn.cursor()
    # Check if file already exists (for specific job)
    # Improved Duplicate Check: Check by filename AND content (raw_text length similarity)
    # Or just filename within the same job is enough for basic usage.
    # User requirement: "smartly identify duplicate uploads"
    # If filename exists in this job, we treat it as duplicate and UPDATE it.
    
    c.execute('SELECT id FROM resumes WHERE filename = ? AND job_id = ?', (filename, job_id))
    exists = c.fetchone()
    
    resume_id = None
    if exists:
        # Update existing
        resume_id = exists[0]
        c.execute('''
            UPDATE resumes 
            SET upload_time = ?, raw_text = ?, clean_text = ?, status = 'scrubbed'
            WHERE id = ?
        ''', (datetime.datetime.now(), raw_text, clean_text, resume_id))
    else:
        # Insert new
        c.execute('''
            INSERT INTO resumes (filename, upload_time, raw_text, clean_text, status, job_id)
            VALUES (?, ?, ?, ?, 'scrubbed', ?)
        ''', (filename, datetime.datetime.now(), raw_text, clean_text, job_id))
        resume_id = c.lastrowid
        
    conn.commit()
    conn.close()
    return resume_id, bool(exists)

def delete_resume(resume_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('DELETE FROM resumes WHERE id = ?', (resume_id,))
    conn.commit()
    conn.close()

def update_resume_questions(resume_id, questions):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        UPDATE resumes 
        SET interview_questions = ?, status = 'analyzed'
        WHERE id = ?
    ''', (questions, resume_id))
    conn.commit()
    conn.close()

def update_resume_analysis(resume_id, score, tags, match_analysis=None, structured_resume=None, candidate_name=None):
    conn = get_db_connection()
    c = conn.cursor()
    
    # Build dynamic update query to handle optional fields gracefully
    # But for simplicity, we'll use a comprehensive update if all new fields are provided
    
    if candidate_name:
        c.execute('''
            UPDATE resumes 
            SET score = ?, tags = ?, match_analysis = ?, structured_resume = ?, candidate_name = ?
            WHERE id = ?
        ''', (score, tags, match_analysis, structured_resume, candidate_name, resume_id))
    elif match_analysis and structured_resume:
        c.execute('''
            UPDATE resumes 
            SET score = ?, tags = ?, match_analysis = ?, structured_resume = ?
            WHERE id = ?
        ''', (score, tags, match_analysis, structured_resume, resume_id))
    elif match_analysis:
        c.execute('''
            UPDATE resumes 
            SET score = ?, tags = ?, match_analysis = ?
            WHERE id = ?
        ''', (score, tags, match_analysis, resume_id))
    else:
        c.execute('''
            UPDATE resumes 
            SET score = ?, tags = ?
            WHERE id = ?
        ''', (score, tags, resume_id))
        
    conn.commit()
    conn.close()

def update_interview_notes(resume_id, notes):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        UPDATE resumes 
        SET interview_notes = ?
        WHERE id = ?
    ''', (notes, resume_id))
    conn.commit()
    conn.close()

def get_all_resumes(job_id=None):
    conn = get_db_connection()
    c = conn.cursor()
    
    if job_id is not None:
        c.execute('''
            SELECT id, filename, upload_time, status, score, tags, candidate_name 
            FROM resumes 
            WHERE job_id = ? 
            ORDER BY score DESC, upload_time DESC
        ''', (job_id,))
    else:
        # Fallback: get all
        c.execute('''
            SELECT id, filename, upload_time, status, score, tags, candidate_name 
            FROM resumes 
            ORDER BY upload_time DESC
        ''')
        
    rows = c.fetchall()
    conn.close()
    return rows

def get_resume_by_id(resume_id):
    conn = get_db_connection()
    c = conn.cursor()
    # Explicitly select all columns to avoid confusion
    c.execute('SELECT * FROM resumes WHERE id = ?', (resume_id,))
    row = c.fetchone()
    conn.close()
    return row
