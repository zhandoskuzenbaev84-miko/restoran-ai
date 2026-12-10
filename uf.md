Loyihani Vercel serverless muhitiga moslab, `sqlite3.OperationalError: attempt to write a readonly database` xatosini tuzat.

Xato manzili va sababi:
- `app/main.py` (204-qator `app = create_app()`, 33-qator `db = RestaurantDB(db_path or settings.resolved_db_path)`)
- `app/database.py` (749-qator `__init__`, 838-qator `_seed_if_empty`)
- Vercel'da loyiha papkasi faqat o'qish uchun (read-only), faqat `/tmp` papkasiga yozish mumkin.

Bajarilishi kerak bo'lgan ishlar:
1. `settings.resolved_db_path` hisoblanadigan joyni hamda `app/database.py` faylini ko'rib chiq.
2. Agar muhit Vercel bo'lsa (`os.getenv("VERCEL")`), SQLite baza yo'lini `/tmp/` papkasiga yo'naltir (masalan, `/tmp/restoran.db` yoki mavjud `.db` fayl nomi bilan `/tmp/<filename>`).
3. Agar repoda boshlang'ich tayyor `.db` fayl mavjud bo'lsa va `/tmp` ichida hali nusxasi bo'lmasa, ulanishdan oldin uni `/tmp` papkasiga nusxalab ol (`shutil.copy2`), aks holda `/tmp` ichida yangi baza yaratilib `_seed_if_empty()` xatosiz ishlashini ta'minla.
4. Lokal kompyuterda ishlash tartibi (`VERCEL` env bo'lmaganda) avvalgidek o'zgarishsiz qolsin.
5. O'zgartirilgan fayllarni ko'rsat va lokal import/test orqali `create_app()` xatosiz ishlashini tekshir.