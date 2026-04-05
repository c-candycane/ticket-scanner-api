"""
API test scripti - OCR modunu test eder
"""
import os
import sys
import base64
import requests
import json

# API URL
API_URL = "http://localhost:5050"

def test_scan_ticket():
    """Fiş tarama endpoint'ini test et"""

    # Test görüntüsü
    uploads_dir = os.path.join(os.path.dirname(__file__), 'uploads')
    test_image = '20260127_224035_ornek-market-raf-ve-kasa-fiyatlari-farkli-1.jpg'
    test_image_path = os.path.join(uploads_dir, test_image)

    if not os.path.exists(test_image_path):
        print(f"Test görüntüsü bulunamadı: {test_image_path}")
        return

    # Görüntüyü base64'e çevir
    with open(test_image_path, 'rb') as f:
        image_bytes = f.read()

    image_b64 = base64.b64encode(image_bytes).decode('utf-8')

    # API isteği hazırla
    payload = {
        "files": [
            {
                "filename": test_image,
                "base64": image_b64,
                "type": "image/jpeg"
            }
        ]
    }

    print("=" * 60)
    print("🚀 API FİŞ TARAMA TESTİ")
    print("=" * 60)
    print(f"Test görüntüsü: {test_image}")
    print(f"API URL: {API_URL}/scan_ticket")
    print("=" * 60)

    # İstek gönder
    print("\n📤 İstek gönderiliyor...")
    response = requests.post(
        f"{API_URL}/scan_ticket",
        json=payload,
        headers={"Content-Type": "application/json"}
    )

    print(f"\n📥 Yanıt Kodu: {response.status_code}")
    print("=" * 60)

    result = response.json()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("=" * 60)

    if result.get("success"):
        print("\n✅ TEST BAŞARILI!")
        if result.get("receipts"):
            receipt = result["receipts"][0]
            print(f"\n📋 Fiş Özeti:")
            print(f"   Mağaza: {receipt.get('store', {}).get('name', 'N/A')}")
            print(f"   Tarih: {receipt.get('date', 'N/A')}")
            print(f"   Toplam: {receipt.get('payment', {}).get('total', 'N/A')} TL")
            print(f"   Ürün Sayısı: {len(receipt.get('items', []))}")
    else:
        print("\n❌ TEST BAŞARISIZ!")
        print(f"Hata: {result.get('error', 'Bilinmiyor')}")


if __name__ == '__main__':
    # Health check
    try:
        r = requests.get(f"{API_URL}/health")
        health = r.json()
        print(f"API Durumu: {health.get('status', 'N/A')}")
        print(f"Provider: {health.get('llm_provider', 'N/A')}")
        print(f"OCR Hazır: {health.get('ocr_available', False)}")
        print()
    except Exception as e:
        print(f"❌ API'ye bağlanılamadı: {e}")
        sys.exit(1)

    test_scan_ticket()
