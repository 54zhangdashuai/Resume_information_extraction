# DeepResume 面试官助手

这是一个基于 Streamlit 和 DeepSeek 大模型的智能简历面试题生成工具。

## 功能特点
*   **隐私安全**：本地去除简历中的联系方式（手机、邮箱、微信等）。
*   **智能出题**：根据你的面试官身份和考察侧重，生成定制化面试题。
*   **极简管理**：本地 SQLite 数据库管理简历文件。

## 如何在其他电脑上运行

### 1. 环境准备
确保电脑上已安装 **Python 3.8** 或更高版本。
可以在终端输入 `python --version` 检查。

### 2. 获取项目代码
将本项目文件夹完整复制到目标电脑。

### 3. 安装依赖
在项目根目录下打开终端（CMD 或 PowerShell），运行以下命令安装所需库：

```bash
pip install -r requirements.txt
```

### 4. 配置 API Key
在项目根目录下创建一个名为 `.env` 的文件（如果不存在），并填入你的 DeepSeek API Key：

```env
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```
*(注意：请替换为你真实的 Key)*

### 5. 启动应用
在终端运行以下命令启动系统：

```bash
streamlit run app.py
```

启动后，浏览器会自动打开 `http://localhost:8501`。

## 常见问题
*   **报错 `Module not found`**：请检查是否成功运行了 `pip install -r requirements.txt`。
*   **浏览器未自动打开**：手动复制终端显示的 `Local URL` 到浏览器访问。
