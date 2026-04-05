"""
OCR modülü test scripti
"""
import os
import sys

# Mevcut dizini path'e ekle
sys.path.insert(0, os.path.dirname(__file__))

from extraction.ocr_local import process_receipt_with_ocr, check_ocr_available

def test_ocr():
    # OCR durumunu kontrol et
    status = check_ocr_available()
    print("=" * 50)
    print("OCR Durumu:")
    print(f"  EasyOCR: {'✅' if status['easyocr'] else '❌'}")
    print(f"  Pillow: {'✅' if status['pillow'] else '❌'}")
    print(f"  Hazır: {'✅' if status['ready'] else '❌'}")
    print("=" * 50)

    if not status['ready']:
        print("OCR kullanılamıyor. Gerekli paketleri yükleyin:")
        print("  pip install easyocr Pillow")
        return

    # Test görüntüsü bul
    uploads_dir = os.path.join(os.path.dirname(__file__), 'uploads')

    # Önce çalıştığını bildiğimiz görüntüyü dene
    preferred_images = [
        '20260127_224035_ornek-market-raf-ve-kasa-fiyatlari-farkli-1.jpg',
    ]

    test_image_path = None
    for img in preferred_images:
        path = os.path.join(uploads_dir, img)
        if os.path.exists(path):
            test_image_path = path
            break

    # Yoksa herhangi bir jpg bul
    if not test_image_path:
        test_images = [f for f in os.listdir(uploads_dir) if f.endswith(('.jpg', '.jpeg', '.png'))]
        if test_images:
            test_image_path = os.path.join(uploads_dir, test_images[0])

    if not test_image_path:
        print("Test görüntüsü bulunamadı. 'uploads' klasörüne bir fiş görüntüsü ekleyin.")
        return

    # İlk görüntüyü test et
    print(f"\nTest görüntüsü: {os.path.basename(test_image_path)}")
    print("=" * 50)

    with open(test_image_path, 'rb') as f:
        image_bytes = f.read()

    result = process_receipt_with_ocr(image_bytes)

    print("\n" + "=" * 50)
    print("SONUÇ:")
    print("=" * 50)
    print(f"Başarılı: {result['success']}")
    if result['error']:
        print(f"Hata: {result['error']}")

    if result['data']:
        import json
        print("\nÇıkarılan Veri:")
        print(json.dumps(result['data'], indent=2, ensure_ascii=False))


if __name__ == '__main__':
    test_ocr()
