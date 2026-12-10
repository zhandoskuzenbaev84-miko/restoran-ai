# Restoran AI-Ofitsiant — Texnik Arxitektura va Stek

## 1. Loyiha uchun qabul qilingan asosiy qarorlar (7 ta savol bo'yicha)

| № | Bo'lim | Tanlangan optimal variant | Asos |
| :-: | :--- | :--- | :--- |
| **1** | **Til va nutq** | O'zbek (asosiy), Rus va Ingliz tillari (`uz-UZ`, `ru-RU`, `en-US`) | O'zbekistondagi restoran mijozlarining barchasiga moslashuvchan xizmat ko'rsatish uchun. |
| **2** | **Qurilma formati** | Stoldagi planshet / Kiosk (Web ilova) | Ovozli muloqot bilan birga menyu rasmlari, narxlar va savatchani ekranda ko'rsatish xatoliklarni kamaytiradi. |
| **3** | **Zal muhiti** | O'rtacha shovqin: **Tugma bosib gapirish + Web Speech / STT** va ekranda tasdiqlash | Musiqa va qo'shni stollar shovqinidan kelib chiqadigan noto'g'ri buyurtmalarni oldini oladi. |
| **4** | **POS integratsiyasi** | Modulli **Adapter arxitekturasi** (MVP da o'rnatilgan Oshxona Paneli + keyin `iiko`/`Poster` API) | Hozirning o'zida mustaqil ishlashi, kelajakda esa mavjud kassa tizimiga oson ulanishi uchun. |
| **5** | **Tasdiqlash tartibi** | **Ikki bosqichli tasdiqlash:** AI og'zaki umumlashtiradi + mijoz ekranda yoki ovoz bilan tasdiqlaydi | Oshxonaga xato buyurtma ketmasligi va moliyaviy yo'qotishlarni nolga tushirish uchun. |
| **6** | **Menyu hajmi** | 30–150 ta taom uchun **SQLite/PostgreSQL + real-time Stop-list** | Tugagan taomlarni oshxonadan bir bosishda o'chirish va AI ga darhol bildirish uchun. |
| **7** | **Byudjet va Tezlik** | **Gibrid zanjir:** Web Speech/Whisper (STT) + Gemini/OpenAI Function Calling + Edge-TTS (`uz-UZ-MadinaNeural`) | Realtime API ga nisbatan 5–10 baravar arzon, o'zbekcha talaffuzi tabiiy va API kalitsiz ham lokal rejimda ishlay oladi. |

---

## 2. Tizim Arxitekturasi

```mermaid
flowchart LR
    U["Mijoz (Ovoz / Matn)"] --> UI["Planshet / Kiosk UI (HTML/JS + Web Speech STT)"]
    UI -->|"HTTP POST /api/chat"| API["FastAPI Backend"]
    API --> AI["AI-Ofitsiant Dvigateli (Gemini / OpenAI / Local Fallback)"]
    AI <-->|"Function Calling (Qidiruv, Narx, Savatcha, Buyurtma)"| DB[("SQLite / PostgreSQL (Menyu, Stop-list, Buyurtmalar)")]
    AI -->|"Javob matni"| TTS["Edge-TTS (uz-UZ-MadinaNeural / ru-RU)"]
    TTS -->|"MP3 Audio"| UI
    DB -->|"Jonli buyurtmalar"| KDS["Oshxona Paneli (/kitchen) & POS Adapter"]
```

---

## 3. Texnologiyalar Steki

| Qatlam | Texnologiya | Vazifasi |
| :--- | :--- | :--- |
| **Backend API** | Python 3.14 + **FastAPI** + Uvicorn | Tezkor REST API, sessiyalar va oshxona buyurtmalarini boshqarish |
| **AI Mantiq (LLM)** | **Google Gemini** (`google-genai`) / **OpenAI** (`openai`) + **Local NLP Fallback** | Muloqot olib borish, taom tavsiya qilish va Function Calling orqali bazani boshqarish |
| **Ovozni tanish (STT)** | Brauzer **Web Speech API** (`uz-UZ`, `ru-RU`, `en-US`) | Nolinchi xarajat bilan real vaqtda ovozni matnga aylantirish |
| **Ovozda gapirish (TTS)** | **Microsoft Edge TTS (`edge-tts`)** + Brauzer SpeechSynthesis fallback | Tabiiy o'zbek (`uz-UZ-MadinaNeural`), rus va ingliz ovozida javob berish |
| **Ma'lumotlar bazasi** | **SQLite** (MVP) → PostgreSQL (Production) | Menyu, tarkib, allergenlar, stop-list, buyurtmalar va muloqot tarixi |
| **Frontend UI** | **HTML5 / CSS3 / Vanilla JS** | Stoldagi planshet/kiosk interfeysi va Oshxona (KDS) boshqaruv paneli |
| **Testlash** | Python `unittest` + `FastAPI TestClient` | API, buyurtma oqimi, stop-list va AI vositalarini avtomatik tekshirish |
