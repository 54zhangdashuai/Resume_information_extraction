import streamlit as st
import pandas as pd
import os
import time
from dotenv import load_dotenv
from db_utils import (
    init_db, save_resume, get_all_resumes, get_resume_by_id, 
    update_resume_questions, update_resume_analysis, update_interview_notes, 
    create_job, get_all_jobs, get_job_by_id, update_job, delete_resume, 
    get_all_interviewers, create_interviewer, delete_interviewer, update_resume_name
)
from pdf_utils import extract_text_from_pdf
from scrubber import PrivacyScrubber
from llm_utils import generate_analysis, generate_questions_only, extract_name_from_filename
import re
import threading
from concurrent.futures import ThreadPoolExecutor

# 加载环境变量
load_dotenv()

# 初始化数据库
init_db()

# --- 页面配置 ---
st.set_page_config(page_title="DeepResume ATS", layout="wide", initial_sidebar_state="expanded")

# --- 辅助函数 (后台任务) ---
def parse_analysis_result(text):
    """解析 AI 返回的分析结果"""
    score = 0
    tags = ""
    match_analysis = ""
    structured_resume = ""
    candidate_name = ""
    try:
        name_match = re.search(r'\*\*姓名\*\*:\s*(.*)', text)
        if name_match: candidate_name = name_match.group(1).strip()
        score_match = re.search(r'\*\*评分\*\*:\s*(\d+)', text)
        if score_match: score = int(score_match.group(1))
        tags_match = re.search(r'\*\*标签\*\*:\s*(.*)', text)
        if tags_match: tags = tags_match.group(1).strip()
        analysis_match = re.search(r'(?s)\*\*匹配分析\*\*:(.*?)# 精美简历', text)
        if analysis_match: match_analysis = analysis_match.group(1).strip()
        resume_match = re.search(r'(?s)# 精美简历(.*)', text)
        if resume_match: structured_resume = resume_match.group(1).strip()
    except Exception as e:
        print(f"Error parsing analysis: {e}")
    return score, tags, match_analysis, structured_resume, candidate_name

def process_single_analysis(r, api_key, context, total, i):
    try:
        r_id = r[0]
        full_data = get_resume_by_id(r_id) 
        if not full_data: return
        raw_text = full_data[3]
        if not raw_text:
             scrubbed_text = full_data[4]
             pii_map = {}
        else:
             scrubbed_text, pii_map = PrivacyScrubber().scrub_with_mapping(raw_text)
        analysis_res = generate_analysis(api_key, context, scrubbed_text)
        if pii_map:
            for placeholder, real_val in pii_map.items():
                analysis_res = analysis_res.replace(placeholder, real_val)
        score, tags, match_analysis, structured_resume, candidate_name = parse_analysis_result(analysis_res)
        update_resume_analysis(r_id, score, tags, match_analysis, structured_resume, candidate_name)
    except Exception as e:
        print(f"Analysis failed for {r[1]}: {e}")

def background_analysis_task(resumes_to_process, api_key, context):
    with ThreadPoolExecutor(max_workers=3) as executor:
        for i, r in enumerate(resumes_to_process):
            executor.submit(process_single_analysis, r, api_key, context, len(resumes_to_process), i)

def process_single_question(r, api_key, context, total, i):
    try:
        r_id = r[0]
        full_data = get_resume_by_id(r_id)
        if not full_data: return
        analysis_context = f"匹配分析：{full_data[11]}" if (len(full_data) > 11 and full_data[11]) else ""
        questions = generate_questions_only(api_key, context, full_data[4], analysis_context)
        update_resume_questions(r_id, questions)
    except Exception as e:
        print(f"Questions failed for {r[1]}: {e}")

def background_questions_task(resumes_to_process, api_key, context):
    with ThreadPoolExecutor(max_workers=3) as executor:
        for i, r in enumerate(resumes_to_process):
            executor.submit(process_single_question, r, api_key, context, len(resumes_to_process), i)

def fix_names_from_filenames(job_id, api_key):
    resumes = get_all_resumes(job_id)
    if not resumes: return 0
    count = 0
    total_fix = len(resumes)
    my_bar = st.progress(0, text="AI 正在分析文件名...")
    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_id = {executor.submit(extract_name_from_filename, api_key, r[1]): r[0] for r in resumes}
        from concurrent.futures import as_completed
        completed_count = 0
        for future in as_completed(future_to_id):
            r_id = future_to_id[future]
            completed_count += 1
            my_bar.progress(completed_count / total_fix, text=f"正在分析 ({completed_count}/{total_fix})...")
            try:
                name = future.result()
                if name and name != "未知候选人":
                    update_resume_name(r_id, name)
                    count += 1
            except Exception as e:
                print(f"Failed to fix name: {e}")
    my_bar.empty()
    return count

