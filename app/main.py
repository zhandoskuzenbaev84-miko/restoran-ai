"""FastAPI asosiy serveri: Mijoz API, Ovozli TTS va Oshxona (KDS) endpointlari."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.assistant import RestaurantAssistant
from app.config import BASE_DIR, get_settings
from app.database import RestaurantDB
from app.schemas import (
    AvailabilityUpdate,
    CartModifyRequest,
    CartOut,
    CategoryOut,
    ChatRequest,
    ChatResponse,
    MenuItemOut,
    OrderStatusUpdate,
    TTSRequest,
)
from app.tts import synthesize_speech_mp3

STATIC_DIR = BASE_DIR / "static"


def create_app(db_path: Optional[Path] = None) -> FastAPI:
    settings = get_settings()
    db = RestaurantDB(
        db_path or settings.resolved_db_path,
        source_db_path=None if db_path else settings.source_db_path,
    )
    assistant = RestaurantAssistant(db=db, settings=settings)

    app = FastAPI(
        title="Restoran AI-Ofitsiant MVP",
        description="Mijozlar bilan ovozli va matnli muloqot qilib buyurtma oluvchi AI tizimi",
        version="1.0.0",
    )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_kiosk():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/kitchen", include_in_schema=False)
    def serve_kitchen():
        return FileResponse(STATIC_DIR / "kitchen.html")

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "restaurant": settings.restaurant_name,
            "llm_provider": settings.active_llm_provider,
            "stt_engine": "web_speech_api",
            "tts_enabled": settings.tts_enabled,
            "tts_engine": "edge-tts",
            "tts_voices": {
                "uz": settings.tts_voice_uz,
                "ru": settings.tts_voice_ru,
                "en": settings.tts_voice_en,
            },
        }

    # --- Menyu endpointlari ---

    @app.get("/api/categories", response_model=list[CategoryOut])
    def get_categories():
        return db.get_categories()

    @app.get("/api/menu", response_model=list[MenuItemOut])
    def get_menu(
        category: Optional[str] = Query(default=None),
        available_only: bool = Query(default=False),
        q: Optional[str] = Query(default=None),
    ):
        return db.list_menu_items(category_slug=category, only_available=available_only, query=q)

    @app.get("/api/menu/{item_id}", response_model=MenuItemOut)
    def get_menu_item(item_id: int):
        item = db.get_menu_item(item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")
        return item

    @app.patch("/api/menu/{item_id}/availability", response_model=MenuItemOut)
    def toggle_availability(item_id: int, body: AvailabilityUpdate):
        item = db.set_item_availability(item_id, body.is_available)
        if not item:
            raise HTTPException(status_code=404, detail="Taom topilmadi")
        return item

    # --- Savatcha endpointlari ---

    @app.get("/api/cart/{session_id}", response_model=CartOut)
    def get_cart(session_id: str, table_number: int = Query(default=1, ge=1, le=100)):
        return db.get_cart(session_id, table_number)

    @app.post("/api/cart/{session_id}/add", response_model=CartOut)
    def add_cart_item(session_id: str, body: CartModifyRequest):
        ok, msg, cart = db.add_to_cart(
            session_id=session_id,
            menu_item_id=body.menu_item_id,
            quantity=body.quantity,
            table_number=body.table_number,
            notes=body.notes,
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return cart

    @app.post("/api/cart/{session_id}/set", response_model=CartOut)
    def set_cart_item(session_id: str, body: CartModifyRequest):
        ok, msg, cart = db.set_cart_item_quantity(
            session_id=session_id,
            menu_item_id=body.menu_item_id,
            quantity=body.quantity,
            table_number=body.table_number,
            notes=body.notes,
        )
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return cart

    @app.delete("/api/cart/{session_id}")
    def clear_cart(session_id: str, table_number: int = Query(default=1, ge=1, le=100)):
        return db.clear_cart(session_id, table_number)

    @app.post("/api/cart/{session_id}/confirm")
    def confirm_cart(session_id: str, table_number: int = Query(default=1, ge=1, le=100), note: str = ""):
        ok, msg, order = db.confirm_order(session_id, table_number=table_number, customer_note=note)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        items_str = ", ".join(f"{i['quantity']} ta {i['item_name']}" for i in order["items"])
        db.append_chat_log(
            session_id,
            "assistant",
            f"Buyurtma #{order['id']} ({order['table_number']}-stol) tugma orqali tasdiqlandi va oshxonaga yuborildi: {items_str}.",
        )
        return {"message": msg, "order": order}

    # --- AI Chat va Ovozli TTS ---

    @app.get("/api/chat/{session_id}")
    def get_session_state(session_id: str, table_number: int = Query(default=1, ge=1, le=100)):
        return {
            "session_id": session_id,
            "messages": db.get_chat_history(session_id, limit=100),
            "cart": db.get_cart(session_id, table_number=table_number),
            "orders": db.list_orders(limit=20, session_id=session_id),
        }

    @app.get("/api/conversations")
    def list_conversations(limit: int = Query(default=20, ge=1, le=100)):
        return db.list_conversations(limit=limit)

    @app.post("/api/chat", response_model=ChatResponse)
    def chat_with_assistant(body: ChatRequest):
        return assistant.chat(
            session_id=body.session_id,
            message=body.message,
            table_number=body.table_number,
            language=body.language,
        )

    @app.post("/api/tts")
    async def text_to_speech(body: TTSRequest):
        if not settings.tts_enabled:
            raise HTTPException(status_code=503, detail="TTS o'chirilgan")
        try:
            audio_bytes = await synthesize_speech_mp3(body.text, body.language, settings)
            if not audio_bytes:
                raise HTTPException(status_code=502, detail="Audio generatsiya bo'lmadi")
            return Response(content=audio_bytes, media_type="audio/mpeg")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"TTS xatosi: {exc}")

    # --- Oshxona (KDS) buyurtmalari ---

    @app.get("/api/orders")
    def list_orders(
        limit: int = Query(default=50, ge=1, le=200),
        session_id: Optional[str] = Query(default=None),
        table_number: Optional[int] = Query(default=None, ge=1, le=100),
    ):
        return db.list_orders(limit=limit, session_id=session_id, table_number=table_number)

    @app.patch("/api/orders/{order_id}/status")
    def update_order_status(order_id: int, body: OrderStatusUpdate):
        order = db.update_order_status(order_id, body.status)
        if not order:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
        return order

    return app


app = create_app()
