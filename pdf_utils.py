import fitz  # PyMuPDF
import os
import sys
import json
import subprocess
import tempfile
import time

# NOTE: No heavy OCR imports here!
# import paddleocr  <-- REMOVED

def extract_text_from_pdf(file_bytes, force_ocr=False) -> str:
    """
    Smart extraction pipeline:
    1. Try native text extraction (fast).
    2. If text is sparse (<50 chars) OR force_ocr=True, trigger isolated OCR worker.
    """
    try:
        # 1. Native Extraction (Fast Path)
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        
        native_text = "\n".join(text_parts)
        is_sparse = len(native_text.strip()) < 50
        
        # Logic: If user forced OCR, OR if it looks like a scanned doc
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
    Spawns a separate process to run ocr_worker.py.
    This protects the main app from OCR engine crashes.
    """
    temp_path = None
    try:
        # 1. Write bytes to a temp file
        # We need to close the file so the subprocess can open it on Windows
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(file_bytes)
            temp_path = tmp.name
        
        # 2. Locate the worker script
        # Assumes ocr_worker.py is in the same directory as this file
        current_dir = os.path.dirname(os.path.abspath(__file__))
        worker_script = os.path.join(current_dir, "ocr_worker.py")
        
        if not os.path.exists(worker_script):
            return "[ERROR] OCR Worker script not found. Please check deployment."
        
        # 3. Call Subprocess
        # Use the same python interpreter as the current process
        python_exe = sys.executable
        
        print(f"[OCR] Spawning worker: {worker_script} for {temp_path}")
        start_time = time.time()
        
        # Set a timeout (e.g., 120 seconds) to prevent hanging
        result = subprocess.run(
            [python_exe, worker_script, temp_path],
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=120
        )
        
        duration = time.time() - start_time
        print(f"[OCR] Worker finished in {duration:.2f}s")
        
        # 4. Parse Output
        stdout_str = result.stdout if result.stdout else ""
        stderr_str = result.stderr if result.stderr else ""

        if result.returncode != 0:
            # Subprocess crashed or failed
            err_msg = stderr_str.strip() or "Unknown error"
            return f"[OCR ERROR] Engine Crash/Fail (Code {result.returncode}): {err_msg}"
            
        # Parse JSON from stdout
        # The worker prints ONLY the JSON result to stdout (logs go to stderr)
        try:
            if not stdout_str.strip():
                return f"[OCR System Error] No output from worker. Stderr: {stderr_str}"
                
            output_json = json.loads(stdout_str.strip())
            if output_json.get("status") == "success":
                return f"[OCR Extracted]\n{output_json.get('text', '')}"
            else:
                return f"[OCR Failed] {output_json.get('message', 'Unknown error')}"
        except json.JSONDecodeError:
            # Fallback if non-JSON output polluted stdout
            return f"[OCR System Error] Invalid output format: {stdout_str[:200]}..."

    except subprocess.TimeoutExpired:
        return "[OCR ERROR] 扫描超时 (Timeout). 文件可能过大或 OCR 引擎卡死。"
    except Exception as e:
        return f"[OCR ERROR] 调用失败: {str(e)}"
    finally:
        # Cleanup temp file
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass

if __name__ == "__main__":
    pass
