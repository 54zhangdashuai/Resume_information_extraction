from openai import OpenAI
import os
import re

# --- 任务三：提取候选人姓名 ---
def extract_name_from_filename(api_key, filename):
    """
    Uses LLM to extract candidate name from filename.
    Fallback to simple heuristics if LLM fails.
    """
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    
    # Clean filename first (remove extension)
    base_name = os.path.splitext(filename)[0]
    
    prompt = f"""
    任务：从文件名中提取候选人真实姓名。
    文件名："{base_name}"
    
    规则：
    1. 文件名可能包含职位、日期、后缀等干扰信息（如 "Java开发_张三_2024" 或 "李四-产品经理"）。
    2. 只返回姓名本身，不要包含任何标点、职位或解释。
    3. 如果无法提取有效姓名，返回 "未知候选人"。
    
    输出示例：
    张三
    """
    
    extracted_name = "未知候选人"
    
    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "你是一个精准的信息提取助手。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=20
        )
        extracted_name = response.choices[0].message.content.strip()
    except Exception as e:
        print(f"Name extraction LLM failed: {e}")
    
    # Fallback if LLM fails or returns unknown
    if not extracted_name or extracted_name == "未知候选人":
        print(f"LLM failed to extract name, using fallback for: {base_name}")
        # Heuristic: Split by common separators (_, -, space) and take the first part
        parts = re.split(r'[_\-\s]', base_name)
        if parts:
            # Simple check: if part is not a number and len < 10, assume it's a name
            candidate = parts[0].strip()
            # Check if it looks like a name (not a date like 2024)
            if not candidate.isdigit() and len(candidate) > 1:
                 extracted_name = candidate
            # If the first part is a date (e.g. 2024_张三), try the second part
            elif len(parts) > 1:
                 extracted_name = parts[1].strip()

    return extracted_name

def generate_analysis(api_key, context, resume_text):
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    
    prompt = f"""
你是一位资深技术面试官 (Interviewer) 和 简历优化专家。
当前身份：{context.get('identity', '面试官')}
考察侧重：{context.get('focus', '综合能力')}
招聘岗位：{context.get('position', '未指定')}
职位描述 (JD)：
{context.get('job_description', '无')}

---
简历内容：
{resume_text}

---
请完成以下三个任务，并严格按照指定格式输出：

任务一：评分与标签 (Score & Tags)
1. **匹配评分** (0-100)：根据 JD 匹配度打分。
2. **核心标签**：提取 3-5 个关键技能或特征标签（用逗号分隔）。

任务二：深度匹配分析 (Match Analysis)
1. **优势分析**：列出 3 点候选人最匹配 JD 的优势。
2. **风险/不足**：列出 2-3 点潜在风险或技能缺失。
3. **初步结论**：给出一句话的面试建议（如“建议通过初筛”）。

任务三：精美简历重构 (Structured Resume)
请将杂乱的 OCR 简历文本，重构为一份结构清晰、排版精美的 Markdown 简历。
要求：
- 使用标准 Markdown 语法（## 标题, - 列表, **加粗**）。
- 必须包含：【个人信息】、【教育背景】、【工作经历】、【项目经验】、【专业技能】等标准模块。
- **保留原文所有关键信息**，不要编造，但可以优化措辞使其更专业。
- **重要**：如果原文中包含类似 `__PHONE_0__`, `__EMAIL_1__` 等隐私占位符，请**原样保留**，不要删除或修改它们。我后续会将其还原。
- **排版优化**：在【个人信息】部分，请使用 Emoji 图标来美化联系方式（如 📞 `__PHONE_0__` | 📧 `__EMAIL_0__` | 🎓 学历 | 🎂 年龄/生日）。

输出格式：
请严格按照以下格式输出（包括分隔符）：

**评分**: [分数]
**标签**: [标签1, 标签2, ...]

**匹配分析**:
[这里写匹配分析内容]

# 精美简历
[这里写重构后的 Markdown 简历]
"""

    try:
        print(f"DEBUG: Starting DeepSeek Analysis call...")
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "You are a professional technical interviewer."},
                {"role": "user", "content": prompt},
            ],
            stream=False
        )
        print("DEBUG: Analysis call successful.")
        return response.choices[0].message.content
    except Exception as e:
        print(f"DEBUG: API call failed: {str(e)}")
        return f"Error calling DeepSeek API: {str(e)}"

def generate_questions_only(api_key, context, resume_text, analysis_result=None):
    """
    Generate Interview Questions ONLY.
    Can optionally take previous analysis result to generate better questions.
    """
    if not api_key:
        return "Error: Please provide a valid API Key."
        
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

    # Prepare JD text
    job_description = context.get('job_description', '未提供详细JD')
    
    prompt = f"""
你是一位资深的 {context.get('identity', '面试官')}。
正在面试一位应聘 {context.get('position', '候选人')} 的候选人。

【目标岗位 JD (职位描述)】：
\"\"\"
{job_description}
\"\"\"

【候选人简历 (已脱敏)】：
\"\"\"
{resume_text}
\"\"\"

"""
    if analysis_result:
        prompt += f"""
【此前的分析结果】：
\"\"\"
{analysis_result}
\"\"\"
"""

    prompt += """
任务：设计面试题 (Interview Questions)
请根据我的【面试官身份】和【考察侧重】，设计 5-8 个高质量面试题。

要求包含：
1. 2-3 个针对其过往项目的具体深挖问题（STAR原则）。
2. 2-3 个针对其技术栈的基础与进阶问题。
3. 针对“缺失项/风险点”的针对性考察问题。
4. **追问设计**：每个问题请提供 1-2 个层层递进的追问。

**重要要求**：对于每一个问题，必须提供【参考回答】（包含核心得分点），以便我判断候选人回答的质量。

输出格式：
请严格按照以下 Markdown 格式输出，不要包含其他废话：

# 面试题库

## 1. [问题标题]
- **问题**: [具体问题内容]
- **追问**: [追问内容]
- **考察点**: [考察点]
- **参考回答**: [详细的参考回答要点]

## 2. [问题标题]
...
"""
    try:
        print(f"DEBUG: Starting DeepSeek Question Generation call...")
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "You are a professional technical interviewer."},
                {"role": "user", "content": prompt},
            ],
            stream=False
        )
        print("DEBUG: Question Generation call successful.")
        return response.choices[0].message.content
    except Exception as e:
        print(f"DEBUG: API call failed: {str(e)}")
        return f"Error calling DeepSeek API: {str(e)}"

# Keep old function for backward compatibility if needed, but we will mostly use the new ones.
def generate_interview_questions(api_key, context, resume_text):
    # This function is now deprecated or can be a wrapper.
    # For now, let's just use generate_analysis + generate_questions_only logic if called?
    # Or just keep it as is for legacy. Let's redirect it to call both for now to maintain behavior if called directly.
    analysis = generate_analysis(api_key, context, resume_text)
    questions = generate_questions_only(api_key, context, resume_text, analysis)
    return f"{analysis}\n\n{questions}"
