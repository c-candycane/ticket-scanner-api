"""
Local OCR tabanlı fiş okuma modülü
EasyOCR + Akıllı Pattern Matching ile Vision LLM'den bağımsız çalışır
"""

import re
import json
from typing import Optional, List, Tuple
import io

try:
    import easyocr
    EASYOCR_AVAILABLE = True
except ImportError:
    easyocr = None
    EASYOCR_AVAILABLE = False

try:
    from PIL import Image
    import numpy as np
    PIL_AVAILABLE = True
except ImportError:
    Image = None
    np = None
    PIL_AVAILABLE = False


# Global reader instance (lazy loading)
_reader = None


def get_ocr_reader():
    """EasyOCR reader'ı lazy load et"""
    global _reader
    if _reader is None:
        if not EASYOCR_AVAILABLE:
            raise ImportError("EasyOCR yüklü değil. 'pip install easyocr' çalıştırın.")
        print("🔄 EasyOCR yükleniyor (ilk seferde biraz zaman alabilir)...")
        _reader = easyocr.Reader(['tr', 'en'], gpu=False)  # GPU varsa True yapın
        print("✅ EasyOCR hazır!")
    return _reader


def image_bytes_to_array(image_bytes: bytes) -> 'np.ndarray':
    """Image bytes'ı numpy array'e çevir"""
    if not PIL_AVAILABLE:
        raise ImportError("PIL yüklü değil. 'pip install Pillow' çalıştırın.")

    try:
        image = Image.open(io.BytesIO(image_bytes))
    except Exception as e:
        # Alternatif: direkt bytes'tan numpy array oluştur
        import tempfile
        import os

        # Geçici dosyaya yaz ve oku
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp:
            tmp.write(image_bytes)
            tmp_path = tmp.name

        try:
            image = Image.open(tmp_path)
        finally:
            os.unlink(tmp_path)

    # RGB'ye çevir (RGBA veya grayscale olabilir)
    if image.mode != 'RGB':
        image = image.convert('RGB')
    return np.array(image)


def extract_text_from_image(image_bytes: bytes) -> List[Tuple[str, float]]:
    """
    Görüntüden metin çıkar
    Returns: [(text, confidence), ...]
    """
    reader = get_ocr_reader()
    image_array = image_bytes_to_array(image_bytes)

    # OCR yap
    results = reader.readtext(image_array)

    # [(bbox, text, confidence), ...] -> [(text, confidence), ...]
    text_results = [(result[1], result[2]) for result in results]

    return text_results


def get_full_text(ocr_results: List[Tuple[str, float]]) -> str:
    """OCR sonuçlarını tek metin olarak birleştir"""
    return "\n".join([text for text, _ in ocr_results])


# ============================================================
# PATTERN MATCHING FONKSİYONLARI
# ============================================================

def extract_store_name(text: str, lines: List[str]) -> Optional[str]:
    """Mağaza adını çıkar (genellikle ilk satırlarda büyük harflerle)"""

    known_stores = [
        "MİGROS", "MIGROS", "BİM", "BIM", "A101", "ŞOK", "SOK", "CARREFOUR",
        "METRO", "MACRO", "TEKNOSA", "MEDIAMARKT", "GRATIS", "WATSONS",
        "LC WAIKIKI", "KOÇTAŞ", "BAUHAUS", "IKEA", "DECATHLON", "BOYNER",
        "HİPERMARKET", "HIPERMARKET", "MARKET", "SÜPERMARKET", "SUPERMARKET"
    ]

    # Bilinen mağaza adlarını ara (fuzzy matching)
    text_lower = text.lower()
    for store in known_stores:
        if store.lower() in text_lower:
            # Tam mağaza adını bulmaya çalış
            for line in lines[:10]:
                if store.lower() in line.lower():
                    return line.strip()
            return store

    # "MARKET", "HİPER", "SÜPER" içeren satırları ara
    market_keywords = ['market', 'hiper', 'super', 'süper', 'gida', 'gıda']
    for line in lines[:10]:
        line_lower = line.lower()
        if any(kw in line_lower for kw in market_keywords):
            return line.strip()

    # "TEŞEKKÜRLER" satırını atla, bir sonrakini al
    skip_words = ['teşekkür', 'tesekk', 'hosgeldin', 'hoşgeldin', 'iyi günler']
    for i, line in enumerate(lines[:10]):
        line_stripped = line.strip()
        line_lower = line_stripped.lower()

        # Atlanacak satırları geç
        if any(sw in line_lower for sw in skip_words):
            continue

        # En az 4 karakter ve büyük harfle başlayan
        if len(line_stripped) >= 4:
            # Tarih, saat veya sayı satırı değilse
            if not re.match(r'^[\d.,:/-]+$', line_stripped):
                return line_stripped

    return None


