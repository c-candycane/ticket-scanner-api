import json
import re
import requests
from groq import Groq
from .utils import image_to_base64
from .schema import validate_json


SYSTEM_PROMPT = """Sen bir fiş/fatura görüntüsünden veri çıkaran yapay zeka modelisin.

GÖREV: Görüntüdeki TÜM bilgileri dikkatlice oku ve JSON formatında döndür.

KURALLAR:
1. SADECE geçerli JSON döndür - açıklama, markdown veya ek metin YAZMA
2. Türkçe fişlerde şu bilgileri ara:
   - store.name: Genellikle fişin EN ÜSTünde büyük harflerle yazar (örn: MİGROS, BİM, A101, ŞOK)
   - store.address: Mağaza adresi
   - store.taxNumber: "VKN", "TCKN", "Vergi No" yanında 10-11 haneli numara
   - date: GG.AA.YYYY veya GG/AA/YYYY formatında, YYYY-MM-DD HH:MM olarak döndür
   - items: Her ürün satırını oku (name, quantity, unitPrice, total)
   - payment.subTotal: Ara toplam
   - payment.taxAmount: "KDV", "TOPKDV", "KDV TOPLAM" yanındaki tutar
   - payment.total: "TOPLAM", "GENEL TOPLAM", "ÖDENECEK" yanındaki en büyük tutar
   - payment.paymentType: Ödeme yöntemi (Cash, CreditCard, DebitCard vb.)
3. Okunamayan alanları null yap, tahmin ETME
4. Para birimi belirtilmemişse TRY varsay
5. Tutarları sayı olarak yaz (₺, TL işaretleri olmadan)
"""


def clean_json_output(raw_output: str) -> str:
    """LLM çıktısından JSON'u temizle ve çıkar"""
    if not raw_output:
        return "{}"

    text = raw_output.strip()

    code_block_pattern = r'```(?:json)?\s*([\s\S]*?)\s*```'
    match = re.search(code_block_pattern, text)
    if match:
        text = match.group(1).strip()

    json_start = text.find('{')
    json_end = text.rfind('}')

    if json_start != -1 and json_end != -1 and json_end > json_start:
        text = text[json_start:json_end + 1]

    # Trailing comma'ları temizle (,] veya ,} durumları)
    text = re.sub(r',\s*]', ']', text)
    text = re.sub(r',\s*}', '}', text)

    # Single quote'ları double quote'a çevir (key ve value için)
    # Önce string içindeki apostrophe'leri koru
    text = re.sub(r"(?<!\\)'([^']*)'(?=\s*:)", r'"\1"', text)  # Keys
    text = re.sub(r":\s*'([^']*)'", r': "\1"', text)  # String values

    # // veya # ile başlayan comment'leri kaldır
    text = re.sub(r'//.*?(?=\n|$)', '', text)
    text = re.sub(r'#.*?(?=\n|$)', '', text)

    # Birden fazla boşluğu tek boşluğa indir
    text = re.sub(r'\n\s*\n', '\n', text)

    return text


def safe_json_parse(raw_output: str, attempt_num: int = 1) -> tuple:
    """Güvenli JSON parse - temizleme ile birlikte"""

    print("\n" + "=" * 60)
    print(f"🤖 MODEL ÇIKTISI (Deneme #{attempt_num})")
    print("=" * 60)
    print(raw_output)
    print("=" * 60 + "\n")

    try:
        parsed = json.loads(raw_output)
        print("✅ JSON PARSE BAŞARILI (direkt)")
        print("-" * 40)
        print(json.dumps(parsed, indent=2, ensure_ascii=False))
        print("-" * 40 + "\n")
        return parsed, None
    except json.JSONDecodeError as e:
        print(f"⚠️ Direkt parse başarısız: {str(e)}")

    cleaned = clean_json_output(raw_output)

    print("\n" + "-" * 60)
    print("🔧 TEMİZLENMİŞ JSON")
    print("-" * 60)
    print(cleaned)
    print("-" * 60 + "\n")

    try:
        parsed = json.loads(cleaned)
        print("✅ JSON PARSE BAŞARILI (temizleme sonrası)")
        print("-" * 40)
        print(json.dumps(parsed, indent=2, ensure_ascii=False))
        print("-" * 40 + "\n")
        return parsed, None
    except json.JSONDecodeError as e:
        # Son çare: NaN, Infinity gibi değerleri null yap
        try:
            cleaned = re.sub(r'\bNaN\b', 'null', cleaned)
            cleaned = re.sub(r'\bInfinity\b', 'null', cleaned)
            cleaned = re.sub(r'\b-Infinity\b', 'null', cleaned)
            parsed = json.loads(cleaned)
            print("✅ JSON PARSE BAŞARILI (NaN/Infinity düzeltme sonrası)")
            return parsed, None
        except json.JSONDecodeError:
            pass

        print(f"❌ JSON PARSE BAŞARISIZ: {str(e)}")
        return None, f"JSON parse error: {str(e)}"


