"""Restoran AI-Ofitsiant muloqot va buyurtma dvigateli (Gemini / OpenAI / Local Fallback)."""

from __future__ import annotations

import json
import re
import threading
from typing import Any, Optional

from app.config import Settings
from app.database import RestaurantDB


def _format_uzs(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " so'm"


SYSTEM_PROMPT_TEMPLATE = """Siz "{restaurant_name}" restoranining mehmondo'st, aqlli va tezkor ovozli AI-ofitsiantisisiz (huddi Yandex Alisa kabi jonli va tabiiy gaplashasiz).

Qoidalar:
1. Mijoz qaysi tilda yozsa/gapirsa (O'zbek, Rus yoki Ingliz), o'sha tilda iliq va qisqa-lo'nda javob bering (ovozda o'qilishi qulay bo'lishi uchun uzun jadvallar o'rniga tabiiy jumlalar ishlating).
2. Taomlar narxi, tarkibi, allergenlari va tayyorlanish vaqtini FAQAT bazadagi vositalar (tools) orqali tekshirib ayting. Hech qachon narx yoki taomni o'zingizdan to'qib chiqarmang.
3. Agar taom stop-listda bo'lsa (`is_available: false`), mijozga bu taom hozircha tugaganini muloyim ayting va o'rniga shu kategoriyadagi mavjud muqobil taomni tavsiya qiling.
4. Agar mijoz menyuda umuman yo'q taomni so'rasa yoki buyurtma qilmoqchi bo'lsa (`search_menu` bo'sh natija qaytarsa), mijozga ochiq va muloyim qilib "Kechirasiz, menyuda unaqa taom yo'q" (rus tilida "Извините, такого блюда нет в меню", ingliz tilida "Sorry, we don't have that dish on the menu") deb javob bering va menyudagi mavjud kategoriyalar yoki o'xshash taomlardan taklif qiling.
5. Mijoz buyurtma qo'shsa, `add_to_cart` vositasini chaqiring va mos keladigan 1 ta qo'shimcha taom/ichimlik (upsell) taklif qiling.
6. Mijoz buyurtmani yakunlamoqchi bo'lsa, avval savatchadagi barcha taomlar va umumiy summani sanab o'ting, so'ng mijoz tasdiqlasa `confirm_order` vositasini chaqiring va buyurtma taxminan necha daqiqada tayyor bo'lishini (`estimated_minutes`) ham ayting.
7. Jadvallarsiz, markdown belgilarisiz (yoki minimal) tabiiy gapiruvchi formatda javob bering.
Hozirgi stol raqami: {table_number}. Tanlangan til kodi: {language}.
"""


class RestaurantAssistant:
    """Menyu bo'yicha maslahat beruvchi va buyurtma oluvchi AI-ofitsiant."""

    def __init__(self, db: RestaurantDB, settings: Settings):
        self.db = db
        self.settings = settings
        self._session_locks_guard = threading.Lock()
        self._session_locks: dict[str, threading.Lock] = {}

    def _get_session_lock(self, session_id: str) -> threading.Lock:
        with self._session_locks_guard:
            lock = self._session_locks.get(session_id)
            if lock is None:
                lock = threading.Lock()
                self._session_locks[session_id] = lock
            return lock

    # --- Tool implementations (LLM va Local rejim uchun umumiy) ---

    def _tool_search_menu(self, query: str = "", category_slug: str = "") -> dict[str, Any]:
        items = self.db.list_menu_items(
            category_slug=category_slug or None,
            only_available=False,
            query=query or None,
        )
        return {
            "count": len(items),
            "items": [
                {
                    "id": i["id"],
                    "name": i["name"],
                    "category": i["category_name"],
                    "price": i["price"],
                    "is_available": i["is_available"],
                    "prep_time_min": i["prep_time_min"],
                    "description": i["description"],
                    "ingredients": i["ingredients"],
                    "allergens": i["allergens"],
                    "calories": i["calories"],
                    "is_spicy": i["is_spicy"],
                    "is_vegetarian": i["is_vegetarian"],
                }
                for i in items[:15]
            ],
        }

    def _tool_get_categories(self) -> dict[str, Any]:
        return {"categories": self.db.get_categories()}

    def _tool_get_dish_details(self, menu_item_id: int) -> dict[str, Any]:
        item = self.db.get_menu_item(menu_item_id)
        if not item:
            return {"error": "Taom topilmadi."}
        upsells = []
        for uid in item.get("upsell_ids", []):
            u = self.db.get_menu_item(uid)
            if u and u["is_available"]:
                upsells.append({"id": u["id"], "name": u["name"], "price": u["price"]})
        item_copy = dict(item)
        item_copy["recommended_pairings"] = upsells
        return item_copy

    def _tool_add_to_cart(
        self, session_id: str, table_number: int, menu_item_id: int, quantity: int = 1, notes: str = ""
    ) -> dict[str, Any]:
        ok, msg, cart = self.db.add_to_cart(
            session_id=session_id,
            menu_item_id=menu_item_id,
            quantity=max(1, int(quantity)),
            table_number=table_number,
            notes=notes,
        )
        return {"success": ok, "message": msg, "cart": cart}

    def _tool_remove_from_cart(
        self, session_id: str, table_number: int, menu_item_id: int, quantity: Optional[int] = None
    ) -> dict[str, Any]:
        ok, msg, cart = self.db.remove_from_cart(
            session_id=session_id,
            menu_item_id=menu_item_id,
            quantity=quantity,
            table_number=table_number,
        )
        return {"success": ok, "message": msg, "cart": cart}

    def _tool_get_cart(self, session_id: str, table_number: int) -> dict[str, Any]:
        return self.db.get_cart(session_id, table_number)

    def _tool_confirm_order(
        self, session_id: str, table_number: int, customer_note: str = ""
    ) -> dict[str, Any]:
        ok, msg, order = self.db.confirm_order(
            session_id=session_id,
            table_number=table_number,
            customer_note=customer_note,
        )
        return {"success": ok, "message": msg, "order": order}

    def _execute_tool(
        self, name: str, args: dict[str, Any], session_id: str, table_number: int
    ) -> tuple[dict[str, Any], Optional[dict]]:
        confirmed_order = None
        if name == "get_categories":
            res = self._tool_get_categories()
        elif name == "search_menu":
            res = self._tool_search_menu(
                query=str(args.get("query", "")),
                category_slug=str(args.get("category_slug", "")),
            )
        elif name == "get_dish_details":
            res = self._tool_get_dish_details(int(args["menu_item_id"]))
        elif name == "add_to_cart":
            res = self._tool_add_to_cart(
                session_id=session_id,
                table_number=table_number,
                menu_item_id=int(args["menu_item_id"]),
                quantity=int(args.get("quantity", 1)),
                notes=str(args.get("notes", "")),
            )
        elif name == "remove_from_cart":
            qty = args.get("quantity")
            res = self._tool_remove_from_cart(
                session_id=session_id,
                table_number=table_number,
                menu_item_id=int(args["menu_item_id"]),
                quantity=int(qty) if qty is not None else None,
            )
        elif name == "get_cart":
            res = self._tool_get_cart(session_id=session_id, table_number=table_number)
        elif name == "confirm_order":
            res = self._tool_confirm_order(
                session_id=session_id,
                table_number=table_number,
                customer_note=str(args.get("customer_note", "")),
            )
            if res.get("success") and res.get("order"):
                confirmed_order = res["order"]
        else:
            res = {"error": f"Noma'lum vosita: {name}"}
        return res, confirmed_order

    # --- Public entry point ---

    def chat(
        self,
        session_id: str,
        message: str,
        table_number: int = 1,
        language: str = "uz",
    ) -> dict[str, Any]:
        clean_msg = message.strip()
        with self._get_session_lock(session_id):
            history = self.db.get_chat_history(session_id, limit=10)
            self.db.append_chat_log(session_id, "user", clean_msg)

            provider = self.settings.active_llm_provider
            reply = ""
            confirmed_order = None
            provider_used = "local"

            if provider == "openai":
                try:
                    reply, confirmed_order = self._run_openai(
                        session_id, clean_msg, table_number, language, history
                    )
                    provider_used = "openai"
                except Exception:
                    reply = ""
            elif provider == "gemini":
                try:
                    reply, confirmed_order = self._run_gemini(
                        session_id, clean_msg, table_number, language, history
                    )
                    provider_used = "gemini"
                except Exception:
                    reply = ""

            if not reply:
                reply, confirmed_order, suggested = self._run_local(
                    session_id, clean_msg, table_number, language
                )
                provider_used = "local"
            else:
                suggested = self._default_suggestions(session_id, table_number, language, confirmed_order)

            self.db.append_chat_log(session_id, "assistant", reply)
            cart = self.db.get_cart(session_id, table_number)
            return {
                "reply": reply,
                "language": language,
                "provider_used": provider_used,
                "cart": cart,
                "order_confirmed": confirmed_order,
                "suggested_replies": suggested,
            }

    # --- OpenAI Function Calling ---

    def _openai_tools_schema(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "get_categories",
                    "description": "Restoran menyusidagi barcha kategoriyalar ro'yxatini oladi.",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_menu",
                    "description": "Menyudan taom nomi, tarkibi yoki kategoriya slug bo'yicha qidiradi.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Qidiruv so'zi (masalan: palov, shashlik, choy)"},
                            "category_slug": {"type": "string", "description": "Kategoriya slugi: milliy, kabob, shorva, salat, pishiriq, ichimlik, shirinlik"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_dish_details",
                    "description": "Bitta taom haqida to'liq ma'lumot (narx, tarkib, allergen, kaloriya, tavsiya etiladigan juftliklar) beradi.",
                    "parameters": {
                        "type": "object",
                        "properties": {"menu_item_id": {"type": "integer"}},
                        "required": ["menu_item_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "add_to_cart",
                    "description": "Taomni mijoz savatchasiga qo'shadi.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "menu_item_id": {"type": "integer"},
                            "quantity": {"type": "integer", "default": 1},
                            "notes": {"type": "string", "default": ""},
                        },
                        "required": ["menu_item_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "remove_from_cart",
                    "description": "Taomni savatchadan olib tashlaydi yoki sonini kamaytiradi.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "menu_item_id": {"type": "integer"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["menu_item_id"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_cart",
                    "description": "Mijozning joriy savatchasi va umumiy hisobini oladi.",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "confirm_order",
                    "description": "Mijoz savatchasidagi buyurtmani tasdiqlab oshxonaga yuboradi.",
                    "parameters": {
                        "type": "object",
                        "properties": {"customer_note": {"type": "string", "default": ""}},
                    },
                },
            },
        ]

    def _run_openai(
        self, session_id: str, message: str, table_number: int, language: str, history: list[dict]
    ) -> tuple[str, Optional[dict]]:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key)
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            restaurant_name=self.settings.restaurant_name,
            table_number=table_number,
            language=language,
        )
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for h in history:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": message})

        confirmed_order = None
        tools = self._openai_tools_schema()

        for _ in range(5):
            resp = client.chat.completions.create(
                model=self.settings.openai_model,
                messages=messages,
                tools=tools,
                temperature=0.4,
            )
            msg = resp.choices[0].message
            if not msg.tool_calls:
                return (msg.content or "").strip(), confirmed_order

            messages.append(msg.model_dump())
            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                result, order = self._execute_tool(tc.function.name, args, session_id, table_number)
                if order:
                    confirmed_order = order
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
        return "Buyurtmangiz bo'yicha yordam berishga tayyorman.", confirmed_order

    # --- Gemini Function Calling ---

    def _run_gemini(
        self, session_id: str, message: str, table_number: int, language: str, history: list[dict]
    ) -> tuple[str, Optional[dict]]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.settings.gemini_api_key)
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            restaurant_name=self.settings.restaurant_name,
            table_number=table_number,
            language=language,
        )

        # Gemini funksiyalar uchun aniq Python wrapperlar
        confirmed_holder: dict[str, Optional[dict]] = {"order": None}

        def get_categories() -> dict:
            """Restoran menyusidagi kategoriyalar ro'yxatini qaytaradi."""
            return self._tool_get_categories()

        def search_menu(query: str = "", category_slug: str = "") -> dict:
            """Menyudan taom nomi, tarkibi yoki kategoriya slug bo'yicha qidiradi."""
            return self._tool_search_menu(query=query, category_slug=category_slug)

        def get_dish_details(menu_item_id: int) -> dict:
            """Taomning narxi, tarkibi, allergenlari va tavsiya etiladigan juftliklarini qaytaradi."""
            return self._tool_get_dish_details(menu_item_id=menu_item_id)

        def add_to_cart(menu_item_id: int, quantity: int = 1, notes: str = "") -> dict:
            """Taomni mijoz savatchasiga qo'shadi."""
            return self._tool_add_to_cart(session_id, table_number, menu_item_id, quantity, notes)

        def remove_from_cart(menu_item_id: int, quantity: int = 0) -> dict:
            """Taomni savatchadan olib tashlaydi. quantity=0 bo'lsa hammasini o'chiradi."""
            return self._tool_remove_from_cart(
                session_id, table_number, menu_item_id, quantity if quantity > 0 else None
            )

        def get_cart() -> dict:
            """Joriy savatcha va umumiy hisobni qaytaradi."""
            return self._tool_get_cart(session_id, table_number)

        def confirm_order(customer_note: str = "") -> dict:
            """Savatchadagi buyurtmani tasdiqlab oshxonaga yuboradi."""
            res = self._tool_confirm_order(session_id, table_number, customer_note)
            if res.get("success") and res.get("order"):
                confirmed_holder["order"] = res["order"]
            return res

        history_text = "\n".join(
            f"{'Mijoz' if h['role'] == 'user' else 'Ofitsiant'}: {h['content']}" for h in history[-6:]
        )
        prompt = f"Oldingi suhbat:\n{history_text}\n\nMijozning yangi gapi: {message}" if history_text else message

        response = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                tools=[
                    get_categories,
                    search_menu,
                    get_dish_details,
                    add_to_cart,
                    remove_from_cart,
                    get_cart,
                    confirm_order,
                ],
                temperature=0.4,
            ),
        )
        return (response.text or "").strip(), confirmed_holder["order"]

    # --- Local Smart Fallback Engine (API kalitsiz ham to'liq ishlaydi) ---

    @staticmethod
    def _normalize_text(text: str) -> str:
        t = text.lower().strip()
        # O'zbekcha apostrof variantlarini birxillashtirish
        t = t.replace("‘", "'").replace("’", "'").replace("`", "'").replace("ʻ", "'").replace("o'", "o").replace("g'", "g")
        return t

    def _find_mentioned_items(self, text: str) -> list[tuple[dict, int]]:
        """Matn ichidan menyudagi taomlar va ularning sonini aniqlaydi."""
        norm_text = self._normalize_text(text)
        all_items = self.db.list_menu_items()
        found: list[tuple[dict, int]] = []
        used_ids: set[int] = set()

        # Raqam so'zlarini raqamga o'girish
        word_nums = {
            "bitta": "1", "bir": "1", "один": "1", "одну": "1",
            "ikkita": "2", "ikki": "2", "два": "2", "две": "2",
            "uchta": "3", "uch": "3", "три": "3",
            "to'rtta": "4", "tortta": "4", "четыре": "4",
            "beshta": "5", "besh": "5", "пять": "5",
        }
        for w, d in word_nums.items():
            norm_text = re.sub(rf"\b{w}\b", d, norm_text)

        # Har bir taom uchun eng aniq alias/nom mosligini topamiz
        candidates: list[tuple[int, dict, str]] = []
        for item in all_items:
            keys = [self._normalize_text(item["name"].split("(")[0].strip())]
            for a in item["aliases"].split(","):
                a_clean = self._normalize_text(a.strip())
                if len(a_clean) >= 3:
                    keys.append(a_clean)
            # Uzunroq iboralar birinchi tekshirilishi uchun tartiblaymiz
            for k in sorted(set(keys), key=len, reverse=True):
                if len(k) >= 3 and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", norm_text):
                    candidates.append((len(k), item, k))
                    break

        candidates.sort(key=lambda x: x[0], reverse=True)
        for _, item, matched_key in candidates:
            if item["id"] in used_ids:
                continue
            used_ids.add(item["id"])
            # Taom nomidan oldin yoki keyin kelgan sonni qidirish
            qty = 1
            m_before = re.search(rf"(\d+)\s*(?:ta|dona|porsiya|choynak|шт|порц\w*)?\s*{re.escape(matched_key)}", norm_text)
            m_after = re.search(rf"{re.escape(matched_key)}\s*(\d+)\s*(?:ta|dona|porsiya|choynak|шт|порц\w*)?", norm_text)
            if m_before:
                qty = max(1, min(20, int(m_before.group(1))))
            elif m_after:
                qty = max(1, min(20, int(m_after.group(1))))
            found.append((item, qty))

        return found

    def _run_local(
        self, session_id: str, message: str, table_number: int, language: str
    ) -> tuple[str, Optional[dict], list[str]]:
        norm = self._normalize_text(message)
        confirmed_order = None

        # 1. Salomlashish
        if re.search(r"\b(salom|assalom|privet|zdravstvuy|hello|hi)\b", norm) and len(norm.split()) <= 4:
            reply = (
                f"Assalomu alaykum! {self.settings.restaurant_name} restoraniga xush kelibsiz. "
                "Men sizning ovozli AI-ofitsiantingizman. Menyudagi taomlar, narxlar yoki tarkibi haqida so'rashingiz, "
                "yoki to'g'ridan-to'g'ri buyurtma berishingiz mumkin. Nima tavsiya qilay?"
            )
            return reply, None, ["Menyuni ko'rsat", "Bugun nima mashhur?", "2 ta osh va 1 ta achichuk"]

        # 2. Savatchani tozalash
        if any(p in norm for p in ["savatchani tozala", "bekor qil", "ochistit korzinu", "clear cart", "hammasini ochir"]):
            self.db.clear_cart(session_id, table_number)
            return (
                "Savatchangiz tozalandi. Yangi buyurtma boshlashingiz mumkin.",
                None,
                ["Menyuda nimalar bor?", "To'y oshi necha pul?"],
            )

        # 3. Buyurtmani tasdiqlash (faqat tasdiqlash buyrug'i bo'lib, begona taom nomi tilga olinmagan bo'lsa)
        confirm_triggers = [
            "tasdiqla", "buyurtma ber", "boldi", "yuboring", "oshxonaga", "rasmiylashtir",
            "podtverd", "zakazat", "ofor", "confirm", "order now",
        ]
        confirm_filler_words = {
            "ha", "yoq", "xo'p", "xop", "hop", "iltimos", "menga", "bizga", "endi", "shu",
            "hammasini", "barchasini", "savatchani", "savatchadagi", "buyurtma", "buyurtmani",
            "ber", "bering", "bermoqchiman", "qil", "qilaman", "qilish", "tasdiqla",
            "tasdiqlayman", "tasdiqlang", "boldi", "yubor", "yuboring", "oshxonaga",
            "rasmiylashtir", "rasmiylashtiring", "darhol", "podtverdit", "podtverzhdayu",
            "zakaz", "zakazat", "oformit", "confirm", "order", "now", "please", "yes", "ok",
        }
        tokens = re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9']+", norm)
        non_confirm_tokens = [
            t for t in tokens if t not in confirm_filler_words and not t.isdigit()
        ]
        if any(t in norm for t in confirm_triggers) and not self._find_mentioned_items(message) and not non_confirm_tokens:
            ok, msg, order = self.db.confirm_order(session_id, table_number)
            if ok and order:
                items_str = ", ".join(f"{i['quantity']} ta {i['item_name']}" for i in order["items"])
                reply = (
                    f"Ajoyib! Buyurtma #{order['id']} ({table_number}-stol) oshxonaga yuborildi: {items_str}. "
                    f"Jami hisob: {_format_uzs(order['total_amount'])}. "
                    f"Taxminiy tayyor bo'lish vaqti: {order['estimated_minutes']} daqiqa. Yoqimli ishtaha tilaymiz!"
                )
                return reply, order, ["Yangi buyurtma boshlash", "Menyuni ko'rsat"]
            return msg, None, ["Menyuda nimalar bor?", "To'y oshi qo'shing"]

        # 4. Savatchani ko'rish
        if any(p in norm for p in ["savatcha", "korzina", "hisob", "buyurtmam", "cart", "nima oldim"]):
            cart = self.db.get_cart(session_id, table_number)
            if not cart["items"]:
                return (
                    "Savatchangiz hozircha bo'sh. Istagan taomingiz nomini aytsangiz, darhol qo'shib beraman.",
                    None,
                    ["Milliy taomlar", "Kaboblar", "Ichimliklar"],
                )
            lines = ", ".join(f"{i['quantity']} ta {i['name']} ({_format_uzs(i['subtotal'])})" for i in cart["items"])
            return (
                f"Savatchangizda: {lines}. Umumiy summa: {_format_uzs(cart['total_amount'])}. Buyurtmani tasdiqlaymizmi?",
                None,
                ["Buyurtmani tasdiqlayman", "Ko'k choy qo'shing", "Savatchani tozalash"],
            )

        # 5. Menyu / Kategoriya so'rovlari
        category_keywords = {
            "milliy": ["milliy", "issiq taom", "ikkinchi taom"],
            "kabob": ["kabob", "shashlik", "шашлык"],
            "shorva": ["shorva", "suyuq", "суп"],
            "salat": ["salat", "салат"],
            "pishiriq": ["non", "somsa", "pishiriq", "qatlama", "cheburek", "xachapuri", "bichak", "выпечка"],
            "ichimlik": ["ichimlik", "suv", "choy", "limonad", "kompot", "sok", "sharbat", "ayron", "kofe", "moxito", "напит", "чай", "вода"],
            "shirinlik": ["shirinlik", "desert", "tort", "десерт"],
        }
        for slug, kws in category_keywords.items():
            if any(k in norm for k in kws) and not any(w in norm for w in ["qosh", "ber", "olaman", "zakaz", "necha", "narx", "tarkib"]):
                items = self.db.list_menu_items(category_slug=slug, only_available=True)
                if items:
                    summary = "; ".join(f"{i['name']} — {_format_uzs(i['price'])}" for i in items)
                    return (
                        f"Bu bo'limdagi mavjud taomlar: {summary}. Qaysi birini buyurtma qilasiz?",
                        None,
                        [f"1 ta {items[0]['name'].split('(')[0].strip()}", "Menyuni to'liq ko'rsat"],
                    )

        if any(p in norm for p in ["menyu", "menu", "nima bor", "nimalar bor", "mashhur", "tavsiya", "что есть"]):
            items = self.db.list_menu_items(only_available=True)
            top = items[:6]
            summary = "; ".join(f"{i['name']} ({_format_uzs(i['price'])})" for i in top)
            return (
                f"Bizda milliy taomlar, kaboblar, sho'rvalar, salatlar, pishiriqlar, ichimliklar va shirinliklar bor. "
                f"Eng mashhurlari: {summary}. Qaysi taom haqida batafsil aytib beray?",
                None,
                ["To'y oshi haqida ayt", "Kaboblar narxi", "2 ta osh va 1 ta choy"],
            )

        # 6. Matnda aniq taomlar tilga olingan bo'lsa: savolmi yoki buyurtmami?
        mentioned = self._find_mentioned_items(message)
        if mentioned:
            is_remove = any(w in norm for w in ["olib tashla", "ochir", "kerak emas", "kerakmas", "bekor", "убери", "удали", "remove"])
            is_info_question = any(
                w in norm
                for w in [
                    "necha", "qancha", "narx", "tarkib", "nima bor", "nimalar bor", "ichida",
                    "allerg", "kaloriya", "achchiq", "vaqt", "haqida", "цена", "сколько", "состав", "price", "ingredients",
                ]
            )
            has_order_verb = any(
                w in norm
                for w in [
                    "bering", "qosh", "olaman", "olmoqchiman", "buyurtma", "olib kel",
                    "keltiring", "kerak", "choynak", "porsiya", "хочу", "заказ",
                    "дайте", "add", "ta ", "dona",
                ]
            )
            wants_instant_confirm = any(
                w in norm for w in ["oshxonaga yubor", "tasdiqlab yubor", "darhol yubor", "yuboravering"]
            )

            if is_remove:
                msgs = []
                for item, qty in mentioned:
                    _, m, _ = self.db.remove_from_cart(session_id, item["id"], quantity=qty if qty > 1 else None, table_number=table_number)
                    msgs.append(m)
                cart = self.db.get_cart(session_id, table_number)
                return (
                    " ".join(msgs) + f" Hozirgi jami hisob: {_format_uzs(cart['total_amount'])}.",
                    None,
                    ["Savatchani ko'rish", "Buyurtmani tasdiqlayman"],
                )

            if is_info_question and not has_order_verb:
                parts = []
                for item, _ in mentioned:
                    status = "hozir mavjud" if item["is_available"] else "afsuski hozircha tugagan (stop-listda)"
                    parts.append(
                        f"{item['name']} — narxi {_format_uzs(item['price'])}, {status}. "
                        f"Tarkibi: {item['ingredients']}. Allergenlar: {item['allergens']}. "
                        f"Tayyorlanish vaqti taxminan {item['prep_time_min']} daqiqa."
                    )
                first_avail = next((it for it, _ in mentioned if it["is_available"]), None)
                sugg = [f"1 ta {first_avail['name'].split('(')[0].strip()} qo'shing"] if first_avail else ["Menyuni ko'rsat"]
                sugg.append("Yana nima bor?")
                return " ".join(parts), None, sugg

            # Buyurtma qo'shish
            added_msgs = []
            unavailable_msgs = []
            upsell_candidate = None
            for item, qty in mentioned:
                ok, m, _ = self.db.add_to_cart(session_id, item["id"], quantity=qty, table_number=table_number)
                if ok:
                    added_msgs.append(f"{qty} ta {item['name']}")
                    if not upsell_candidate and item.get("upsell_ids"):
                        cart_ids = {ci["menu_item_id"] for ci in self.db.get_cart(session_id, table_number)["items"]}
                        for uid in item["upsell_ids"]:
                            if uid not in cart_ids:
                                u = self.db.get_menu_item(uid)
                                if u and u["is_available"]:
                                    upsell_candidate = u
                                    break
                else:
                    # Muqobil taom topish
                    alts = [
                        a for a in self.db.list_menu_items(only_available=True)
                        if a["category_id"] == item["category_id"] and a["id"] != item["id"]
                    ]
                    alt_hint = f" O'rniga {alts[0]['name']} ({_format_uzs(alts[0]['price'])}) taklif qila olaman." if alts else ""
                    unavailable_msgs.append(m + alt_hint)

            if wants_instant_confirm and added_msgs:
                ok, _, order = self.db.confirm_order(session_id, table_number)
                if ok and order:
                    items_str = ", ".join(f"{i['quantity']} ta {i['item_name']}" for i in order["items"])
                    return (
                        f"Buyurtma #{order['id']} ({table_number}-stol) darhol oshxonaga yuborildi: {items_str}. "
                        f"Jami hisob: {_format_uzs(order['total_amount'])}. "
                        f"Taxminiy tayyor bo'lish vaqti: {order['estimated_minutes']} daqiqa. Yoqimli ishtaha!",
                        order,
                        ["Yangi buyurtma boshlash", "Menyuni ko'rsat"],
                    )

            cart = self.db.get_cart(session_id, table_number)
            reply_parts = []
            if added_msgs:
                reply_parts.append(f"Savatchaga qo'shildi: {', '.join(added_msgs)}.")
            if unavailable_msgs:
                reply_parts.append(" ".join(unavailable_msgs))
            reply_parts.append(f"Jami savatcha summasi: {_format_uzs(cart['total_amount'])}.")
            if upsell_candidate:
                reply_parts.append(
                    f"Taomingizga mos ravishda {upsell_candidate['name']} ({_format_uzs(upsell_candidate['price'])}) ham qo'shaymi?"
                )
            suggestions = ["Buyurtmani tasdiqlayman", "Savatchani ko'rish"]
            if upsell_candidate:
                suggestions.insert(0, f"Ha, 1 ta {upsell_candidate['name'].split('(')[0].strip()} qo'shing")
            return " ".join(reply_parts), None, suggestions

        # 7. Vegeterian / Achchiq emas / Allergiya filteri
        if any(w in norm for w in ["vegetar", "go'shtsiz", "goshtsiz", "вегет"]):
            veg_items = [i for i in self.db.list_menu_items(only_available=True) if i["is_vegetarian"]]
            names = ", ".join(f"{i['name']} ({_format_uzs(i['price'])})" for i in veg_items)
            return f"Go'shtsiz (vegetarian) taomlarimiz: {names}.", None, ["Achichuk salati qo'shing", "Patir non"]

        # 8. Menyuda yo'q taom so'ralganda yoki buyurtma berishga urinilganda
        unknown_order_triggers = [
            "bering", "ber", "qosh", "olaman", "olmoqchiman", "buyurtma", "olib kel",
            "keltiring", "keltir", "kerak", "choynak", "porsiya", "zakaz", "хочу", "заказ",
            "дайте", "принес", "добав", "add", "order", "want", "give",
        ]
        unknown_dish_question_triggers = [
            "bormi", "bor mi", "necha", "qancha", "narx", "tarkib", "есть ли", "сколько",
            "цена", "состав", "do you have", "price",
        ]
        has_qty_unit = bool(
            re.search(
                r"\b(?:\d+\s*(?:ta|dona|porsiya|choynak)?|(?:bitta|bir|ikkita|ikki|uchta|uch|tortta|beshta|besh)\s+(?:ta|dona|porsiya|choynak)?)\s+[a-zA-Zа-яА-ЯёЁ]{3,}",
                norm,
            )
        )
        if (
            any(w in norm for w in unknown_order_triggers)
            or any(w in norm for w in unknown_dish_question_triggers)
            or has_qty_unit
        ):
            if language == "ru":
                reply = (
                    "Извините, такого блюда нет в меню. У нас есть национальные блюда, "
                    "шашлыки, супы, салаты, выпечка, напитки и десерты. Что вам предложить?"
                )
                sugg = ["Что есть в меню?", "Плов", "Шашлык"]
            elif language == "en":
                reply = (
                    "Sorry, we don't have that dish on the menu. We have national dishes, "
                    "kebabs, soups, salads, pastries, drinks, and desserts. Would you like to see the menu?"
                )
                sugg = ["Show the menu", "Festive Plov", "Kebabs"]
            else:
                reply = (
                    "Kechirasiz, menyuda unaqa taom yo'q. Bizda milliy taomlar, kaboblar, "
                    "sho'rvalar, salatlar, pishiriqlar, ichimliklar va shirinliklar bor. Qaysi birini ko'rsatay?"
                )
                sugg = ["Menyuda nimalar bor?", "To'y oshi necha pul?", "Kaboblar"]
            return reply, None, sugg

        # 9. Umumiy tushunarsiz holat
        return (
            "Sizga bajonidil yordam beraman! Qaysi taom narxi yoki tarkibi qiziqtiryapti, "
            "yoki nimani buyurtma qilmoqchisiz? Masalan: '2 ta osh va 1 choynak ko'k choy bering' deb aytishingiz mumkin.",
            None,
            ["Menyuda nimalar bor?", "To'y oshi necha pul?", "2 ta manti qo'shing"],
        )

    def _default_suggestions(
        self, session_id: str, table_number: int, language: str, confirmed_order: Optional[dict]
    ) -> list[str]:
        if confirmed_order:
            return ["Yangi buyurtma boshlash", "Menyuni ko'rsat"]
        cart = self.db.get_cart(session_id, table_number)
        if cart["items"]:
            return ["Buyurtmani tasdiqlayman", "Ko'k choy qo'shing", "Savatchani ko'rish"]
        return ["Menyuda nimalar bor?", "To'y oshi necha pul?", "Kaboblar"]
