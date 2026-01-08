from openai import OpenAI
import os

def generate_interview_questions(api_key, context, resume_text):
    """
    Generate interview questions using DeepSeek API.
    
    context: dict containing 'identity', 'position', 'focus'
    resume_text: cleaned resume text
    """
    if not api_key:
        return "Error: Please provide a valid API Key."
        
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

    prompt = f"""
你是一位资深的 {context.get('identity', '面试官')}。
正在面试一位应聘 {context.get('position', '候选人')} 的候选人。
我希望重点考察候选人的：{context.get('focus', '综合能力')}。

以下是候选人的简历内容（已脱敏）：
\"\"\"
{resume_text}
\"\"\"

任务一：简历评分与标签提取
请先对简历进行简要分析：
1. 评分（0-100分）：基于岗位匹配度打分。
2. 核心标签（3-5个）：如 "Java", "高并发", "985院校" 等。

任务二：设计面试题
请设计 5-8 个高质量的面试问题。
包含：
1. 2-3 个针对其过往项目的具体深挖问题（STAR原则）。
2. 2-3 个针对其技术栈的基础与进阶问题。
3. 针对我要求的考察侧重的特定问题。

**重要要求**：对于每一个问题，必须提供【参考回答】，以便我判断候选人回答的质量。

输出格式：
请严格按照以下 Markdown 格式输出，不要包含其他废话：

# 分析结果
- **评分**: [分数]
- **标签**: [标签1], [标签2], ...

# 面试题库

## 1. [问题标题]
- **问题**: [具体问题内容]
- **考察点**: [考察点]
- **参考回答**: [详细的参考回答要点]

## 2. [问题标题]
...
"""

    try:
        print(f"DEBUG: Starting DeepSeek API call with model 'deepseek-chat'...")
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "You are a professional technical interviewer."},
                {"role": "user", "content": prompt},
            ],
            stream=False
        )
        print("DEBUG: API call successful.")
        return response.choices[0].message.content
    except Exception as e:
        print(f"DEBUG: API call failed: {str(e)}")
        return f"Error calling DeepSeek API: {str(e)}"
