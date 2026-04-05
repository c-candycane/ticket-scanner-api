# Render.com'a Deployment Rehberi

## 1. Hazırlık

### GitHub'a Yükle
```bash
cd C:\ZIMBIRTILAR\_pythonBilimselArastirmaYont\ticket_scanner_api
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/KULLANICI_ADIN/ticket-scanner-api.git
git push -u origin main
```

## 2. Render.com Setup

1. **Render.com'a git**: https://render.com
2. **Sign up** yap (GitHub ile giriş yapabilirsin)
3. **Dashboard'da "New +"** butonuna tıkla
4. **"Web Service"** seç
5. **GitHub repository'ni bağla**
6. Repository'den `ticket-scanner-api`'yi seç

## 3. Konfigürasyon

### Otomatik (render.yaml kullanarak)
- Render otomatik olarak `render.yaml` dosyasını algılayacak
- Sadece **Environment Variables** kısmında `GROQ_API_KEY` ekle (eğer Groq kullanacaksan)

### Manuel (render.yaml kullanmadan)
Aşağıdaki ayarları yap:

**Build & Deploy:**
- **Name**: `ticket-scanner-api`
- **Runtime**: `Python 3`
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `gunicorn app:app`

**Environment Variables:**
```
LLM_PROVIDER=ocr
GROQ_API_KEY=your_api_key_here  (opsiyonel - sadece Groq kullanacaksan)
PYTHON_VERSION=3.11.0
```

**Plan:**
- **Free** seçeneğini seç

## 4. Deploy

1. **"Create Web Service"** butonuna tıkla
2. Deploy başlayacak (5-10 dakika sürer)
3. İlk deploy'da EasyOCR modelleri indirilecek (~200MB)
4. Deploy tamamlandığında URL'ini alacaksın: `https://ticket-scanner-api-xxxx.onrender.com`

## 5. Test

```bash
curl https://YOUR-APP-URL.onrender.com/health
```

Veya Postman/Thunder Client ile:
```
POST https://YOUR-APP-URL.onrender.com/scan_ticket
Content-Type: application/json

{
  "files": [
    {
      "filename": "test.jpg",
      "base64": "iVBORw0KGgo...",
      "type": "image/jpeg"
    }
  ]
}
```

## 6. Frontend'i Güncelle

Frontend'deki API URL'ini güncelle:
```typescript
const API_BASE_URL = 'https://YOUR-APP-URL.onrender.com'
```

## ⚠️ Önemli Notlar

### Ücretsiz Plan Kısıtlamaları:
- **15 dakika inaktiviteden sonra uyur**
- İlk istek 30-60 saniye sürebilir (cold start)
- 750 saat/ay kullanım hakkı

### Cold Start Çözümü:
Uygulamayı aktif tutmak için:
1. **UptimeRobot** (https://uptimerobot.com) - ücretsiz
2. Her 10 dakikada bir `/health` endpoint'ine ping at
3. Böylece uygulama hiç uyumaz

### EasyOCR İlk Çalıştırma:
- İlk deploy'da modeller indirilir (~200MB)
- İlk istek 1-2 dakika sürebilir
- Sonraki istekler hızlı olacak

## 🔧 Sorun Giderme

### Logs Görüntüleme:
Render Dashboard → Service → Logs

### Yaygın Hatalar:

**1. Memory Error (EasyOCR)**
```
Solution: Free tier yeterli olmalı, ama olmazsa Railway.app dene
```

**2. Build Failed**
```
Solution: requirements.txt'deki versiyonları kontrol et
```

**3. Application Error**
```
Solution: Logs'u kontrol et, environment variables'ı doğru ayarladığından emin ol
```

## 🚀 Alternatif Platformlar

Eğer Render çalışmazsa:

### Railway.app
```bash
# Railway CLI kur
npm i -g @railway/cli

# Login
railway login

# Deploy
railway init
railway up
```

### Fly.io
```bash
# Fly CLI kur
powershell -Command "iwr https://fly.io/install.ps1 -useb | iex"

# Login
fly auth login

# Deploy
fly launch
fly deploy
```

## 📞 Yardım

Sorun yaşarsan:
1. Render logs'unu kontrol et
2. GitHub Issues'a bak
3. Render Discord'una katıl
