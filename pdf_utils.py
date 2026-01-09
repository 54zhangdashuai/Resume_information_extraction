import fitz  # PyMuPDF
import os
import sys
import json
import subprocess
import tempfile
import time

def extract_text_from_pdf(file_bytes, force_ocr=False) -> str:
    """
    智能提取管道:
    1. 尝试原生文本提取 (快速)。
    2. 如果文本稀疏 (<50字符) 或 force_ocr=True，则触发独立的 OCR 进程。
    """
    try:
        # 1. 原生提取 (快速路径)
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        
        native_text = "\n".join(text_parts)
        is_sparse = len(native_text.strip()) < 50
        
        # 逻辑: 如果用户强制 OCR，或者看起来像扫描件
        if force_ocr or (is_sparse and doc.page_count > 0):
            if is_sparse and not force_ocr:
                print(f"[Smart Check] Detected sparse text ({len(native_text.strip())} chars). Switching to OCR...")
            else:
                print("[OCR] Force OCR mode activated.")
                
            return run_isolated_ocr(file_bytes)
            
        return native_text
        
    except Exception as e:
        return f"[ERROR] 解析 PDF 失败: {str(e)}"

def run_isolated_ocr(file_bytes):
    """
    启动独立进程运行 ocr_worker.py。
    关键修复：使用二进制捕获输出，防止 Windows GBK 编码导致的 UnicodeDecodeError 崩溃。
    """
    temp_path = None
    try:
        # 1. 将字节写入临时文件 (Windows 下必须先关闭文件，子进程才能打开)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(file_bytes)
            temp_path = tmp.name
        
        # 2. 定位 worker 脚本
        current_dir = os.path.dirname(os.path.abspath(__file__))
        worker_script = os.path.join(current_dir, "ocr_worker.py")
        
        if not os.path.exists(worker_script):
            return "[ERROR] OCR Worker script not found. Please check deployment."
        
        # 3. 调用子进程
        python_exe = sys.executable
        
        print(f"[OCR] Spawning worker: {worker_script} for {temp_path}")
        start_time = time.time()
        
        # 设置环境变量，尝试让 Python 子进程输出 UTF-8
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        # 【修复重点】移除 text=True 和 encoding='utf-8'，改用二进制捕获
        result = subprocess.run(
            [python_exe, worker_script, temp_path],
            capture_output=True,  # 捕获原始字节
            env=env,              # 传递环境变量
            timeout=120           # 防止卡死
        )
        
        duration = time.time() - start_time
        print(f"[OCR] Worker finished in {duration:.2f}s")
        
        # 4. 健壮的混合解码策略 (Hybrid Decoding)
        def safe_decode(bytes_content):
            try:
                # 优先尝试 UTF-8 (预期格式)
                return bytes_content.decode('utf-8')
            except UnicodeDecodeError:
                try:
                    # 回退到 GBK (Windows 报错信息常见编码)
                    return bytes_content.decode('gbk')
                except UnicodeDecodeError:
                    # 最终手段: 忽略错误字节
                    return bytes_content.decode('utf-8', errors='ignore')

        stdout_str = safe_decode(result.stdout).strip()
        stderr_str = safe_decode(result.stderr).strip()

        if result.returncode != 0:
            # 子进程崩溃或失败
            err_msg = stderr_str or "Unknown error"
            print(f"[OCR Worker Error Log]: {err_msg}") 
            return f"[OCR ERROR] Engine Crash/Fail (Code {result.returncode}): {err_msg}"
            
        # 5. 解析 JSON 输出
        try:
            if not stdout_str:
                return f"[OCR System Error] No output from worker. Stderr: {stderr_str}"
                
            output_json = json.loads(stdout_str)
            if output_json.get("status") == "success":
                return f"[OCR Extracted]\n{output_json.get('text', '')}"
            else:
                return f"[OCR Failed] {output_json.get('message', 'Unknown error')}"
        except json.JSONDecodeError:
            # 容错：如果 stdout 被污染 (例如有额外的 print)，尝试用正则提取 JSON
            import re
            json_match = re.search(r'\{.*\}', stdout_str, re.DOTALL)
            if json_match:
                try:
                    output_json = json.loads(json_match.group(0))
                    if output_json.get("status") == "success":
                         return f"[OCR Extracted]\n{output_json.get('text', '')}"
                except:
                    pass
            
            return f"[OCR System Error] Invalid output format. Raw stdout: {stdout_str[:200]}..."

    except subprocess.TimeoutExpired:
        return "[OCR ERROR] 扫描超时 (Timeout). 文件可能过大或 OCR 引擎卡死。"
    except Exception as e:
        return f"[OCR ERROR] 调用失败: {str(e)}"
    finally:
        # 清理临时文件
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass

if __name__ == "__main__":
    pass