def extract_date(text: str) -> Optional[str]:
    """Tarih çıkar ve YYYY-MM-DD HH:MM formatına çevir"""

    date_patterns = [
        # TARİH: 10.11.2023 veya TARtH: 10,11,2023
        r'TAR[iİtI]H\s*[:\s]*(\d{1,2})[.,/](\d{1,2})[.,/](\d{4})',
        # DD.MM.YYYY HH:MM veya DD.MM.YYYY HH:MM:SS
        r'(\d{2})[./,](\d{2})[./,](\d{4})\s*(\d{2})[:\s](\d{2})(?::(\d{2}))?',
        # DD.MM.YYYY (saat olmadan)
        r'(\d{2})[./,](\d{2})[./,](\d{4})',
        # DD/MM/YY HH:MM
        r'(\d{2})[./,](\d{2})[./,](\d{2})\s*(\d{2})[:\s](\d{2})',
        # DD/MM/YY (saat olmadan)
        r'(\d{2})[./,](\d{2})[./,](\d{2})',
    ]

    # Saat için ayrı pattern
    time_pattern = r'SA[AaĞğ]*[tT]?\s*[:\s]*(\d{1,2})[:\s;,](\d{2})'

    date_str = None
    time_str = "00:00"

    for pattern in date_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            groups = match.groups()

            if len(groups) >= 3:
                day, month, year = groups[0], groups[1], groups[2]

                # 2 haneli yılı 4 haneli yap
                if len(year) == 2:
                    year = "20" + year

                # Gün ve ayı 2 haneli yap
                day = day.zfill(2)
                month = month.zfill(2)

                if len(groups) >= 5 and groups[3] and groups[4]:
                    time_str = f"{groups[3].zfill(2)}:{groups[4].zfill(2)}"

                date_str = f"{year}-{month}-{day}"
                break

    # Saat ayrı satırda olabilir
    time_match = re.search(time_pattern, text, re.IGNORECASE)
    if time_match and date_str:
        hour = time_match.group(1).zfill(2)
        minute = time_match.group(2).zfill(2)
        time_str = f"{hour}:{minute}"

    if date_str:
        return f"{date_str} {time_str}"

    return None


def extract_tax_number(text: str) -> Optional[str]:
    """Vergi numarasını çıkar (VKN/TCKN)"""

    patterns = [
        r'VKN\s*[:\s]*(\d{10,11})',
        r'TCKN\s*[:\s]*(\d{10,11})',
        r'V\.?K\.?N\.?\s*[:\s]*(\d{10,11})',
        r'T\.?C\.?K\.?N\.?\s*[:\s]*(\d{10,11})',
        r'VERGİ\s*NO\s*[:\s]*(\d{10,11})',
        r'VERGI\s*NO\s*[:\s]*(\d{10,11})',
        # Sadece 10-11 haneli numara
        r'\b(\d{10,11})\b',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)

    return None


def extract_address(text: str, lines: List[str]) -> Optional[str]:
    """Adres çıkar"""

    address_keywords = ['MAH', 'CAD', 'SOK', 'APT', 'NO:', 'BULVARI', 'SK.', 'CD.']

    for i, line in enumerate(lines):
        line_upper = line.upper()
        if any(kw in line_upper for kw in address_keywords):
            # Bu satır ve varsa sonraki satırı birleştir
            address = line.strip()
            if i + 1 < len(lines) and len(lines[i + 1]) > 5:
                next_line = lines[i + 1].strip()
                if any(kw in next_line.upper() for kw in address_keywords + ['İSTANBUL', 'ANKARA', 'İZMİR']):
                    address += " " + next_line
            return address

    return None


