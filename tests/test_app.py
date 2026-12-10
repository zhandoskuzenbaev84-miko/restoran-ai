"""Restoran AI-Ofitsiant API va biznes-mantiq testlari."""

import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app


class RestaurantAITests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmpdir.name) / "test_restaurant.db"
        self.app = create_app(db_path=db_path)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_health_and_seeded_menu(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")

        cats = self.client.get("/api/categories").json()
        self.assertGreaterEqual(len(cats), 5)

        menu = self.client.get("/api/menu").json()
        self.assertGreaterEqual(len(menu), 35)
        self.assertTrue(any("Palov" in item["name"] for item in menu))
        pishiriqlar = [i for i in menu if i["category_name"] == "Pishiriqlar"]
        ichimliklar = [i for i in menu if i["category_name"] == "Ichimliklar"]
        self.assertGreaterEqual(len(pishiriqlar), 8)
        self.assertGreaterEqual(len(ichimliklar), 10)

    def test_chat_price_and_ingredients_query(self) -> None:
        res = self.client.post(
            "/api/chat",
            json={
                "session_id": "s1",
                "message": "To'y oshi necha pul va tarkibi nima?",
                "table_number": 3,
                "language": "uz",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("48 000", data["reply"])
        self.assertIn("Devzira guruch", data["reply"])
        self.assertEqual(data["cart"]["item_count"], 0)

    def test_chat_multi_item_order_and_confirm_to_kitchen(self) -> None:
        # 2 ta osh va 1 ta achichuk buyurtma berish
        res = self.client.post(
            "/api/chat",
            json={
                "session_id": "s2",
                "message": "2 ta osh va 1 ta achichuk bering",
                "table_number": 5,
                "language": "uz",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["cart"]["item_count"], 3)
        # 2 * 48000 + 1 * 16000 = 112000
        self.assertEqual(data["cart"]["total_amount"], 112000)

        # Buyurtmani tasdiqlash
        confirm_res = self.client.post(
            "/api/chat",
            json={
                "session_id": "s2",
                "message": "Ha, buyurtmani tasdiqlayman",
                "table_number": 5,
                "language": "uz",
            },
        )
        self.assertEqual(confirm_res.status_code, 200)
        cdata = confirm_res.json()
        self.assertIsNotNone(cdata["order_confirmed"])
        order_id = cdata["order_confirmed"]["id"]
        self.assertEqual(cdata["cart"]["item_count"], 0)

        # Oshxona ro'yxatida ko'rinishi va holatini yangilash
        orders = self.client.get("/api/orders").json()
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["id"], order_id)
        self.assertEqual(orders[0]["table_number"], 5)

        patch_res = self.client.patch(
            f"/api/orders/{order_id}/status",
            json={"status": "preparing"},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["status"], "preparing")

    def test_stoplist_blocks_unavailable_dish_and_suggests_alternative(self) -> None:
        menu = self.client.get("/api/menu").json()
        palov = next(i for i in menu if "Palov" in i["name"])

        # Stop-listga o'tkazish
        toggle = self.client.patch(
            f"/api/menu/{palov['id']}/availability",
            json={"is_available": False},
        )
        self.assertEqual(toggle.status_code, 200)
        self.assertFalse(toggle.json()["is_available"])

        # AI orqali buyurtma berishga urinish
        res = self.client.post(
            "/api/chat",
            json={
                "session_id": "s3",
                "message": "1 ta osh bering",
                "table_number": 2,
                "language": "uz",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["cart"]["item_count"], 0)
        self.assertIn("tugagan", data["reply"].lower())
        self.assertIn("o'rniga", data["reply"].lower())

    def test_kiosk_and_kitchen_pages_serve_html(self) -> None:
        r1 = self.client.get("/")
        r2 = self.client.get("/kitchen")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("Choyxona AI", r1.text)
        self.assertNotIn('target="_blank"', r1.text)
        self.assertIn("textOrderBtn", r1.text)
        self.assertIn("Oshxona Paneli", r2.text)
        self.assertIn("Mijoz suhbatlari", r2.text)

    def test_chat_history_and_orders_persist_across_page_switches(self) -> None:
        # 1. Xabar yozib darhol buyurtma berish
        res = self.client.post(
            "/api/chat",
            json={
                "session_id": "persist-1",
                "message": "1 ta manti oshxonaga yubor",
                "table_number": 4,
                "language": "uz",
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertIsNotNone(res.json()["order_confirmed"])

        # 2. Sahifani almashtirib qaytganda chat va buyurtma saqlangan bo'lishi kerak
        state_res = self.client.get("/api/chat/persist-1?table_number=4")
        self.assertEqual(state_res.status_code, 200)
        state = state_res.json()
        self.assertGreaterEqual(len(state["messages"]), 2)
        self.assertEqual(len(state["orders"]), 1)
        self.assertEqual(state["orders"][0]["table_number"], 4)

        # 3. Oshxona panelida ham suhbat tarixi ko'rinishi kerak
        conv_res = self.client.get("/api/conversations")
        self.assertEqual(conv_res.status_code, 200)
        convs = conv_res.json()
        self.assertTrue(any(c["session_id"] == "persist-1" for c in convs))

    def test_tts_uzbek_number_normalization(self) -> None:
        from app.tts import get_voice_candidates, prepare_text_for_tts
        from app.config import get_settings

        self.assertEqual(
            prepare_text_for_tts("Narxi 12 000 so'm.", "uz"),
            "Narxi o'n ikki ming so'm.",
        )
        self.assertEqual(
            prepare_text_for_tts("Buyurtma #5 (4-stol): 2 ta osh, jami 112 000 so'm.", "uz"),
            "Buyurtma raqam besh (to'rtinchi stol): ikki ta osh, jami yuz o'n ikki ming so'm.",
        )
        self.assertEqual(
            prepare_text_for_tts("1.5 L suv va 15-20 daqiqa.", "uz"),
            "bir yarim litr suv va o'n besh yigirma daqiqa.",
        )
        self.assertEqual(prepare_text_for_tts("🔥✨", "uz"), "")

        settings = get_settings()
        ru_voices = get_voice_candidates("ru", settings)
        self.assertIn("ru-RU-SvetlanaNeural", ru_voices)
        self.assertIn("en-US-AvaMultilingualNeural", ru_voices)

    def test_concurrent_chat_same_session_is_serialized(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        def ask(msg: str):
            return self.client.post(
                "/api/chat",
                json={
                    "session_id": "seq-1",
                    "message": msg,
                    "table_number": 1,
                    "language": "uz",
                },
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(ask, "To'y oshi necha pul?")
            f2 = pool.submit(ask, "Manti necha pul?")
            r1 = f1.result()
            r2 = f2.result()

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)

        state = self.client.get("/api/chat/seq-1?table_number=1").json()
        roles = [m["role"] for m in state["messages"]]
        self.assertEqual(roles, ["user", "assistant", "user", "assistant"])

    def test_frontend_sequential_queue_present(self) -> None:
        js_res = self.client.get("/static/app.js")
        self.assertEqual(js_res.status_code, 200)
        self.assertIn("turnQueue", js_res.text)
        self.assertIn("processTurnQueue", js_res.text)
        self.assertIn("audio.onended", js_res.text)
        self.assertIn("+ Savatcha", js_res.text)
        self.assertNotIn("⚡ Buyurtma", js_res.text)
        self.assertIn("resetToNewChat", js_res.text)
        self.assertIn("modalReceiptItems", js_res.text)
        self.assertIn("updateReadyBanner", js_res.text)
        self.assertIn("tickOrderCountdowns", js_res.text)
        self.assertIn("markOrderAutoReady", js_res.text)
        html_res = self.client.get("/")
        self.assertIn("queueBadge", html_res.text)
        self.assertIn("orderCountdownBanner", html_res.text)
        self.assertIn("readyOrderBanner", html_res.text)
        self.assertIn("modalReceiptItems", html_res.text)
        self.assertIn("modalReceiptTotal", html_res.text)
        self.assertIn("modalReceiptEta", html_res.text)

    def test_receipt_details_and_ready_status_by_table(self) -> None:
        res = self.client.post(
            "/api/chat",
            json={
                "session_id": "receipt-1",
                "message": "2 ta osh va 1 ta achichuk oshxonaga yubor",
                "table_number": 7,
                "language": "uz",
            },
        )
        self.assertEqual(res.status_code, 200)
        order = res.json()["order_confirmed"]
        self.assertIsNotNone(order)
        self.assertEqual(order["total_amount"], 112000)
        self.assertEqual(len(order["items"]), 2)
        self.assertGreater(order["estimated_minutes"], 0)
        self.assertGreater(order["ready_ts_ms"], order["created_ts_ms"])
        self.assertIn("daqiqa", res.json()["reply"].lower())
        for item in order["items"]:
            self.assertIn("item_name", item)
            self.assertIn("quantity", item)
            self.assertIn("unit_price", item)
            self.assertIn("subtotal", item)

        # Oshxona buyurtmani tayyor holatiga o'tkazadi
        patch_res = self.client.patch(
            f"/api/orders/{order['id']}/status",
            json={"status": "ready"},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["status"], "ready")

        # Stol raqami bo'yicha buyurtmalar ro'yxatida tayyor holati ko'rinishi kerak
        table_orders = self.client.get("/api/orders?table_number=7").json()
        self.assertEqual(len(table_orders), 1)
        self.assertEqual(table_orders[0]["id"], order["id"])
        self.assertEqual(table_orders[0]["status"], "ready")

    def test_unknown_dish_order_says_no_such_dish_and_does_not_confirm_cart(self) -> None:
        # Avval savatchaga mavjud taom qo'shamiz
        add_res = self.client.post(
            "/api/chat",
            json={
                "session_id": "unknown-1",
                "message": "1 ta osh bering",
                "table_number": 1,
                "language": "uz",
            },
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertEqual(add_res.json()["cart"]["item_count"], 1)

        # Menyuda yo'q taomni buyurtma qilishga urinish ("buyurtma ber" bo'lsa ham savatchani tasdiqlab yubormasligi kerak)
        for msg in ["2 ta pizza bering", "burger buyurtma ber", "sushi bormi?"]:
            res = self.client.post(
                "/api/chat",
                json={
                    "session_id": "unknown-1",
                    "message": msg,
                    "table_number": 1,
                    "language": "uz",
                },
            )
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertIsNone(data["order_confirmed"])
            self.assertEqual(data["cart"]["item_count"], 1)
            self.assertIn("unaqa taom yo'q", data["reply"].lower())

    def test_vercel_db_routing_copies_existing_seed_and_seeds_fresh_db(self) -> None:
        from app.config import BASE_DIR, get_settings

        # 1. Lokal rejimda (VERCEL yo'q) yo'l o'zgarmasligi kerak
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VERCEL", None)
            get_settings.cache_clear()
            local_settings = get_settings()
            self.assertEqual(local_settings.resolved_db_path, BASE_DIR / "data" / "restaurant.db")

        # 2. Vercel rejimida mavjud .db nusxalanishi va yozish ishlashi kerak
        copy_name = f"test_vercel_copy_{uuid.uuid4().hex}.db"
        fresh_name = f"test_vercel_fresh_{uuid.uuid4().hex}.db"
        copy_tmp = Path("/tmp") / copy_name
        fresh_tmp = Path("/tmp") / fresh_name
        seed_src = Path(self.tmpdir.name) / copy_name

        try:
            # Tayyor boshlang'ich bazani temp papkada yaratib olamiz
            from app.database import RestaurantDB

            seed_db = RestaurantDB(seed_src)
            seed_db.add_to_cart("seed-sess", 2, 1, 1)

            with patch.dict(os.environ, {"VERCEL": "1", "DATABASE_PATH": str(seed_src)}):
                get_settings.cache_clear()
                vercel_settings = get_settings()
                self.assertEqual(vercel_settings.resolved_db_path, copy_tmp)

                vercel_app = create_app()
                vercel_client = TestClient(vercel_app)
                self.assertTrue(copy_tmp.exists())

                # Repodagi tayyor bazadan ma'lumot nusxalanganini tekshirish
                copied_cart = vercel_client.get("/api/cart/seed-sess").json()
                self.assertEqual(copied_cart["item_count"], 1)

                # Nusxalangan bazaga yangi yozish ishlashini tekshirish
                res = vercel_client.post(
                    "/api/chat",
                    json={
                        "session_id": "vercel-s1",
                        "message": "1 ta osh bering",
                        "table_number": 1,
                        "language": "uz",
                    },
                )
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json()["cart"]["item_count"], 1)

                # /tmp da nusxa mavjud bo'lganda qayta create_app() mavjud yozuvlarni o'chirmasligi kerak
                vercel_client_2 = TestClient(create_app())
                self.assertEqual(vercel_client_2.get("/api/cart/vercel-s1").json()["item_count"], 1)

            # 3. Repoda boshlang'ich .db bo'lmasa /tmp da yangi baza yaratilib seed qilinishi kerak
            missing_src = Path(self.tmpdir.name) / fresh_name
            with patch.dict(os.environ, {"VERCEL": "1", "DATABASE_PATH": str(missing_src)}):
                get_settings.cache_clear()
                fresh_app = create_app()
                fresh_client = TestClient(fresh_app)
                self.assertTrue(fresh_tmp.exists())
                menu = fresh_client.get("/api/menu").json()
                self.assertGreaterEqual(len(menu), 35)
        finally:
            get_settings.cache_clear()
            for p in (copy_tmp, fresh_tmp):
                if p.exists():
                    p.unlink()


if __name__ == "__main__":
    unittest.main()
