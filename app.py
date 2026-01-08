import streamlit as st
import pandas as pd
import os
import time
from dotenv import load_dotenv
from db_utils import init_db, save_resume, get_all_resumes, get_resume_by_id, update_resume_questions, update_resume_analysis, update_interview_notes, create_job, get_all_jobs, get_job_by_id, update_job, delete_resume, get_all_interviewers, create_interviewer, delete_interviewer, update_resume_name
from pdf_utils import extract_text_from_pdf
from scrubber import PrivacyScrubber
from llm_utils import generate_analysis, generate_questions_only, extract_name_from_filename
import re
import threading
from concurrent.futures import ThreadPoolExecutor
import os

# Load environment variables
load_dotenv()

# Initialize Database
init_db()

# --- Background Worker Functions ---
def re_ocr_task(resumes_to_process):
    """
    Worker thread for batch OCR re-scan.
    NOTE: This is CPU intensive and slow.
    """
    total = len(resumes_to_process)
    print(f"Background OCR Re-scan Started: {total} items")
    
    # We can't easily re-read the original PDF bytes unless we stored them?
    # Wait, our current DB design only stores extracted text (raw_text).
    # We DO NOT store the original PDF binary in DB.
    # We only have the filename.
    # Unless the user is running locally and the files are in a known path?
    # Or we assume the user just uploaded them?
    # Ah, 'save_resume' takes filename, raw_text.
    # If we want to RE-SCAN, we need the original file content.
    # 
    # Current limitation: We cannot re-scan files that are not physically present or stored in DB as BLOB.
    # But for a local Streamlit app, usually we might not have access to the original uploaded file path 
    # after the upload session ends (Streamlit cleans up temp files).
    # 
    # WORKAROUND: We can only re-scan if we ask user to re-upload OR if we had stored the file.
    # Since we didn't store the file, we can't truly "re-scan" old resumes from DB.
    # 
    # HOWEVER, the user asked to "add a manual forced OCR scan feature" implies they might upload again?
    # OR they assume we have the files.
    # 
    # Let's check 'save_resume'. It saves filename.
    # If this is a local app running on D:\project..., maybe the files are in a folder?
    # The user instruction was "batch re-scan all resumes in current job".
    # If we don't have the files, we can't do it.
    # 
    # Let's assume for this feature to work, we might need to store the PDF bytes in DB or disk.
    # BUT, changing DB schema to store BLOBs now might be heavy.
    # 
    # ALTERNATIVE: The user just said "extract_text_from_pdf" supports force_ocr.
    # If we can't access the file, we can't re-ocr.
    # 
    # WAIT, if the user just uploaded them in the current session? No, "all resumes in job".
    # 
    # Let's look at how we save.
    # save_resume(f.name, raw, clean...)
    # We don't save the file path on disk.
    # 
    # CRITICAL: We need to inform the user or implementing a file storage mechanism.
    # For now, let's implement a "Re-upload & Force OCR" flow?
    # Or maybe the user implies we should just re-process the TEXT? No, OCR needs image.
    # 
    # Let's assume we can't re-scan without the file.
    # But wait, maybe I can add a "Force OCR" checkbox to the IMPORT tab?
    # And a "Batch Re-process" that only re-analyzes text?
    # 
    # User said: "add a manual one-click comprehensive OCR scan function, scan all resumes of current job again".
    # This strongly implies they think we have the files.
    # 
    # Let's check if we can store files.
    # I will add a `uploads` folder and save PDF files there when uploading.
    # This allows re-scanning later.
    
    pass

def background_ocr_task(resumes_to_process, uploads_dir):
    total = len(resumes_to_process)
    print(f"Background OCR Re-scan Started: {total} items")
    
    for i, r in enumerate(resumes_to_process):
        # r: (id, filename, ...)
        r_id = r[0]
        filename = r[1]
        file_path = os.path.join(uploads_dir, filename)
        
        if os.path.exists(file_path):
            try:
                with open(file_path, "rb") as f:
                    file_bytes = f.read()
                
                # Force OCR
                new_raw_text = extract_text_from_pdf(file_bytes, force_ocr=True)
                clean_text = PrivacyScrubber().scrub(new_raw_text)
                
                # Update DB
                # We need a function to update raw_text
                # save_resume checks existence by filename and updates if exists.
                # So we can just call save_resume with the same filename.
                # But we need job_id. 'r' doesn't have job_id in get_all_resumes result?
                # get_all_resumes(job_id) returns resumes for that job.
                # We can pass job_id to this task.
                
                # Actually save_resume handles update if filename matches.
                # We need to ensure we pass the correct job_id.
                # We'll pass job_id to this function.
                pass 
                
            except Exception as e:
                print(f"Re-scan failed for {filename}: {e}")
        else:
            print(f"File not found for re-scan: {filename}")
            
    print("Background OCR Completed")

