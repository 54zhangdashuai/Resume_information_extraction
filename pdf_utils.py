import fitz  # PyMuPDF
import os

def extract_text_from_pdf(file_bytes) -> str:
    """
    Extracts text from a PDF file (bytes).
    Returns the combined text string.
    """
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        text = []
        for page in doc:
            text.append(page.get_text())
        
        full_text = "\n".join(text)
        
        # Basic check for scanned PDF
        if len(full_text.strip()) < 50 and doc.page_count > 0:
            return "[WARNING] 检测到文本极少，此 PDF 可能是扫描件或图片。当前版本仅支持文本型 PDF 解析，请使用 OCR 工具转换后重试。"
            
        return full_text
    except Exception as e:
        return f"[ERROR] 解析 PDF 失败: {str(e)}"

if __name__ == "__main__":
    # Test with a dummy file if exists
    pass
