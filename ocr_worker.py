import sys
import os
import json
import logging
import argparse
import numpy as np
import cv2
import fitz  # PyMuPDF

# 配置日志输出到 stderr，保持 stdout 干净用于输出 JSON 结果
logging.basicConfig(level=logging.INFO, stream=sys.stderr, format='%(asctime)s - %(levelname)s - %(message)s')

def run_ocr_process(file_path):
    """
    使用 RapidOCR (ONNX Runtime) 的独立 OCR 工作进程。
    相比 PaddleOCR 更轻量、稳定且不易崩溃。
    """
    try:
        logging.info(f"RapidOCR Worker started for: {file_path}")
        
        # 延迟导入以确保隔离性
        from rapidocr_onnxruntime import RapidOCR
        
        # 初始化引擎
        logging.info("Initializing RapidOCR engine...")
        ocr_engine = RapidOCR()
        
        # 读取 PDF
        doc = fitz.open(file_path)
        ocr_text_parts = []
        
        logging.info(f"Processing {doc.page_count} pages...")
        
        for i, page in enumerate(doc):
            # 将页面渲染为图像
            # 优化：matrix=1.5 (约 108 DPI) 足以识别文档，且比 2.0 快很多
            pix = page.get_pixmap(matrix=fitz.Matrix(1, 1))
            img_bytes = pix.tobytes("png")
            
            # 转换为 numpy 数组供 OpenCV/RapidOCR 使用
            img_array = np.frombuffer(img_bytes, dtype=np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
            
            # 执行 OCR
            # RapidOCR 返回结果结构: [[box, text, score], ...]
            result, _ = ocr_engine(img)
            
            page_text = ""
            if result:
                # 提取文本部分 (index 1)
                lines = [line[1] for line in result]
                page_text = "\n".join(lines)
            
            ocr_text_parts.append(page_text)
            
            if (i + 1) % 5 == 0:
                logging.info(f"Processed {i+1} pages...")
        
        full_text = "\n".join(ocr_text_parts)
        
        # 将结果封装为 JSON 并输出到 STDOUT
        result_payload = {
            "status": "success",
            "text": full_text
        }
        # ensure_ascii=False 允许直接输出中文，配合主程序的 safe_decode 即可
        print(json.dumps(result_payload, ensure_ascii=False))
        logging.info("Worker finished successfully.")
        
    except Exception as e:
        logging.error(f"RapidOCR Worker failed: {e}")
        # 返回错误 JSON
        error_payload = {
            "status": "error",
            "message": str(e)
        }
        print(json.dumps(error_payload, ensure_ascii=False))
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Isolated RapidOCR Worker")
    parser.add_argument("file_path", help="Path to the PDF file")
    args = parser.parse_args()
    
    run_ocr_process(args.file_path)