def process_single_analysis(r, api_key, context, total, i):
    """Helper for concurrent analysis"""
    try:
        # r: (id, filename, upload_time, status, score, tags, candidate_name)
        r_id = r[0]
        # Need raw_text for scrubbing with mapping
        full_data = get_resume_by_id(r_id) 
        if not full_data: return
        
        # full_data: (id, filename, upload_time, raw_text, clean_text, ...)
        # We use raw_text (index 3) and scrub it with mapping
        raw_text = full_data[3]
        if not raw_text:
             # Fallback to clean_text if raw is missing (shouldn't happen)
             scrubbed_text = full_data[4]
             pii_map = {}
        else:
             scrubbed_text, pii_map = PrivacyScrubber().scrub_with_mapping(raw_text)
        
        # Only generate analysis using the dynamically scrubbed text
        analysis_res = generate_analysis(api_key, context, scrubbed_text)
        
        # Restore PII in the response
        if pii_map:
            for placeholder, real_val in pii_map.items():
                analysis_res = analysis_res.replace(placeholder, real_val)
        
        # Parse
        score, tags, match_analysis, structured_resume, candidate_name = parse_analysis_result(analysis_res)
        update_resume_analysis(r_id, score, tags, match_analysis, structured_resume, candidate_name)
        print(f"Analyzed {r[1]}")
        
    except Exception as e:
        print(f"Analysis failed for {r[1]}: {e}")

def background_analysis_task(resumes_to_process, api_key, context):
    """
    Worker thread for batch analysis using ThreadPoolExecutor for concurrency.
    resumes_to_process: list of resume tuples or dicts
    """
    total = len(resumes_to_process)
    print(f"Background Analysis Started: {total} items")
    
    # Use max_workers=5 to avoid hitting API rate limits too hard
    with ThreadPoolExecutor(max_workers=5) as executor:
        for i, r in enumerate(resumes_to_process):
            executor.submit(process_single_analysis, r, api_key, context, total, i)
            
    print("Background Analysis Completed")

def process_single_question(r, api_key, context, total, i):
    """Helper for concurrent question generation"""
    try:
        r_id = r[0]
        full_data = get_resume_by_id(r_id)
        if not full_data: return
        
        # Use existing analysis if available to guide questions
        analysis_context = ""
        if len(full_data) > 11 and full_data[11]:
            analysis_context = f"匹配分析：{full_data[11]}"
            
        questions = generate_questions_only(api_key, context, full_data[4], analysis_context)
        update_resume_questions(r_id, questions)
        print(f"Questions generated for {r[1]}")
        
    except Exception as e:
        print(f"Questions failed for {r[1]}: {e}")

def background_questions_task(resumes_to_process, api_key, context):
    """
    Worker thread for batch questions using ThreadPoolExecutor.
    """
    total = len(resumes_to_process)
    print(f"Background Questions Started: {total} items")
    
    with ThreadPoolExecutor(max_workers=5) as executor:
        for i, r in enumerate(resumes_to_process):
            executor.submit(process_single_question, r, api_key, context, total, i)
            
    print("Background Questions Completed")

