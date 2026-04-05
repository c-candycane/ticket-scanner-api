"""
Fiş Tarama API

Fiş/fatura görsellerini yükleyip LLM ile işleyen Flask API.

Kullanım:
    python app.py
    POST http://localhost:5000/scan_ticket
"""

from flask import Flask, jsonify, request
from flask_cors import CORS
import os
import uuid
import base64
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def safe_float(value, default=0.0):
    """Güvenli float dönüşümü"""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def transform_to_receipt_format(llm_data: dict, filename: str) -> dict:
    """LLM çıktısını istenilen receipt formatına dönüştür"""
    
    store_data = llm_data.get("store", {}) or {}
    payment_data = llm_data.get("payment", {}) or {}
    items_data = llm_data.get("items", []) or []
    
    items = []
    for item in items_data:
        if item is None:
            continue
        items.append({
            "name": item.get("name") or "",
            "quantity": safe_float(item.get("quantity"), 1),
            "unitPrice": safe_float(item.get("unitPrice") or item.get("unit_price")),
            "total": safe_float(item.get("total"))
        })
    
    sub_total = safe_float(payment_data.get("subTotal") or payment_data.get("sub_total"))
    tax_amount = safe_float(payment_data.get("taxAmount") or payment_data.get("tax_amount"))
    total = safe_float(payment_data.get("total"))
    tax_rate = safe_float(payment_data.get("taxRate") or payment_data.get("tax_rate"))
    
    if sub_total == 0 and total > 0 and tax_amount > 0:
        sub_total = total - tax_amount
    
    if tax_rate == 0 and sub_total > 0 and tax_amount > 0:
        tax_rate = round(tax_amount / sub_total, 2)
    
    return {
        "receiptId": f"FIS-{uuid.uuid4().hex[:8].upper()}",
        "filename": filename,
        "date": llm_data.get("date") or datetime.now().strftime("%Y-%m-%d %H:%M"),
        "store": {
            "name": store_data.get("name") or "",
            "address": store_data.get("address") or "",
            "taxNumber": store_data.get("taxNumber") or store_data.get("tax_number") or ""
        },
        "items": items,
        "payment": {
            "subTotal": sub_total,
            "taxRate": tax_rate,
            "taxAmount": tax_amount,
            "total": total,
            "paymentType": payment_data.get("paymentType") or payment_data.get("payment_type") or "Cash"
        }
    }


def process_receipt_image(image_bytes: bytes, filename: str) -> dict:
    """Fiş görselini LLM veya OCR ile işle"""

    saved_filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
    filepath = os.path.join(UPLOAD_FOLDER, saved_filename)

    with open(filepath, 'wb') as f:
        f.write(image_bytes)

    # Provider seçimi: "groq", "ollama" veya "ocr"
    provider = os.getenv("LLM_PROVIDER", "groq").lower()

    # OCR modu - Local ve hızlı
    if provider == "ocr":
        from extraction.ocr_local import process_receipt_with_ocr, check_ocr_available

        # OCR bağımlılıklarını kontrol et
        ocr_status = check_ocr_available()
        if not ocr_status["ready"]:
            missing = []
            if not ocr_status["easyocr"]:
                missing.append("easyocr")
            if not ocr_status["pillow"]:
                missing.append("Pillow")
            raise ValueError(f"OCR için gerekli paketler eksik: {', '.join(missing)}. 'pip install {' '.join(missing)}' çalıştırın.")

        print(f"\n[INFO] Provider: OCR (Local)")
        print(f"[INFO] Engine: EasyOCR")

        result = process_receipt_with_ocr(image_bytes)

        if result["success"] and result["data"]:
            return transform_to_receipt_format(result["data"], filename)
        else:
            raise ValueError(f"OCR ile fiş işlenemedi: {result.get('error', 'Bilinmeyen hata')}")

    # LLM modu (groq veya ollama)
    from extraction.schema import load_schema, get_validator
    from extraction.vision import attempt_extraction

    # Groq ayarları
    groq_api_key = os.getenv("GROQ_API_KEY", "")
    groq_model = os.getenv("GROQ_MODEL_NAME", "meta-llama/llama-4-scout-17b-16e-instruct")

    # Ollama ayarları
    ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model = os.getenv("OLLAMA_MODEL_NAME", "llava:13b")

    schema_path = os.path.join(os.path.dirname(__file__), "schema.json")
    
    # Provider'a göre doğrulama
    if provider == "groq" and not groq_api_key:
        raise ValueError("GROQ_API_KEY bulunamadı! .env dosyasını kontrol edin.")
    
    # Kullanılacak model
    model = ollama_model if provider == "ollama" else groq_model

    print(f"\n[INFO] Provider: {provider.upper()}")
    print(f"[INFO] Model: {model}")
    if provider == "ollama":
        print(f"[INFO] Ollama URL: {ollama_base_url}")

    schema = load_schema(schema_path)
    validator = get_validator(schema)
    
    result = attempt_extraction(
        image_bytes=image_bytes,
        schema=schema,
        validator=validator,
        api_key=groq_api_key,
        model=model,
        max_repairs=2,
        provider=provider,
        ollama_base_url=ollama_base_url
    )
    
    if result["valid"] and result["data"]:
        return transform_to_receipt_format(result["data"], filename)
    else:
        raise ValueError(f"Fiş işlenemedi: {result.get('error', 'Bilinmeyen hata')}")


