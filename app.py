import streamlit as st
import pandas as pd
import os
from dotenv import load_dotenv
from db_utils import init_db, save_resume, get_all_resumes, get_resume_by_id
from pdf_utils import extract_text_from_pdf
from scrubber import PrivacyScrubber
from llm_utils import generate_interview_questions

# Load environment variables
load_dotenv()

# Initialize Database
init_db()

# Page Config
st.set_page_config(page_title="DeepResume Interviewer", layout="wide")

# Sidebar
with st.sidebar:
    st.title("DeepResume 🕵️‍♂️")
    st.markdown("---")
    
    # 1. API Configuration (Loaded from env)
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        st.warning("⚠️ 未检测到 DEEPSEEK_API_KEY")
        st.info("请在项目根目录创建 .env 文件并设置 DEEPSEEK_API_KEY")
    
    # 2. Interview Context
    st.subheader("2. 面试配置")
    identity = st.text_input("我的身份", value="技术总监", placeholder="例如：HR, 技术组长")
    position = st.text_input("面试岗位", value="高级后端工程师", placeholder="例如：产品经理")
    focus = st.text_area("考察侧重", value="项目架构能力、并发处理、团队协作", height=100)
    
    # 3. File Upload
    st.subheader("3. 导入简历")
    uploaded_file = st.file_uploader("上传 PDF 简历", type=["pdf"])
    
    if uploaded_file is not None:
        # Check if already processed (simple check by filename in session state logic could be added, but here we just process)
        # To avoid re-processing on every rerun, we can check if filename exists in DB or use a button.
        # But Streamlit re-runs script on interaction.
        # Let's add a button "Process"
        if st.button("开始处理", type="primary"):
            with st.spinner("正在解析与脱敏..."):
                # 1. Extract
                raw_text = extract_text_from_pdf(uploaded_file.read())
                
                # 2. Scrub
                scrubber = PrivacyScrubber()
                clean_text = scrubber.scrub(raw_text)
                
                # 3. Save
                save_resume(uploaded_file.name, raw_text, clean_text)
                st.success(f"已导入: {uploaded_file.name}")
                st.rerun()

    # 4. History
    st.markdown("---")
    st.subheader("历史记录")
    resumes = get_all_resumes()
    resume_options = {f"{r[1]} ({r[2]})": r[0] for r in resumes}
    selected_resume_label = st.selectbox("选择简历", options=list(resume_options.keys()) if resume_options else [])

# Main Content
if selected_resume_label:
    resume_id = resume_options[selected_resume_label]
    resume_data = get_resume_by_id(resume_id)
    # resume_data: (id, filename, upload_time, raw_text, clean_text)
    
    st.title(f"📄 {resume_data[1]}")
    
    tab1, tab2 = st.tabs(["👁️ 脱敏预览", "🤖 智能面试题"])
    
    with tab1:
        st.caption("以下内容已经过本地隐私清洗引擎处理，去除了联系方式。")
        st.text_area("脱敏后内容", value=resume_data[4], height=600)
        
    with tab2:
        st.info(f"即将以 **{identity}** 身份面试 **{position}**，重点考察：{focus}")
        
        if st.button("生成面试题 ✨", type="primary"):
            if not api_key:
                st.error("❌ 未配置 API Key，请检查 .env 文件")
            else:
                with st.spinner("DeepSeek 正在思考面试题..."):
                    context = {
                        "identity": identity,
                        "position": position,
                        "focus": focus
                    }
                    questions = generate_interview_questions(api_key, context, resume_data[4])
                    st.markdown(questions)
else:
    st.info("👈 请先在左侧上传简历或选择历史简历。")