def extract_items(text: str, lines: List[str]) -> List[dict]:
    """Ürün satırlarını çıkar"""

    items = []

    # Skip edilecek anahtar kelimeler
    skip_keywords = ['TOPLAM', 'KDV', 'NAKİT', 'KART', 'PARA', 'VERGİ', 'ARA', 'TUTAR',
                     'FİŞ', 'FIS', 'TARİH', 'TARIH', 'SAAT', 'NO:', 'KASİYER', 'KASIYER',
                     'VAKIFBANK', 'GARANTİ', 'YAPI', 'AKBANK', 'İŞ BANK', 'ZIRAAT',
                     'TEŞEKKÜR', 'TESEKK', 'HOŞGELDİN', 'HOSGELDIN', 'EKU', 'VKN', 'TCKN']

    # Barkod pattern'i (13 haneli EAN, 8 haneli UPC vb.)
    barcode_pattern = r'^\d{8,14}$'

    # Fiyat pattern'i - satır sonunda fiyat
    price_at_end_pattern = r'([\d]+[.,][\d]{2})\s*$'

    # Miktar pattern'leri
    qty_patterns = [
        r'[*xX]\s*(\d+)',  # *2, x3, X2
        r'(\d+)\s*[xX*]',  # 2x, 2*, 2X
        r'^(\d+)\s+',      # Satır başında sayı
    ]

    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # Boş veya çok kısa satırları atla
        if len(line) < 2:
            i += 1
            continue

        # Skip edilecek satırları atla
        if any(kw in line.upper() for kw in skip_keywords):
            i += 1
            continue

        # Barkod satırı ise, sonraki satırlarda ürün adı ve fiyat ara
        if re.match(barcode_pattern, line):
            product_name_parts = []
            product_price = None
            product_qty = 1
            found_price = False

            # Sonraki 6 satıra bak
            for j in range(1, 7):
                if i + j >= len(lines):
                    break
                next_line = lines[i + j].strip()

                if len(next_line) < 1:
                    continue

                # Skip keyword varsa dur
                if any(kw in next_line.upper() for kw in skip_keywords):
                    break

                # Başka barkod varsa dur
                if re.match(barcode_pattern, next_line):
                    break

                # Sadece sayı olan satır - fiyat olabilir
                # "9,01" veya "920" veya "95" gibi
                if re.match(r'^[\d]+[.,]?[\d]*$', next_line):
                    # İlk sayıyı fiyat olarak al
                    if not found_price:
                        try:
                            # Eğer virgül/nokta yoksa ve 3+ hane ise, son 2 haneyi kuruş kabul et
                            if ',' not in next_line and '.' not in next_line:
                                if len(next_line) >= 3:
                                    product_price = float(next_line[:-2] + '.' + next_line[-2:])
                                else:
                                    product_price = float(next_line)
                            else:
                                product_price = parse_price(next_line)
                            found_price = True
                        except:
                            pass
                    continue

                # Fiyat ara (xx.xx veya xx,xx formatında) - satır sonunda
                price_match = re.search(price_at_end_pattern, next_line)
                if price_match and not found_price:
                    product_price = parse_price(price_match.group(1))
                    found_price = True
                    # Ürün adı da aynı satırda olabilir
                    potential_name = next_line[:price_match.start()].strip()
                    if len(potential_name) > 2 and not re.match(r'^[\d.,]+$', potential_name):
                        product_name_parts.append(potential_name)
                    continue

                # Miktar ara
                for qp in qty_patterns:
                    qty_match = re.search(qp, next_line)
                    if qty_match:
                        product_qty = int(qty_match.group(1))
                        break

                # Ürün adı ara (sayı ve sembol olmayan satır, en az 2 karakter)
                if not re.match(r'^[\d.,*xX%\s]+$', next_line) and len(next_line) >= 2:
                    # Tek harf satırlarını atla
                    if len(next_line) > 1:
                        product_name_parts.append(next_line)

            # Ürün adını birleştir
            product_name = ' '.join(product_name_parts) if product_name_parts else None

            if product_name and product_price:
                items.append({
                    "name": product_name,
                    "quantity": product_qty,
                    "unitPrice": round(product_price / product_qty, 2) if product_qty > 1 else product_price,
                    "total": round(product_price, 2)
                })

            i += 1
            continue

        # Barkod olmayan satırda ürün adı + fiyat formatı ara
        # Örnek: "ÜRÜN ADI    10.00" veya "ÜRÜN ADI  2x5.00  10.00"

        # Pattern 1: Ad + miktar x fiyat + toplam
        match = re.match(r'^(.+?)\s+(\d+)\s*[xX*]\s*([\d.,]+)\s+([\d.,]+)$', line)
        if match:
            try:
                name = match.group(1).strip()
                qty = int(match.group(2))
                unit_price = parse_price(match.group(3))
                total = parse_price(match.group(4))
                if name and total > 0:
                    items.append({
                        "name": name,
                        "quantity": qty,
                        "unitPrice": round(unit_price, 2),
                        "total": round(total, 2)
                    })
                    i += 1
                    continue
            except (ValueError, ZeroDivisionError):
                pass

        # Pattern 2: Ad + fiyat
        match = re.match(r'^(.+?)\s{2,}([\d]+[.,][\d]{2})$', line)
        if match:
            try:
                name = match.group(1).strip()
                total = parse_price(match.group(2))
                if name and len(name) > 2 and total > 0:
                    # Skip keyword kontrolü
                    if not any(kw in name.upper() for kw in skip_keywords):
                        items.append({
                            "name": name,
                            "quantity": 1,
                            "unitPrice": round(total, 2),
                            "total": round(total, 2)
                        })
                        i += 1
                        continue
            except ValueError:
                pass

        i += 1

    return items