def run_batch_ocr(job_id):
    resumes = get_all_resumes(job_id)
    if not resumes: return 0
    uploads_dir = "uploads"
    if not os.path.exists(uploads_dir): return 0
    count = 0
    total = len(resumes)
    my_bar = st.progress(0, text="正在后台启动 OCR 引擎...")
    for i, r in enumerate(resumes):
        filename = r[1]
        file_path = os.path.join(uploads_dir, filename)
        my_bar.progress((i+1)/total, text=f"正在强力扫描: {filename} ({i+1}/{total})...")
        if os.path.exists(file_path):
            try:
                with open(file_path, "rb") as f: file_bytes = f.read()
                new_raw_text = extract_text_from_pdf(file_bytes, force_ocr=True)
                clean_text = PrivacyScrubber().scrub(new_raw_text)
                save_resume(filename, new_raw_text, clean_text, job_id=job_id)
                count += 1
            except Exception as e: print(f"Re-scan failed: {e}")
    my_bar.empty()
    return count

# --- Session State ---
if 'selected_job_id' not in st.session_state:
    st.session_state['selected_job_id'] = None

# ==========================================
# 侧边栏 (Sidebar)
# ==========================================
with st.sidebar:
    st.title("DeepResume ATS 🏢")
    st.caption("v5.2 智能招聘管理系统")
    
    # 1. API 配置
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        st.error("⚠️ 缺少 DEEPSEEK_API_KEY")
    
    st.markdown("---")
    
    # 2. 面试官管理 (包含删除功能)
    st.subheader("🕵️ 面试官身份")
    
    # 获取所有面试官
    interviewers = get_all_interviewers() # [(id, name, identity, focus, is_default), ...]
    int_options = {f"{i[1]} ({i[2]})": i[0] for i in interviewers}
    
    # 下拉选择当前身份
    if int_options:
        selected_int_label = st.selectbox("当前身份", list(int_options.keys()))
        selected_int_id = int_options[selected_int_label]
        current_interviewer = next(i for i in interviewers if i[0] == selected_int_id)
        
        with st.expander("查看当前侧重", expanded=False):
            st.info(f"**角色**: {current_interviewer[2]}")
            st.write(f"**关注**: {current_interviewer[3]}")
    else:
        st.warning("请先创建面试官身份")

    # 管理面板 (新增与删除)
    with st.expander("⚙️ 管理面试官 (新增/删除)"):
        tab_add_int, tab_del_int = st.tabs(["新增", "删除"])
        
        with tab_add_int:
            with st.form("new_int_form"):
                n_name = st.text_input("名称", placeholder="e.g. 交叉面")
                n_identity = st.text_input("角色", placeholder="e.g. 架构师")
                n_focus = st.text_area("关注点", placeholder="e.g. 分布式系统")
                if st.form_submit_button("添加"):
                    create_interviewer(n_name, n_identity, n_focus)
                    st.success("已添加")
                    time.sleep(0.5)
                    st.rerun()
        
        with tab_del_int:
            st.caption("点击垃圾桶图标删除身份")
            for int_obj in interviewers:
                # int_obj: (id, name, identity, focus, is_default)
                col_name, col_btn = st.columns([4, 1])
                with col_name:
                    st.text(f"{int_obj[1]} - {int_obj[2]}")
                with col_btn:
                    # 不允许删除当前选中的，或者给出提示
                    if st.button("🗑️", key=f"del_int_{int_obj[0]}"):
                        delete_interviewer(int_obj[0])
                        st.success("已删除")
                        time.sleep(0.5)
                        st.rerun()

    st.markdown("---")
    
    # 3. 岗位管理
    st.subheader("📂 招聘岗位")
    
    # 新建岗位
    with st.expander("➕ 新建岗位"):
        with st.form("new_job_form"):
            new_title = st.text_input("岗位名称")
            new_jd = st.text_area("职位描述 (JD)", height=150)
            if st.form_submit_button("创建") and new_title:
                create_job(new_title, new_jd)
                st.success("创建成功!")
                time.sleep(0.5)
                st.rerun()

    # 岗位列表导航
    jobs = get_all_jobs()
    if st.button("🏠 岗位大厅 (首页)", use_container_width=True):
        st.session_state['selected_job_id'] = None
        st.rerun()
    
    st.markdown("---")
    
    # 渲染岗位列表
    for job in jobs:
        label = f"📁 {job[1]}"
        if st.session_state['selected_job_id'] == job[0]:
            st.markdown(f"**👉 {label}**")
            
            # 仅在选中岗位时显示进度条
            current_resumes = get_all_resumes(job[0])
            if current_resumes:
                cnt = sum(1 for r in current_resumes if r[4] > 0)
                total = len(current_resumes)
                if total > 0:
                    st.progress(cnt/total)
                    st.caption(f"已分析: {cnt}/{total}")
        else:
            if st.button(label, key=f"job_btn_{job[0]}", use_container_width=True):
                st.session_state['selected_job_id'] = job[0]
                st.rerun()

    # 4. 高级工具 (仅选中岗位时显示)
    if st.session_state.get('selected_job_id'):
        st.markdown("---")
        with st.expander("🛠️ 高级工具", expanded=False):
            if st.button("🔥 全量强力 OCR 重扫", help="强制使用 OCR 引擎重新识别当前岗位所有简历"):
                    cnt = run_batch_ocr(st.session_state['selected_job_id'])
                    if cnt > 0:
                        st.success(f"已重扫 {cnt} 份简历！")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.warning("未找到文件 (uploads目录)")
            
            st.divider()
            
            if st.button("🔧 批量修复姓名", help="从文件名智能提取姓名"):
                    if not api_key:
                        st.error("请配置 API Key")
                    else:
                        with st.spinner("AI 分析中..."):
                            fixed_cnt = fix_names_from_filenames(st.session_state['selected_job_id'], api_key)
                            st.toast(f"✅ 已修复 {fixed_cnt} 个姓名")
                            time.sleep(1)
                            st.rerun()

