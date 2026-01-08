try:
    import onnxruntime
    print(f"ONNX Runtime imported: {onnxruntime.__version__}")
    from rapidocr_onnxruntime import RapidOCR
    print("Import successful!")
    ocr = RapidOCR()
    print("Initialization successful!")
except ImportError as e:
    print(f"ImportError: {e}")
except Exception as e:
    print(f"Other Error: {e}")
    import traceback
    traceback.print_exc()
