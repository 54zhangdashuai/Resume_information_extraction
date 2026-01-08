# DeepResume v5.0 Upgrade Plan

## 1. Database Migration & Backend Logic (`db_utils.py`)
- **Schema Update**:
    - Create new table `jobs` (`id`, `title`, `description`, `created_at`).
    - Add columns to `resumes`: `job_id`, `match_score`, `match_analysis`.
- **New Functions**:
    - `create_job(title, description)`: Create a new job position.
    - `get_all_jobs()`: Retrieve list of jobs.
    - `get_job_by_id(id)`: Get job details.
    - `update_job(id, title, description)`: Edit job details.
- **Updated Functions**:
    - `save_resume`: Add `job_id` parameter.
    - `get_all_resumes`: Add `job_id` filter to retrieve resumes for a specific job.

## 2. AI Logic Upgrade (`llm_utils.py`)
- **Prompt Engineering**:
    - Inject `Job Description (JD)` into the system prompt.
    - Update instructions to perform "Resume vs JD" gap analysis.
    - Output structured "Match Analysis" (Pros/Cons/Missing Skills).

## 3. UI Refactoring (`app.py`)
- **Navigation Structure**:
    - **Sidebar**: Focus on **Job Management** (List Jobs, Add Job).
- **Main Views**:
    - **Job Dashboard**:
        - Tab 1: **Job Details** (View/Edit JD).
        - Tab 2: **Candidate Pool** (List resumes for this job).
        - Tab 3: **Batch Import** (Upload PDF specifically for this job).
    - **Candidate Detail**:
        - Display "Match Score" based on JD.
        - Show "Match Analysis" report.
        - Interview questions & notes.

## Execution Order
1.  Stop running Streamlit server.
2.  Update `db_utils.py` (Schema & CRUD).
3.  Update `llm_utils.py` (Prompt).
4.  Update `app.py` (UI Overhaul).
5.  Restart Streamlit and Verify.