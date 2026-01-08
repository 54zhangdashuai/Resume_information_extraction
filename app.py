import streamlit as st
import pandas as pd
import os
import time
from dotenv import load_dotenv
from db_utils import init_db, save_resume, get_all_resumes, get_resume_by_id, update_resume_questions, update_resume_analysis, update_interview_notes
from pdf_utils import extract_text_from_pdf
from scrubber import PrivacyScrubber
from llm_utils import generate_interview_questions
import re

# Load environment variables
load_dotenv()

# Initialize Database
init_db()

def parse_analysis_result(text):
    """
    Simple parser to extract score and tags from the LLM output.
    Expected format:
    # 分析结果
    - **评分**: 85
    - **标签**: Java, Spring, 架构
    """
    score = 0
    tags = ""
    
    try:
        # Extract Score
        score_match = re.search(r'\*\*评分\*\*:\s*(\d+)', text)
        if score_match:
            score = int(score_match.group(1))
            
        # Extract Tags
        tags_match = re.search(r'\*\*标签\*\*:\s*(.*)', text)
        if tags_match:
            tags = tags_match.group(1).strip()
    except Exception as e:
        print(f"Error parsing analysis: {e}")
        
    return score, tags

# Page Config
st.set_page_config(page_title="DeepResume Interviewer", layout="wide")

# Sidebar
with st.sidebar:
    st.title("DeepResume 🕵️‍♂️")
    st.caption("批量简历面试助手 v3.0")
    st.markdown("---")
    
    # Mode Selection
    mode = st.radio("功能模式", ["📁 批量导入", "👥 人员名单"], index=1)
    
    st.markdown("---")
    
    # 1. API Configuration (Loaded from env)
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        st.warning("⚠️ 未检测到 DEEPSEEK_API_KEY")
        st.info("请在项目根目录创建 .env 文件并设置 DEEPSEEK_API_KEY")
    else:
        # Add a test button
        if st.button("🔌 测试 API 连接"):
            with st.spinner("正在测试连接..."):
                try:
                    from openai import OpenAI
                    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
                    response = client.chat.completions.create(
                        model="deepseek-chat",
                        messages=[{"role": "user", "content": "Hello"}],
                        max_tokens=5
                    )
                    st.success("✅ 连接成功！API Key 有效。")
                except Exception as e:
                    st.error(f"❌ 连接失败: {str(e)}")
    
    # 2. Interview Context
    st.subheader("⚙️ 面试配置")
    identity = st.text_input("我的身份", value="技术总监", placeholder="例如：HR, 技术组长")
    position = st.text_input("面试岗位", value="高级后端工程师", placeholder="例如：产品经理")
    focus = st.text_area("考察侧重", value="项目架构能力、并发处理、团队协作", height=100)

# Main Content Logic
if mode == "📁 批量导入":
    st.title("📂 批量简历导入")
    
    uploaded_files = st.file_uploader("上传 PDF 简历 (支持多选)", type=["pdf"], accept_multiple_files=True)
    
    if uploaded_files:
        if st.button(f"开始导入 {len(uploaded_files)} 份简历", type="primary"):
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            for i, uploaded_file in enumerate(uploaded_files):
                status_text.text(f"正在处理: {uploaded_file.name} ({i+1}/{len(uploaded_files)})")
                
                # 1. Extract
                raw_text = extract_text_from_pdf(uploaded_file.read())
                
                # 2. Scrub
                scrubber = PrivacyScrubber()
                clean_text = scrubber.scrub(raw_text)
                
                # 3. Save
                save_resume(uploaded_file.name, raw_text, clean_text)
                
                # Update progress
                progress_bar.progress((i + 1) / len(uploaded_files))
                
            status_text.success(f"✅ 成功导入 {len(uploaded_files)} 份简历！请切换到“人员名单”查看。")