def parse_analysis_result(text):
    """
    Simple parser to extract score, tags, match analysis, structured resume, AND candidate name.
    """
    score = 0
    tags = ""
    match_analysis = ""
    structured_resume = ""
    candidate_name = ""
    
    try:
        # Extract Name
        name_match = re.search(r'\*\*姓名\*\*:\s*(.*)', text)
        if name_match:
            candidate_name = name_match.group(1).strip()

        # Extract Score
        score_match = re.search(r'\*\*评分\*\*:\s*(\d+)', text)
        if score_match:
            score = int(score_match.group(1))
            
        # Extract Tags
        tags_match = re.search(r'\*\*标签\*\*:\s*(.*)', text)
        if tags_match:
            tags = tags_match.group(1).strip()
            
        # Extract Match Analysis (between Match Analysis header and Structured Resume header)
        # Note: Now analysis result stops at structured resume, no interview questions
        # Using DOTALL flag via (?s)
        analysis_match = re.search(r'(?s)\*\*匹配分析\*\*:(.*?)# 精美简历', text)
        if analysis_match:
            match_analysis = analysis_match.group(1).strip()
            
        # Extract Structured Resume (from Structured Resume header to end)
        resume_match = re.search(r'(?s)# 精美简历(.*)', text)
        if resume_match:
            structured_resume = resume_match.group(1).strip()
            
    except Exception as e:
        print(f"Error parsing analysis: {e}")
        
    return score, tags, match_analysis, structured_resume, candidate_name

# Page Config
st.set_page_config(page_title="DeepResume ATS", layout="wide", initial_sidebar_state="expanded")

# Initialize Session State for Job Selection
if 'selected_job_id' not in st.session_state:
    st.session_state['selected_job_id'] = None

# Sidebar
with st.sidebar:
    st.title("DeepResume ATS 🏢")
    st.caption("v5.0 岗位导向招聘系统")
    st.markdown("---")
    
    # API Check
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        st.error("⚠️ 缺少 DEEPSEEK_API_KEY")
    
    # Interviewer Persona Management
    st.subheader("🕵️ 面试官身份")
    
    # Fetch interviewers
    interviewers = get_all_interviewers() # [(id, name, identity, focus, is_default), ...]
    
    # Create a mapping for selectbox
    int_options = {f"{i[1]} ({i[2]})": i[0] for i in interviewers}
    
    # Selection
    selected_int_label = st.selectbox("当前身份", list(int_options.keys()))
    selected_int_id = int_options[selected_int_label]
    
    # Get details of selected interviewer
    current_interviewer = next(i for i in interviewers if i[0] == selected_int_id)
    # current_interviewer: (id, name, identity, focus, is_default)
    
    with st.expander("查看/编辑考察侧重"):
        st.info(f"**身份**: {current_interviewer[2]}")
        st.write(f"**关注点**: {current_interviewer[3]}")
    
    # Add New Interviewer
    with st.expander("➕ 新增面试官"):
        with st.form("new_int_form"):
            n_name = st.text_input("名称", placeholder="e.g. 交叉面")
            n_identity = st.text_input("角色", placeholder="e.g. 架构师")
            n_focus = st.text_area("关注点", placeholder="e.g. 分布式系统、中间件原理")
            if st.form_submit_button("添加"):
                create_interviewer(n_name, n_identity, n_focus)
                st.success("已添加")
                st.rerun()

    st.markdown("---")
    
    # Job Management Section
    st.subheader("📂 招聘岗位")
    
    # Progress Indicator (for background tasks)
    # Simple check: Count resumes with score>0 vs total
    # This is a rough proxy for "Analyzed" status
    current_selected_job_id = st.session_state.get('selected_job_id')
    if current_selected_job_id:
        st.divider()
        st.markdown("### 📊 处理进度")
        # We need to fetch count efficiently
        # get_all_resumes returns list, len is cheap enough for local
        current_resumes = get_all_resumes(current_selected_job_id)
        if current_resumes:
            total_cnt = len(current_resumes)
            # Count those with score > 0 (meaning analyzed)
            analyzed_cnt = sum(1 for r in current_resumes if r[4] > 0)
            
            progress_val = analyzed_cnt / total_cnt if total_cnt > 0 else 0
            st.progress(progress_val)
            st.caption(f"已分析: {analyzed_cnt} / {total_cnt}")
            
            if st.button("🔄 刷新状态"):
                st.rerun()
    
    # Add New Job Button
    with st.expander("➕ 新建岗位"):
        with st.form("new_job_form"):
            new_title = st.text_input("岗位名称", placeholder="e.g. 高级Java开发")
            new_jd = st.text_area("职位描述 (JD)", placeholder="在此粘贴详细 JD...", height=200)
            submitted = st.form_submit_button("创建")
            if submitted and new_title:
                create_job(new_title, new_jd)
                st.success("创建成功!")
                st.rerun()

    # Job List
    jobs = get_all_jobs() # [(id, title, description, created_at, status), ...]
    
    # "All Jobs" option or clear selection
    if st.button("🏠 岗位大厅 (首页)", use_container_width=True):
        st.session_state['selected_job_id'] = None
        st.rerun()
    
    # Helper to fix names from filenames
    def fix_names_from_filenames(job_id, api_key):
        resumes = get_all_resumes(job_id)
        
        # Process ALL resumes to ensure names are correct/updated
        to_fix = resumes
        
        if not to_fix:
            st.toast("当前岗位没有简历")
            return 0
            
        count = 0
        total_fix = len(to_fix)
        progress_text = "AI 正在全量分析文件名..."
        my_bar = st.progress(0, text=progress_text)

        # Use ThreadPool to call LLM concurrently
        # Reduce max_workers to 3 to be safer with rate limits
        with ThreadPoolExecutor(max_workers=3) as executor:
            # Map futures to resume IDs
            future_to_id = {
                executor.submit(extract_name_from_filename, api_key, r[1]): r[0] 
                for r in to_fix
            }
            
            # Use as_completed to update progress bar in real-time
            from concurrent.futures import as_completed
            completed_count = 0
            
            for future in as_completed(future_to_id):
                r_id = future_to_id[future]
                completed_count += 1
                my_bar.progress(completed_count / total_fix, text=f"正在分析 ({completed_count}/{total_fix})...")
                
                try:
                    name = future.result()
                    # Only update if we got a valid name different from "未知候选人"
                    if name and name != "未知候选人":
                        update_resume_name(r_id, name)
                        count += 1
                except Exception as e:
                    print(f"Failed to fix name for resume {r_id}: {e}")
        
        my_bar.empty()
        return count

    if st.session_state.get('selected_job_id'):
        st.markdown("---")
        # Removed standalone button as it moved to sidebar
        
    st.markdown("---")
    
    for job in jobs:
        # job: (id, title, ...)
        label = f"📁 {job[1]}"
        if st.session_state['selected_job_id'] == job[0]:
            st.markdown(f"**👉 {label}**")
        else:
            if st.button(label, key=f"job_btn_{job[0]}", use_container_width=True):
                st.session_state['selected_job_id'] = job[0]
                st.rerun()

