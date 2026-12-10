# Choyxona AI — Restoran Ovozli AI-Ofitsiant (MVP)

Mijozlar bilan xuddi Yandex Alisa kabi ovozda va matnda muloqot qiluvchi, menyudagi barcha taomlar haqida ma'lumot (narx, tarkib, allergen, tayyorlanish vaqti) beruvchi hamda buyurtma olib oshxonaga yuboruvchi AI tizimi.

## Imkoniyatlar
- **Ovozli muloqot:** Brauzer orqali ovozni tanish (`Web Speech API`: `uz-UZ`, `ru-RU`, `en-US`) va tabiiy MP3 ovozda javob berish (`edge-tts`).
- **Aqlli AI-Ofitsiant:** `Gemini` yoki `OpenAI` Function Calling orqali ishlaydi; API kalit kiritilmaganda ham **o'rnatilgan lokal dvigatel (`local`)** orqali to'liq ishlayveradi.
- **Jonli Menyu va Savatcha:** 19 ta milliy va zamonaviy taom, narxlar, tarkib, allergenlar va mos qo'shimchalar (upsell).
- **Oshxona Paneli (`/kitchen`):** Kelib tushgan buyurtmalar holatini boshqarish (`Yangi` → `Tayyorlanmoqda` → `Tayyor` → `Topshirildi`) va **Stop-list**ni real vaqtda yangilash.

## Ishga tushirish

1. Ixtiyoriy ravishda `.env.example` faylidan `.env` yarating va `GEMINI_API_KEY` yoki `OPENAI_API_KEY` kiriting (kalitsiz ham ishlaydi):
   ```powershell
   Copy-Item .env.example .env
   ```

2. Serverni ishga tushiring:
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```

3. Brauzerda oching:
   - **Mijoz plansheti / AI-ofitsiant:** `http://127.0.0.1:8000`
   - **Oshxona paneli (KDS) va Stop-list:** `http://127.0.0.1:8000/kitchen`

## Testlarni ishga tushirish
```powershell
python -m unittest discover -s tests -v
```