@app.route('/scan_ticket', methods=['POST'])
def scan_ticket():
    """
    Fiş görsellerini tara ve yapılandırılmış veri döndür

    Beklenen JSON formatı:
    {
        "files": [
            {
                "filename": "receipt1.jpg",
                "base64": "iVBORw0KGgoAAAANSUhEUgAAAAUA...",
                "type": "image/jpeg"
            }
        ]
    }
    """

    # JSON body kontrolü
    if not request.is_json:
        return jsonify({
            "success": False,
            "error": "Content-Type 'application/json' olmalıdır."
        }), 400
    
    data = request.get_json()

    if not data or 'files' not in data:
        return jsonify({
            "success": False,
            "error": "'files' alanı gereklidir."
        }), 400

    files = data.get('files', [])

    if not files or len(files) == 0:
        return jsonify({
            "success": False,
            "error": "En az bir dosya gönderilmelidir."
        }), 400
    
    receipts = []
    errors = []
    
    for file_data in files:
        filename = file_data.get('filename', 'unknown.jpg')
        try:
            # Gerekli alanları kontrol et
            base64_data = file_data.get('base64')

            if not base64_data:
                raise ValueError("'base64' alanı gereklidir.")

            # Data URL formatını temizle (data:image/jpeg;base64,xxx -> xxx)
            if base64_data.startswith('data:'):
                # "data:image/jpeg;base64,xxxxx" formatından base64 kısmını al
                if ';base64,' in base64_data:
                    base64_data = base64_data.split(';base64,')[1]
                elif ',' in base64_data:
                    base64_data = base64_data.split(',')[1]

            # Base64'ü decode et
            try:
                image_bytes = base64.b64decode(base64_data)
            except Exception as e:
                raise ValueError(f"Base64 decode hatası: {str(e)}")

            receipt = process_receipt_image(image_bytes, filename)
            receipts.append(receipt)
        except Exception as e:
            import traceback
            print(f"[ERROR] Dosya işleme hatası: {filename}")
            print(f"[ERROR] Hata: {str(e)}")
            traceback.print_exc()
            errors.append({
                "filename": file_data.get('filename', 'unknown'),
                "error": str(e)
            })
    
    if not receipts and errors:
        error_response = {
            "success": False,
            "error": "Hiçbir dosya işlenemedi.",
            "errors": errors
        }
        print("\n" + "=" * 60)
        print("❌ BAŞARISIZ RESPONSE")
        print("=" * 60)
        import json
        print(json.dumps(error_response, indent=2, ensure_ascii=False))
        print("=" * 60 + "\n")
        return jsonify(error_response), 400

    response = {
        "success": True,
        "message": f"{len(receipts)} dosya başarıyla işlendi.",
        "receipts": receipts
    }
    
    if errors:
        response["errors"] = errors
        response["message"] = f"{len(receipts)} dosya işlendi, {len(errors)} dosya başarısız."
    
    print("\n" + "=" * 60)
    print("✅ BAŞARILI RESPONSE")
    print("=" * 60)
    import json
    print(json.dumps(response, indent=2, ensure_ascii=False))
    print("=" * 60 + "\n")

    return jsonify(response)


@app.route('/health', methods=['GET'])
def health_check():
    """API sağlık kontrolü"""
    provider = os.getenv("LLM_PROVIDER", "groq").lower()

    # OCR durumu
    ocr_status = {"ready": False}
    try:
        from extraction.ocr_local import check_ocr_available
        ocr_status = check_ocr_available()
    except:
        pass

    if provider == "ocr":
        model = "EasyOCR (Local)"
    elif provider == "ollama":
        model = os.getenv("OLLAMA_MODEL_NAME", "llava:13b")
    else:
        model = os.getenv("GROQ_MODEL_NAME", "meta-llama/llama-4-scout-17b-16e-instruct")

    return jsonify({
        "status": "healthy",
        "service": "ticket-scanner-api",
        "version": "1.0.0",
        "llm_provider": provider,
        "model": model,
        "ocr_available": ocr_status["ready"]
    })


if __name__ == '__main__':
    print("=" * 50)
    print("  Fiş Tarama API")
    print("  http://localhost:5000/scan_ticket")
    print("=" * 50)
    app.run(debug=True, port=5000, use_reloader=False)