elif mode == "👥 人员名单":
    # Fetch all resumes
    resumes = get_all_resumes()
    # resumes: [(id, filename, upload_time, status), ...]
    
    if not resumes:
        st.info("📭 暂无简历，请先去“批量导入”页面上传。")
    else:
        # Sidebar List
        st.sidebar.markdown("---")
        st.sidebar.subheader("📋 候选人列表")
        
        # Create a dict for easy lookup
        resume_dict = {f"{r[1]} ({r[3]})": r[0] for r in resumes}
        selected_label = st.sidebar.radio("选择候选人", list(resume_dict.keys()))
        selected_id = resume_dict[selected_label]
        
        # Batch Action Button in Main Area
        col1, col2 = st.columns([3, 1])
        with col1:
            st.title(f"📄 {selected_label.split('(')[0]}")
        with col2:
            if st.button("🚀 一键生成所有人面试题", help="这将逐个分析所有未处理的简历，耗时较长"):
                if not api_key:
                    st.error("请先配置 API Key")
                else:
                    st.toast("开始批量生成任务...")
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    # Filter resumes that need processing (optional: or process all)
                    # For now, let's process all to ensure updates, or check status
                    total = len(resumes)
                    for i, r in enumerate(resumes):
                        # r: (id, filename, upload_time, status)
                        r_id = r[0]
                        r_name = r[1]
                        
                        status_text.text(f"正在分析: {r_name} ({i+1}/{total})")
                        
                        # Get full data
                        full_data = get_resume_by_id(r_id)
                        # full_data: (id, filename, upload_time, raw_text, clean_text, interview_questions, status)
                        
                        # Call LLM
                        try:
                            context = {"identity": identity, "position": position, "focus": focus}
                            questions = generate_interview_questions(api_key, context, full_data[4])
                            
                            # Parse and update Score/Tags
                            score, tags = parse_analysis_result(questions)
                            update_resume_analysis(r_id, score, tags)
                            
                            # Save questions
                            update_resume_questions(r_id, questions)
                        except Exception as e:
                            st.error(f"处理 {r_name} 失败: {e}")
                        
                        progress_bar.progress((i + 1) / total)
                        # Sleep to be nice to API
                        time.sleep(1)
                    
                    status_text.success("✅ 批量生成完毕！请点击左侧列表查看详情。")
                    st.rerun()

        # Display Selected Resume Detail
        resume_data = get_resume_by_id(selected_id)
        # resume_data: (id, filename, upload_time, raw_text, clean_text, interview_questions, status, score, tags, interview_notes)
        # Note: Need to update get_resume_by_id in db_utils to return new columns if using * or explicit list
        # Currently db_utils.get_resume_by_id uses SELECT * which will return all columns in order of schema
        # Current Schema: id, filename, upload_time, raw_text, clean_text, interview_questions, status, score, tags, interview_notes
        
        # Display Header Info
        st.caption(f"上传时间: {resume_data[2]} | 状态: {resume_data[6]}")
        
        # Score and Tags Display
        if resume_data[7] and resume_data[7] > 0: # score
            col_s1, col_s2 = st.columns([1, 4])
            with col_s1:
                st.metric("简历评分", f"{resume_data[7]}分")
            with col_s2:
                if resume_data[8]: # tags
                    tags_list = resume_data[8].split(',')
                    st.write("🏷️ **标签**:")
                    st.write(" ".join([f"`{t.strip()}`" for t in tags_list]))
        
        tab1, tab2, tab3 = st.tabs(["👁️ 脱敏简历", "🤖 面试题 & 评分", "📝 面试记录"])
        
        with tab1:
            st.text_area("内容预览", value=resume_data[4], height=600)
            
        with tab2:
            if resume_data[5]:
                st.markdown(resume_data[5])
                st.markdown("---")
                # Re-generate button for individual candidate
                if st.button("🔄 重新生成此人面试题", key=f"regen_{selected_id}"):
                    if not api_key:
                        st.error("请配置 API Key")
                    else:
                        with st.spinner("正在重新生成..."):
                            context = {"identity": identity, "position": position, "focus": focus}
                            questions = generate_interview_questions(api_key, context, resume_data[4])
                            
                            # Update Analysis
                            score, tags = parse_analysis_result(questions)
                            update_resume_analysis(resume_data[0], score, tags)
                            
                            update_resume_questions(resume_data[0], questions)
                            st.rerun()
            else:
                st.info("👋 暂无面试题")
                if st.button("✨ 生成面试题", key=f"gen_{selected_id}"):
                    if not api_key:
                        st.error("请配置 API Key")
                    else:
                        with st.spinner("AI 正在思考..."):
                            context = {"identity": identity, "position": position, "focus": focus}
                            questions = generate_interview_questions(api_key, context, resume_data[4])
                            
                            # Update Analysis
                            score, tags = parse_analysis_result(questions)
                            update_resume_analysis(resume_data[0], score, tags)
                            
                            update_resume_questions(resume_data[0], questions)
                            st.rerun()
                            
        with tab3:
            st.subheader("在线面试记录表")
            # Load existing notes
            current_notes = resume_data[9] if len(resume_data) > 9 else ""
            
            with st.form(key=f"notes_form_{selected_id}"):
                notes_input = st.text_area("面试纪要 (支持 Markdown)", value=current_notes, height=400, placeholder="在此记录面试过程中的问答、候选人表现等...")
                submit_notes = st.form_submit_button("💾 保存记录")
                
                if submit_notes:
                    update_interview_notes(selected_id, notes_input)
                    st.success("面试记录已保存！")
                    st.rerun()