# Main Content Logic
selected_job_id = st.session_state['selected_job_id']

if selected_job_id is None:
    # --- Dashboard View ---
    st.title("🏢 招聘控制台")
    st.info("👈 请在左侧选择一个岗位，或新建岗位开始招聘。")
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("招聘中岗位", len(jobs))
    with col2:
        all_resumes = get_all_resumes() # get all
        st.metric("总人才库", len(all_resumes))
    
    st.markdown("### 最新动态")
    # Show recent resumes across all jobs
    if all_resumes:
        # Simple dataframe view
        # get_all_resumes returns: (id, filename, upload_time, status, score, tags, candidate_name)
        # We have 7 columns in data, so we need 7 headers
        df = pd.DataFrame(all_resumes, columns=['ID', '文件', '上传时间', '状态', '评分', '标签', '候选人姓名'])
        
        # Display logic: Show '候选人姓名' if available, otherwise '文件'
        df['显示名称'] = df.apply(lambda x: x['候选人姓名'] if x['候选人姓名'] else x['文件'], axis=1)
        
        st.dataframe(df[['显示名称', '上传时间', '状态', '评分']], use_container_width=True)

else:
    # --- Job Detail View ---
    job_data = get_job_by_id(selected_job_id)
    # job_data: (id, title, description, created_at, status)
    
    st.title(f"📁 {job_data[1]}")
    
    # Tabs for Job Management
    tab_overview, tab_candidates, tab_import = st.tabs(["📋 岗位概览", "👥 人才库", "📥 导入简历"])
    
    with tab_overview:
        st.subheader("职位描述 (JD)")
        with st.form("edit_jd_form"):
            jd_input = st.text_area("JD 内容", value=job_data[2], height=300)
            save_jd = st.form_submit_button("更新 JD")
            if save_jd:
                update_job(selected_job_id, job_data[1], jd_input)
                st.success("JD 已更新")
                st.rerun()
                
    with tab_candidates:
        # Get resumes for this job
        job_resumes = get_all_resumes(job_id=selected_job_id)
        
        if not job_resumes:
            st.info("📭 该岗位暂无简历，请去“导入简历”标签页上传。")
        else:
            # Layout: Left List, Right Detail (Adjusted ratio)
            col_list, col_detail = st.columns([1, 3])
            
            with col_list:
                st.subheader("候选人列表")
                
                # Batch Action Buttons
                col_batch_1, col_batch_2 = st.columns(2)
                with col_batch_1:
                    if st.button("🚀 全员智能分析", type="primary", help="批量生成评分、标签、匹配分析与精美简历"):
                        if not api_key:
                            st.error("请配置 API Key")
                        else:
                            # Start Background Thread
                            context = {
                                "identity": "面试官",
                                "position": job_data[1],
                                "job_description": job_data[2]
                            }
                            t = threading.Thread(target=background_analysis_task, args=(job_resumes, api_key, context))
                            t.start()
                            st.toast("✅ 后台分析已启动！你可以自由浏览其他页面。")
                            time.sleep(1)
                            st.rerun()

                with col_batch_2:
                    if st.button("🤖 全员面试题生成", help="基于分析结果批量生成面试题"):
                        if not api_key:
                            st.error("请配置 API Key")
                        else:
                            # Start Background Thread
                            context = {
                                "identity": current_interviewer[2], # identity from DB
                                "focus": current_interviewer[3],    # focus from DB
                                "position": job_data[1],
                                "job_description": job_data[2]
                            }
                            t = threading.Thread(target=background_questions_task, args=(job_resumes, api_key, context))
                            t.start()
                            st.toast("✅ 后台出题已启动！你可以自由浏览其他页面。")
                            time.sleep(1)
                            st.rerun()
                
                # Selection List
                # Use session state to track selected resume in this view
                current_ids = [r[0] for r in job_resumes]
                if 'selected_resume_id' not in st.session_state or st.session_state['selected_resume_id'] not in current_ids:
                    st.session_state['selected_resume_id'] = job_resumes[0][0] if job_resumes else None
                
                # CSS for compact list
                st.markdown("""
                <style>
                .stButton button {
                    height: auto;
                    padding-top: 5px;
                    padding-bottom: 5px;
                }
                div[data-testid="column"] {
                    gap: 0px;
                }
                </style>
                """, unsafe_allow_html=True)
                
                for r in job_resumes:
                    # r: (id, filename, upload_time, status, score, tags, candidate_name)
                    # Use extracted name if available, else clean filename
                    if len(r) > 6 and r[6]:
                        display_name = r[6]
                    else:
                        display_name = r[1].replace(".pdf", "").replace(".PDF", "")
                    
                    # Shorten if too long
                    if len(display_name) > 10:
                        display_name = display_name[:9] + ".."
                        
                    label = f"{display_name} | {r[4]}"
                    col_res_btn, col_res_del = st.columns([5, 1])
                    with col_res_btn:
                        # Use help tooltip to show full name
                        if st.button(label, key=f"res_{r[0]}", use_container_width=True, help=r[1]):
                            st.session_state['selected_resume_id'] = r[0]
                    with col_res_del:
                        if st.button("🗑️", key=f"del_{r[0]}", help="删除"):
                            delete_resume(r[0])
                            # If deleting current selection, reset selection
                            if st.session_state['selected_resume_id'] == r[0]:
                                st.session_state['selected_resume_id'] = None
                            st.rerun()
            
            with col_detail:
                if st.session_state['selected_resume_id']:
                    r_id = st.session_state['selected_resume_id']
                    r_data = get_resume_by_id(r_id)
                    # r_data: (id, filename, upload_time, raw_text, clean_text, interview_questions, status, score, tags, interview_notes, job_id, match_analysis, structured_resume)
                    # Schema index: 12 -> structured_resume
                    
                    if not r_data:
                         st.warning("该简历已被删除")
                    else:
                        st.subheader(f"📄 {r_data[1]}")
                        
                        # Top Metrics
                        m1, m2 = st.columns([1, 3])
                        m1.metric("匹配评分", f"{r_data[7]}", delta_color="normal")
                        m2.write(f"**标签**: {r_data[8]}")
                        
                        # Tabs
                        sub_tab1, sub_tab2, sub_tab_q, sub_tab3 = st.tabs(["📄 简历原文", "🤖 智能分析", "❓ 智能面试题", "📝 面试记录"])
                        
                        with sub_tab1:
                            # Display Structured Resume if available, else Raw formatted
                            if len(r_data) > 12 and r_data[12]: # structured_resume exists
                                st.markdown("### 精美简历 (AI 重构)")
                                
                                # Inject Custom CSS for Resume Styling
                                st.markdown("""
                                    <style>
                                    .resume-container {
                                        background-color: #ffffff;
                                        padding: 30px;
                                        border-radius: 5px;
                                        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
                                        font-family: 'Helvetica', 'Arial', sans-serif;
                                        color: #333;
                                        line-height: 1.6;
                                    }
                                    .resume-container h1 {
                                        color: #2c3e50;
                                        border-bottom: 2px solid #3498db;
                                        padding-bottom: 10px;
                                        margin-bottom: 20px;
                                    }
                                    .resume-container h2 {
                                        color: #34495e;
                                        margin-top: 25px;
                                        margin-bottom: 15px;
                                        background-color: #ecf0f1;
                                        padding: 8px 15px;
                                        border-left: 5px solid #3498db;
                                        border-radius: 3px;
                                    }
                                    .resume-container h3 {
                                        color: #7f8c8d;
                                        margin-top: 15px;
                                        margin-bottom: 5px;
                                    }
                                    .resume-container ul {
                                        margin-left: 20px;
                                    }
                                    .resume-container li {
                                        margin-bottom: 5px;
                                    }
                                    .resume-container strong {
                                        color: #2980b9;
                                    }
                                    </style>
                                """, unsafe_allow_html=True)
                                
                                # Wrap markdown content in a div class
                                with st.container():
                                    st.markdown(f'<div class="resume-container">{r_data[12]}</div>', unsafe_allow_html=True)
                                
                                with st.expander("查看原始 OCR 文本"):
                                    st.text(r_data[3])
                            else:
                                st.markdown("### 简历内容 (原始 OCR)")
                                with st.container(border=True):
                                    formatted_text = r_data[3].replace("\n", "  \n") 
                                    st.markdown(formatted_text)
                                st.info("💡 提示：点击“生成分析”后，AI 将自动为您重排版此简历。")
                                
                        with sub_tab2:
                            if r_data[11]: # match_analysis
                                st.markdown("### 岗位匹配分析")
                                st.markdown(r_data[11])
                                st.divider()
                            else:
                                st.info("暂无分析数据，请点击下方按钮生成。")

                            # Analysis Button (Moved inside Tab 2)
                            if st.button("📊 生成/重新分析 (重构+评分)", key=f"gen_analyze_{r_id}", use_container_width=True):
                                if not api_key:
                                    st.error("请配置 API Key")
                                else:
                                    with st.spinner("AI 正在深度分析与重构简历..."):
                                        context = {
                                            "identity": "面试官",
                                            "position": job_data[1],
                                            "job_description": job_data[2]
                                        }
                                        # Call Analysis Only
                                        analysis_res = generate_analysis(api_key, context, r_data[4])
                                        score, tags, match_analysis, structured_resume, candidate_name = parse_analysis_result(analysis_res)
                                        update_resume_analysis(r_id, score, tags, match_analysis, structured_resume, candidate_name)
                                        st.rerun()

                        with sub_tab_q:
                            if r_data[5]:
                                st.markdown("### 推荐面试题")
                                st.markdown(r_data[5])
                                st.divider()
                            else:
                                st.info("暂无面试题，请点击下方按钮生成。")

                            # Question Button (Moved inside Tab Q)
                            if st.button("🤖 生成面试题", key=f"gen_questions_{r_id}", use_container_width=True):
                                if not api_key:
                                    st.error("请配置 API Key")
                                else:
                                    with st.spinner("AI 正在出题..."):
                                        context = {
                                            "identity": current_interviewer[2],
                                            "focus": current_interviewer[3],
                                            "position": job_data[1],
                                            "job_description": job_data[2]
                                        }
                                        
                                        # Use existing analysis context if available
                                        analysis_context = ""
                                        if len(r_data) > 11 and r_data[11]:
                                            analysis_context = f"匹配分析：{r_data[11]}"
                                            
                                        questions = generate_questions_only(api_key, context, r_data[4], analysis_context)
                                        update_resume_questions(r_id, questions)
                                        st.rerun()

                        with sub_tab3:
                             with st.form(key=f"notes_{r_id}"):
                                notes = st.text_area("面试记录", value=r_data[9] if r_data[9] else "")
                                if st.form_submit_button("保存"):
                                    update_interview_notes(r_id, notes)
                                    st.success("已保存")
                                    st.rerun()

    with tab_import:
        st.subheader("📥 导入简历到当前岗位")
        
        # Add checkbox for Force OCR
        force_ocr_mode = st.checkbox("🔍 强力 OCR 模式 (针对纯图/扫描件，速度较慢)", value=False)
        
        uploaded_files = st.file_uploader("上传 PDF", type=["pdf"], accept_multiple_files=True)
        if uploaded_files:
            if st.button(f"确认导入 {len(uploaded_files)} 份", type="primary"):
                bar = st.progress(0)
                added_count = 0
                updated_count = 0
                
                # Create uploads dir if not exists
                if not os.path.exists("uploads"):
                    os.makedirs("uploads")
                
                for i, f in enumerate(uploaded_files):
                    file_bytes = f.read()
                    
                    # Save to local disk for future re-scanning
                    with open(os.path.join("uploads", f.name), "wb") as local_f:
                        local_f.write(file_bytes)
                    
                    # Extract Text
                    raw = extract_text_from_pdf(file_bytes, force_ocr=force_ocr_mode)
                    clean = PrivacyScrubber().scrub(raw)
                    
                    # Save with Job ID
                    _, is_updated = save_resume(f.name, raw, clean, job_id=selected_job_id)
                    if is_updated:
                        updated_count += 1
                    else:
                        added_count += 1
                    bar.progress((i+1)/len(uploaded_files))
                
                msg = f"处理完成！新增 {added_count} 份"
                if updated_count > 0:
                    msg += f"，更新 {updated_count} 份（检测到文件名重复）"
                st.success(msg)

    # Helper for batch OCR
    def run_batch_ocr(job_id):
        resumes = get_all_resumes(job_id)
        if not resumes:
            return 0
            
        uploads_dir = "uploads"
        if not os.path.exists(uploads_dir):
            st.error("找不到原始文件存储目录 (uploads)，无法重扫。请重新上传简历。")
            return 0
            
        count = 0
        total = len(resumes)
        my_bar = st.progress(0, text="正在后台启动 OCR 引擎...")
        
        for i, r in enumerate(resumes):
            # r: (id, filename, ...)
            filename = r[1]
            file_path = os.path.join(uploads_dir, filename)
            
            my_bar.progress((i+1)/total, text=f"正在强力扫描: {filename} ({i+1}/{total})...")
            
            if os.path.exists(file_path):
                try:
                    with open(file_path, "rb") as f:
                        file_bytes = f.read()
                    
                    # Force OCR
                    new_raw_text = extract_text_from_pdf(file_bytes, force_ocr=True)
                    clean_text = PrivacyScrubber().scrub(new_raw_text)
                    
                    # Update DB (save_resume handles update if filename matches job_id)
                    save_resume(filename, new_raw_text, clean_text, job_id=job_id)
                    count += 1
                except Exception as e:
                    print(f"Re-scan failed for {filename}: {e}")
            else:
                # File missing
                pass
                
        my_bar.empty()
        return count

    # Sidebar Action for Batch OCR
    if st.session_state.get('selected_job_id'):
        with st.sidebar:
            with st.expander("🛠️ 高级工具", expanded=False):
                # 1. Batch OCR Re-scan
                if st.button("🔥 全量强力 OCR 重扫", help="强制使用 OCR 引擎重新识别当前岗位的所有简历（需先上传过）"):
                     cnt = run_batch_ocr(st.session_state['selected_job_id'])
                     if cnt > 0:
                         st.success(f"已成功重扫 {cnt} 份简历！")
                         time.sleep(1)
                         st.rerun()
                     else:
                         st.warning("未找到可重扫的文件，请确保简历文件在 uploads 目录下。")
                
                st.divider()
                
                # 2. Batch Fix Names
                if st.button("🔧 批量修复姓名 (智能分析文件名)", help="使用 AI 从文件名中提取真实姓名"):
                     if not api_key:
                         st.error("请配置 API Key")
                     else:
                         with st.spinner("AI 正在分析文件名..."):
                             fixed_cnt = fix_names_from_filenames(st.session_state['selected_job_id'], api_key)
                             st.toast(f"✅ 已智能修复 {fixed_cnt} 个姓名")
                             time.sleep(1)
                             st.rerun()