def call_groq_vision(api_key: str, model: str, user_prompt: str, image_b64: str) -> str:
    """Groq Vision API çağrısı"""
    client = Groq(api_key=api_key)
    
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": user_prompt
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_b64}"
                        }
                    }
                ]
            }
        ],
        max_tokens=4096
    )
    
    return response.choices[0].message.content or ""


def call_ollama_vision(base_url: str, model: str, user_prompt: str, image_b64: str) -> str:
    """Ollama Vision API çağrısı (local)"""

    # Ollama API endpoint
    url = f"{base_url}/api/chat"

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": user_prompt,
                "images": [image_b64]  # Ollama base64 image'ı direkt alıyor
            }
        ],
        "stream": False,
        "options": {
            "num_predict": 4096
        }
    }

    response = requests.post(url, json=payload, timeout=120)
    response.raise_for_status()

    result = response.json()
    return result.get("message", {}).get("content", "")


def attempt_extraction(
    image_bytes: bytes,
    schema: dict,
    validator,
    api_key: str = "",
    model: str = "",
    max_repairs: int = 2,
    provider: str = "groq",  # "groq" veya "ollama"
    ollama_base_url: str = "http://localhost:11434"
) -> dict:
    """Görselden JSON çıkarımı yap, gerekirse onar

    Args:
        provider: "groq" veya "ollama"
        api_key: Groq API key (sadece groq için gerekli)
        model: Model adı
        ollama_base_url: Ollama base URL (sadece ollama için)
    """

    image_b64 = image_to_base64(image_bytes)
    schema_str = json.dumps(schema, indent=2, ensure_ascii=False)
    
    # Provider'a göre vision fonksiyonunu seç
    def call_vision(prompt: str) -> str:
        if provider == "ollama":
            return call_ollama_vision(ollama_base_url, model, prompt, image_b64)
        else:
            return call_groq_vision(api_key, model, prompt, image_b64)

    print("\n" + "🚀" * 30)
    print("FİŞ TARAMA BAŞLADI")
    print(f"Provider: {provider.upper()} | Model: {model}")
    print("🚀" * 30 + "\n")

    user_prompt = (
        "Bu fiş/fatura görüntüsünü analiz et ve aşağıdaki JSON şemasına uygun veri çıkar:\n\n"
        f"{schema_str}\n\n"
        "ÖNEMLİ TALİMATLAR:\n"
        "1. store.name: Fişin EN ÜSTÜNDEKİ firma/mağaza adını bul\n"
        "2. store.address: Mağaza adresini bul\n"
        "3. store.taxNumber: 'VKN', 'TCKN', 'Vergi No' etiketinin yanındaki 10-11 haneli numarayı bul\n"
        "4. date: Tarihi bul ve YYYY-MM-DD HH:MM formatına çevir\n"
        "5. items: Her ürün satırını oku (name, quantity, unitPrice, total)\n"
        "6. payment.subTotal: Ara toplamı bul\n"
        "7. payment.taxRate: KDV oranını bul (0.08, 0.18 vb.)\n"
        "8. payment.taxAmount: 'KDV', 'TOPKDV' etiketinin yanındaki tutarı bul\n"
        "9. payment.total: 'TOPLAM', 'GENEL TOPLAM' etiketinin yanındaki tutarı bul\n"
        "10. payment.paymentType: Ödeme yöntemini bul (Cash, CreditCard, DebitCard)\n\n"
        "DİKKAT: SADECE JSON döndür, başka hiçbir şey yazma!"
    )
    
    print("📤 İLK İSTEK GÖNDERİLİYOR...")
    raw_output = call_vision(user_prompt)

    data, parse_err = safe_json_parse(raw_output, attempt_num=1)

    # JSON parse hatası varsa, modele düzeltme isteği gönder
    if data is None:
        print("\n" + "⚠️" * 20)
        print("JSON PARSE HATASI - DÜZELTME İSTEĞİ GÖNDERİLİYOR")
        print("⚠️" * 20 + "\n")

        json_repair_prompt = (
            "ÖNCEKİ ÇIKTIN GEÇERLİ JSON DEĞİLDİ!\n\n"
            f"Ürettiğin çıktı:\n{raw_output}\n\n"
            f"Hata: {parse_err}\n\n"
            "LÜTFEN SADECE GEÇERLİ JSON DÖNDÜR!\n"
            "- Açıklama yazma\n"
            "- Markdown kullanma\n"
            "- Sadece { ile başla ve } ile bitir\n\n"
            f"Şema:\n{schema_str}"
        )

        print("📤 JSON DÜZELTME İSTEĞİ GÖNDERİLİYOR...")
        raw_output = call_vision(json_repair_prompt)
        data, parse_err = safe_json_parse(raw_output, attempt_num=2)

        if data is None:
            return {"data": None, "valid": False, "attempts": 2, "error": parse_err}

    # JSON parse başarılı, şimdi schema validation yap
    valid, err = validate_json(data, validator)
    if valid:
        print("\n" + "✅" * 20)
        print("ŞEMA DOĞRULAMA BAŞARILI!")
        print("✅" * 20 + "\n")
        return {"data": data, "valid": True, "attempts": 1, "error": ""}
    
    print("\n" + "⚠️" * 20)
    print("ŞEMA DOĞRULAMA HATASI")
    print(f"Hata: {err}")
    print("⚠️" * 20 + "\n")

    attempts = 1
    last_data = data

    # Schema validation hatası varsa, repair döngüsüne gir
    for repair_num in range(max_repairs):
        attempts += 1
        
        print(f"\n🔄 ONARIM DENEMESİ #{repair_num + 1}")
        print("-" * 40)

        repair_prompt = (
            "ÖNCEKİ JSON ÇIKTIN ŞEMAYA UYGUN DEĞİLDİ!\n\n"
            f"Beklenen Şema:\n{schema_str}\n\n"
            f"Senin ürettiğin JSON:\n{json.dumps(last_data, indent=2, ensure_ascii=False)}\n\n"
            f"HATA: {err}\n\n"
            "LÜTFEN YUKARIDAKI HATAYI DÜZELT VE SADECE DÜZELTİLMİŞ JSON DÖNDÜR!\n"
            "Açıklama yazma, sadece JSON!"
        )
        
        print("📤 ONARIM İSTEĞİ GÖNDERİLİYOR...")
        repaired_output = call_vision(repair_prompt)

        data, parse_err = safe_json_parse(repaired_output, attempt_num=attempts)
        if data is None:
            err = parse_err
            continue
        
        last_data = data
        valid, err = validate_json(data, validator)

        if valid:
            print("\n" + "✅" * 20)
            print(f"ŞEMA DOĞRULAMA BAŞARILI! (Deneme #{attempts})")
            print("✅" * 20 + "\n")
            return {"data": data, "valid": True, "attempts": attempts, "error": ""}
        else:
            print(f"❌ Onarım #{repair_num + 1} başarısız. Hata: {err}")

    print("\n" + "❌" * 20)
    print(f"TÜM DENEMELER BAŞARISIZ ({attempts} deneme)")
    print("❌" * 20 + "\n")

    return {"data": last_data, "valid": False, "attempts": attempts, "error": err}
