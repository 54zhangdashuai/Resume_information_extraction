import sys
import os
import json
import logging
import argparse
import io
import numpy as np
import cv2
import fitz  # PyMuPDF

# Configure logging to stderr so stdout is kept clean for results
logging.basicConfig(level=logging.INFO, stream=sys.stderr, format='%(asctime)s - %(levelname)s - %(message)s')

def run_ocr_process(file_path):
    """
    Main entry point for the isolated OCR worker using RapidOCR.
    RapidOCR is based on ONNX Runtime, offering high stability and performance on CPU.
    """
    try:
        logging.info(f"RapidOCR Worker started for: {file_path}")
        
        # Late import to ensure isolation
        from rapidocr_onnxruntime import RapidOCR
        
        # Initialize Engine
        logging.info("Initializing RapidOCR engine...")
        # RapidOCR() automatically loads default models (ch_PP-OCRv3 or v4 usually)
        ocr_engine = RapidOCR()
        
        # Read PDF/Image
        doc = fitz.open(file_path)
        ocr_text_parts = []
        
        logging.info(f"Processing {doc.page_count} pages...")
        
        for i, page in enumerate(doc):
            # Render page to image
            # zoom=2 for better resolution (2x DPI)
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_bytes = pix.tobytes("png")
            
            # Convert bytes to numpy array
            img_array = np.frombuffer(img_bytes, dtype=np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
            
            # Run OCR
            # RapidOCR returns a list of [box, text, score]
            result, _ = ocr_engine(img)
            
            page_text = ""
            if result:
                # result structure: [[box, text, score], ...]
                # We just extract the text part (index 1)
                lines = [line[1] for line in result]
                page_text = "\n".join(lines)
            
            ocr_text_parts.append(page_text)
            
            if (i + 1) % 5 == 0:
                logging.info(f"Processed {i+1} pages...")
        
        full_text = "\n".join(ocr_text_parts)
        
        # Output result to STDOUT as a JSON object for safe parsing
        result_payload = {
            "status": "success",
            "text": full_text
        }
        print(json.dumps(result_payload, ensure_ascii=False))
        logging.info("Worker finished successfully.")
        
    except Exception as e:
        logging.error(f"RapidOCR Worker failed: {e}")
        # Return error JSON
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