def parse_price(price_str: str) -> float:
    """Fiyat string'ini float'a çevir"""
    # Virgülü noktaya çevir
    price_str = price_str.replace(',', '.')
    # Birden fazla nokta varsa sadece sonuncusunu bırak
    parts = price_str.split('.')
    if len(parts) > 2:
        price_str = ''.join(parts[:-1]) + '.' + parts[-1]
    return float(price_str)


def extract_total(text: str) -> Optional[float]:
    """Toplam tutarı çıkar"""

    patterns = [
        r'GENEL\s*TOPLAM\s*[:\s*]*([\d.,]+)',
        r'TOPLAM\s*[:\s*]*([\d.,]+)',
        r'ÖDENECEK\s*[:\s*]*([\d.,]+)',
        r'TUTAR\s*[:\s*]*([\d.,]+)',
        r'TOP\s*[:\s]*([\d.,]+)',
        # *61,90 veya *61.90 formatı (yıldız ile başlayan)
        r'\*\s*([\d]+[.,][\d]+)',
    ]

    totals = []
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            try:
                value = parse_price(match)
                if value > 0:
                    totals.append(value)
            except ValueError:
                continue

    # En büyük değeri döndür (genellikle toplam en büyük değerdir)
    return max(totals) if totals else None


def extract_subtotal(text: str) -> Optional[float]:
    """Ara toplamı çıkar"""

    patterns = [
        r'ARA\s*TOPLAM\s*[:\s]*([\d.,]+)',
        r'ARA\s*TOP\s*[:\s]*([\d.,]+)',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return parse_price(match.group(1))
            except ValueError:
                continue

    return None


def extract_tax_amount(text: str) -> Optional[float]:
    """KDV tutarını çıkar"""

    patterns = [
        r'TOPKDV\s*[:\s*]*([\d.,]+)',
        r'TOP\s*KDV\s*[:\s*]*([\d.,]+)',
        r'KDV\s*TOPLAM\s*[:\s*]*([\d.,]+)',
        r'KDV\s*TUTARI\s*[:\s*]*([\d.,]+)',
        # *4,53 gibi formatlar (TOPKDV satırından sonraki değer)
        r'TOPKDV\s*\*\s*([\d.,]+)',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return parse_price(match.group(1))
            except ValueError:
                continue

    return None


def extract_payment_type(text: str) -> str:
    """Ödeme türünü çıkar"""

    text_upper = text.upper()

    if 'NAKİT' in text_upper or 'NAKIT' in text_upper or 'CASH' in text_upper:
        return 'Cash'
    elif 'KREDİ' in text_upper or 'KREDI' in text_upper or 'CREDIT' in text_upper:
        return 'CreditCard'
    elif 'BANKA' in text_upper or 'DEBIT' in text_upper:
        return 'DebitCard'

    return 'Cash'  # Varsayılan


# ============================================================
# ANA FONKSİYON
# ============================================================

def process_receipt_with_ocr(image_bytes: bytes) -> dict:
    """
    Fiş görüntüsünü OCR ile işle ve yapılandırılmış veri döndür

    Returns:
        {
            "success": bool,
            "data": {...} veya None,
            "raw_text": str,
            "error": str veya None
        }
    """

    print("\n" + "=" * 60)
    print("🔍 LOCAL OCR İLE FİŞ TARAMA")
    print("=" * 60)

    try:
        # OCR yap
        print("📸 OCR işleniyor...")
        ocr_results = extract_text_from_image(image_bytes)
        full_text = get_full_text(ocr_results)
        lines = [text for text, _ in ocr_results]

        print(f"📝 {len(lines)} satır metin bulundu")
        print("\n--- HAM METİN ---")
        print(full_text)
        print("--- HAM METİN SONU ---\n")

        # Bilgileri çıkar
        print("🔧 Bilgiler çıkarılıyor...")

        store_name = extract_store_name(full_text, lines)
        date = extract_date(full_text)
        tax_number = extract_tax_number(full_text)
        address = extract_address(full_text, lines)
        items = extract_items(full_text, lines)
        total = extract_total(full_text)
        subtotal = extract_subtotal(full_text)
        tax_amount = extract_tax_amount(full_text)
        payment_type = extract_payment_type(full_text)

        # Eğer subtotal yoksa hesapla
        if subtotal is None and items:
            subtotal = sum(item['total'] for item in items)

        # Eğer toplam yoksa subtotal'dan al
        if total is None and subtotal:
            total = subtotal

        # KDV oranını tahmin et
        tax_rate = 0.08  # Varsayılan
        if tax_amount and subtotal and subtotal > 0:
            calculated_rate = tax_amount / subtotal
            if 0.07 <= calculated_rate <= 0.09:
                tax_rate = 0.08
            elif 0.17 <= calculated_rate <= 0.19:
                tax_rate = 0.18
            elif 0.00 <= calculated_rate <= 0.02:
                tax_rate = 0.01

        # Sonuç oluştur
        result = {
            "store": {
                "name": store_name,
                "address": address,
                "taxNumber": tax_number
            },
            "date": date,
            "items": items if items else [],
            "payment": {
                "subTotal": round(subtotal, 2) if subtotal else None,
                "taxRate": tax_rate,
                "taxAmount": round(tax_amount, 2) if tax_amount else None,
                "total": round(total, 2) if total else None,
                "paymentType": payment_type
            }
        }

        print("\n✅ ÇIKARIM TAMAMLANDI")
        print("-" * 40)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print("-" * 40)

        return {
            "success": True,
            "data": result,
            "raw_text": full_text,
            "error": None
        }

    except Exception as e:
        print(f"\n❌ OCR HATASI: {str(e)}")
        return {
            "success": False,
            "data": None,
            "raw_text": "",
            "error": str(e)
        }


def check_ocr_available() -> dict:
    """OCR bağımlılıklarının durumunu kontrol et"""
    return {
        "easyocr": EASYOCR_AVAILABLE,
        "pillow": PIL_AVAILABLE,
        "ready": EASYOCR_AVAILABLE and PIL_AVAILABLE
    }