# ==========================================
# 主界面 (Main View)
# ==========================================
selected_job_id = st.session_state['selected_job_id']

if selected_job_id is None:
    # --- 仪表盘 ---
    st.title("🏢 招聘控制台")
    st.info("👈 请在左侧选择一个岗位，或新建岗位开始招聘。")
    
    col1, col2, col3 = st.columns(3)
    with col1: st.metric("招聘中岗位", len(jobs))
    with col2: 
        all_resumes = get_all_resumes()
        st.metric("总人才库", len(all_resumes))
    
    st.markdown("### 📋 最新动态")
    if all_resumes:
        df = pd.DataFrame(all_resumes, columns=['ID', '文件', '上传时间', '状态', '评分', '标签', '候选人姓名'])
        df['显示名称'] = df.apply(lambda x: x['候选人姓名'] if x['候选人姓名'] else x['文件'], axis=1)
        st.dataframe(df[['显示名称', '上传时间', '状态', '评分']], use_container_width=True)

else:
    # --- 岗位详情页 ---
    job_data = get_job_by_id(selected_job_id)
    st.title(f"📁 {job_data[1]}")
    
    tab_overview, tab_candidates, tab_import = st.tabs(["📋 岗位概览", "👥 人才库", "📥 导入简历"])
    
    with tab_overview:
        st.subheader("职位描述 (JD)")
        with st.form("edit_jd_form"):
            jd_input = st.text_area("JD 内容", value=job_data[2], height=300)
            if st.form_submit_button("更新 JD"):
                update_job(selected_job_id, job_data[1], jd_input)
                st.success("JD 已更新")
                st.rerun()
                
    with tab_candidates:
        job_resumes = get_all_resumes(job_id=selected_job_id)
        
        if not job_resumes:
            st.info("📭 该岗位暂无简历，请点击“导入简历”标签页上传。")
        else:
            col_list, col_detail = st.columns([1, 3])
            
            with col_list:
                st.subheader("候选人列表")
                # 批量操作
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("🚀 智能分析", type="primary", help="批量分析"):
                        if api_key:
                            ctx = {"identity": "面试官", "position": job_data[1], "job_description": job_data[2]}
                            t = threading.Thread(target=background_analysis_task, args=(job_resumes, api_key, ctx))
                            t.start()
                            st.toast("后台分析启动")
                            time.sleep(1)
                            st.rerun()
                with c2:
                    if st.button("🤖 批量出题"):
                        if api_key:
                            ctx = {"identity": current_interviewer[2], "focus": current_interviewer[3], "position": job_data[1], "job_description": job_data[2]}
                            t = threading.Thread(target=background_questions_task, args=(job_resumes, api_key, ctx))
                            t.start()
                            st.toast("后台出题启动")
                            time.sleep(1)
                            st.rerun()
                
                # 列表
                current_ids = [r[0] for r in job_resumes]
                if 'selected_resume_id' not in st.session_state or st.session_state['selected_resume_id'] not in current_ids:
                    st.session_state['selected_resume_id'] = job_resumes[0][0] if job_resumes else None
                
                st.markdown("""<style>.stButton button {height: auto; padding-top: 5px; padding-bottom: 5px;} div[data-testid="column"] {gap: 0px;}</style>""", unsafe_allow_html=True)
                
                for r in job_resumes:
                    display_name = r[6] if (len(r) > 6 and r[6]) else r[1].replace(".pdf", "")
                    if len(display_name) > 10: display_name = display_name[:9] + ".."
                    label = f"{display_name} | {r[4]}"
                    cl_btn, cl_del = st.columns([5, 1])
                    with cl_btn:
                        if st.button(label, key=f"res_{r[0]}", use_container_width=True, help=r[1]):
                            st.session_state['selected_resume_id'] = r[0]
                    with cl_del:
                        if st.button("🗑️", key=f"del_{r[0]}"):
                            delete_resume(r[0])
                            if st.session_state['selected_resume_id'] == r[0]: st.session_state['selected_resume_id'] = None
                            st.rerun()
            
            with col_detail:
                if st.session_state['selected_resume_id']:
                    r_id = st.session_state['selected_resume_id']
                    r_data = get_resume_by_id(r_id)
                    if not r_data: st.warning("简历不存在")
                    else:
                        st.subheader(f"📄 {r_data[1]}")
                        m1, m2 = st.columns([1, 3])
                        m1.metric("匹配评分", f"{r_data[7]}")
                        m2.write(f"**标签**: {r_data[8]}")
                        
                        t1, t2, tq, t3 = st.tabs(["📄 简历原文", "🤖 智能分析", "❓ 面试题", "📝 记录"])
                        with t1:
                            if len(r_data) > 12 and r_data[12]:
                                st.markdown("### 精美简历 (AI 重构)")
                                st.markdown("""<style>.resume-container {background-color: #fff; padding: 30px; border-radius: 5px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); color: #333;}</style>""", unsafe_allow_html=True)
                                with st.container():
                                    st.markdown(f'<div class="resume-container">{r_data[12]}</div>', unsafe_allow_html=True)
                                with st.expander("查看原文"): st.text(r_data[3])
                            else:
                                st.markdown("### 简历内容")
                                with st.container(border=True): st.markdown(r_data[3].replace("\n", "  \n"))
                        
                        with t2:
                            if r_data[11]: st.markdown(r_data[11]); st.divider()
                            else: st.info("暂无分析")
                            if st.button("📊 生成/重新分析", key=f"an_{r_id}", use_container_width=True):
                                if api_key:
                                    with st.spinner("分析中..."):
                                        ctx = {"identity": "面试官", "position": job_data[1], "job_description": job_data[2]}
                                        res = generate_analysis(api_key, ctx, r_data[4])
                                        s, t, m, sr, cn = parse_analysis_result(res)
                                        update_resume_analysis(r_id, s, t, m, sr, cn)
                                        st.rerun()
                        
                        with tq:
                            if r_data[5]: st.markdown(r_data[5]); st.divider()
                            else: st.info("暂无题目")
                            if st.button("🤖 生成面试题", key=f"qu_{r_id}", use_container_width=True):
                                if api_key:
                                    with st.spinner("出题中..."):
                                        ctx = {"identity": current_interviewer[2], "focus": current_interviewer[3], "position": job_data[1], "job_description": job_data[2]}
                                        ac = f"分析：{r_data[11]}" if r_data[11] else ""
                                        qs = generate_questions_only(api_key, ctx, r_data[4], ac)
                                        update_resume_questions(r_id, qs)
                                        st.rerun()
                        
                        with t3:
                            with st.form(key=f"nt_{r_id}"):
                                nts = st.text_area("记录", value=r_data[9] if r_data[9] else "")
                                if st.form_submit_button("保存"):
                                    update_interview_notes(r_id, nts)
                                    st.success("已保存"); st.rerun()

    with tab_import:
        st.subheader("📥 导入简历")
        st.caption("支持批量上传 PDF 文件，将自动保存到服务器并解析。")
        
        force_ocr_mode = st.checkbox("🔍 强力 OCR 模式 (针对纯图/扫描件，速度较慢)", value=False)
        uploaded_files = st.file_uploader("点击上传或拖拽文件到此处", type=["pdf"], accept_multiple_files=True)
        
        if uploaded_files:
            if st.button(f"确认导入 {len(uploaded_files)} 份", type="primary"):
                bar = st.progress(0)
                
                # 关键修复：确保 uploads 目录存在
                if not os.path.exists("uploads"):
                    os.makedirs("uploads")
                
                for i, f in enumerate(uploaded_files):
                    file_bytes = f.read()
                    
                    # 关键修复：无论是在本机还是远程，都将文件物理保存到服务器磁盘
                    # 这确保了后续的 OCR 重扫功能可以找到文件
                    server_file_path = os.path.join("uploads", f.name)
                    with open(server_file_path, "wb") as local_f:
                        local_f.write(file_bytes)
                    
                    # 提取文本 (使用内存中的 bytes，速度更快)
                    raw = extract_text_from_pdf(file_bytes, force_ocr=force_ocr_mode)
                    clean = PrivacyScrubber().scrub(raw)
                    
                    save_resume(f.name, raw, clean, job_id=selected_job_id)
                    bar.progress((i+1)/len(uploaded_files))
                
                st.success("导入完成！文件已安全保存到服务器。")
                time.sleep(1)
                st.rerun()