# 简历信息提取与智能面试题生成工具 - 批量处理设计方案 (v3.0)

## 1. 需求分析
用户希望从"单人模式"升级为"批量管理模式"，核心需求包括：
1.  **批量导入**: 支持导入文件夹或批量上传多个 PDF。
2.  **人员名单管理**: 提供一个候选人列表供快速切换查看。
3.  **一键批量生成**: 对所有候选人逐个（串行）生成面试题，避免并发错误。
4.  **结果持久化**: 生成的面试题需要保存，点击候选人即可查看，无需重复生成。

## 2. 数据库设计变更 (SQLite)

需要修改 `resumes` 表结构，新增字段用于存储面试题。

| 字段名 | 类型 | 变更说明 |
| :--- | :--- | :--- |
| `interview_questions` | TEXT | **新增**：存储 DeepSeek 生成的面试题 Markdown 文本 |
| `status` | TEXT | **新增**：状态标记 (`pending`, `scrubbed`, `analyzed`, `error`) |

## 3. 界面交互设计 (UI Redesign)

### 3.1 侧边栏 (Sidebar) - 功能区
*   **模式切换**: [上传/导入] vs [名单列表]
*   **批量导入区**:
    *   支持 `st.file_uploader(accept_multiple_files=True)` 允许一次性拖拽多个文件。
    *   (可选) 本地路径输入框：直接读取指定文件夹下的所有 PDF。
*   **面试配置区**: (保持不变) 身份、岗位、侧重。
*   **批量操作区**:
    *   **🔴 按钮: "一键生成所有面试题"**:
        *   点击后显示进度条 (Progress Bar)。
        *   显示当前处理进度 (e.g., "正在处理: 张三 (3/10)...")。

### 3.2 主视图 (Main View) - 详情区
*   **场景 A: 未选择/概览页**:
    *   显示统计仪表盘：总人数、已脱敏、已生成面试题。
    *   显示完整的数据表格 (Dataframe)，包含：文件名、上传时间、状态。
*   **场景 B: 选中某位候选人**:
    *   **左侧**: 脱敏后的简历文本 (可折叠)。
    *   **右侧**: 
        *   如果 `interview_questions` 为空: 显示 "等待生成" 占位符。
        *   如果 `interview_questions` 有值: 直接渲染 Markdown 面试题。
        *   提供 "单条重新生成" 按钮。

## 4. 核心逻辑实现 (Logic)

### 4.1 批量生成引擎 (Sequential Batch Engine)
为了防止 DeepSeek API 报错或限流，必须采用**串行处理**：

```python
def batch_generate(resume_list, context, api_key):
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    for i, resume in enumerate(resume_list):
        # 1. UI 更新
        status_text.text(f"正在分析: {resume['filename']} ({i+1}/{len(resume_list)})")
        
        # 2. 检查是否已生成 (可选：跳过已有的，或强制全部覆盖)
        if resume['status'] == 'analyzed':
            continue
            
        # 3. 调用 AI (串行)
        try:
            questions = generate_interview_questions(api_key, context, resume['clean_text'])
            
            # 4. 保存数据库
            update_resume_questions(resume['id'], questions)
            
        except Exception as e:
            log_error(e)
            
        # 5. 进度条步进
        progress_bar.progress((i + 1) / len(resume_list))
        
    status_text.success("✅ 所有候选人处理完毕！")
```

### 4.2 候选人导航
*   使用 `st.sidebar.radio` 或 `st.selectbox` 列出所有数据库中的 `filename`。
*   选择后，从数据库 `SELECT * WHERE id = ?` 获取详情并刷新主界面。

## 5. 实施计划
1.  **Database Migration**: 升级数据库 Schema，添加新字段。
2.  **Backend Logic**: 更新 `db_utils.py` 支持更新面试题；编写批量处理逻辑。
3.  **UI Update**: 
    *   改造上传组件支持多文件。
    *   增加"人员列表"导航。
    *   实现进度条与批量按钮。

