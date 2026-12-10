function getOrCreateSessionId() {
  let id = localStorage.getItem("choyxona_session_id");
  if (!id) {
    id = "table-session-" + Math.random().toString(36).slice(2, 10);
    localStorage.setItem("choyxona_session_id", id);
  }
  return id;
}

function loadTrackedOrderIds() {
  try {
    const raw = localStorage.getItem("choyxona_tracked_orders");
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((id) => Number.isInteger(id)) : [];
  } catch {
    return [];
  }
}

function saveTrackedOrderIds(ids) {
  try {
    localStorage.setItem("choyxona_tracked_orders", JSON.stringify(ids.slice(0, 20)));
  } catch {
    // ignore
  }
}

let sessionId = getOrCreateSessionId();
const savedTable = Number(localStorage.getItem("choyxona_table_number") || "1");

const state = {
  tableNumber: savedTable,
  language: localStorage.getItem("choyxona_lang") || "uz",
  voiceEnabled: true,
  activeCategory: "",
  searchQuery: "",
  menuItems: [],
  categories: [],
  isRecording: false,
  isSpeaking: false,
  isProcessingTurn: false,
  turnQueue: [],
  turnGeneration: 0,
  currentAudio: null,
  stopCurrentSpeech: null,
  activeChatAbort: null,
  activeTtsAbort: null,
  trackedOrderIds: loadTrackedOrderIds(),
  knownOrderStatuses: {},
  myOrders: [],
  autoReadyPendingIds: new Set(),
};

const el = {
  tableSelect: document.getElementById("tableSelect"),
  langSelect: document.getElementById("langSelect"),
  voiceToggleBtn: document.getElementById("voiceToggleBtn"),
  newSessionBtn: document.getElementById("newSessionBtn"),
  orderCountdownBanner: document.getElementById("orderCountdownBanner"),
  orderCountdownBannerText: document.getElementById("orderCountdownBannerText"),
  readyOrderBanner: document.getElementById("readyOrderBanner"),
  readyOrderBannerText: document.getElementById("readyOrderBannerText"),
  aiOrb: document.getElementById("aiOrb"),
  orbStatusTitle: document.getElementById("orbStatusTitle"),
  orbStatusDesc: document.getElementById("orbStatusDesc"),
  queueBadge: document.getElementById("queueBadge"),
  micBtn: document.getElementById("micBtn"),
  micBtnLabel: document.getElementById("micBtnLabel"),
  chatMessages: document.getElementById("chatMessages"),
  suggestionsBar: document.getElementById("suggestionsBar"),
  chatForm: document.getElementById("chatForm"),
  chatInput: document.getElementById("chatInput"),
  textOrderBtn: document.getElementById("textOrderBtn"),
  menuSearch: document.getElementById("menuSearch"),
  categoryTabs: document.getElementById("categoryTabs"),
  menuGrid: document.getElementById("menuGrid"),
  cartCount: document.getElementById("cartCount"),
  cartItems: document.getElementById("cartItems"),
  cartTotal: document.getElementById("cartTotal"),
  clearCartBtn: document.getElementById("clearCartBtn"),
  confirmOrderBtn: document.getElementById("confirmOrderBtn"),
  myOrdersList: document.getElementById("myOrdersList"),
  orderModal: document.getElementById("orderModal"),
  modalOrderTitle: document.getElementById("modalOrderTitle"),
  modalReceiptMeta: document.getElementById("modalReceiptMeta"),
  modalReceiptItems: document.getElementById("modalReceiptItems"),
  modalReceiptTotal: document.getElementById("modalReceiptTotal"),
  modalReceiptEta: document.getElementById("modalReceiptEta"),
  modalOrderDetails: document.getElementById("modalOrderDetails"),
  closeModalBtn: document.getElementById("closeModalBtn"),
};

const orderStatusText = {
  new: "⏳ Yangi",
  preparing: "🔥 Tayyorlanmoqda",
  ready: "✅ Tayyor",
  served: "🍽 Topshirildi",
  cancelled: "❌ Bekor qilindi",
};

function formatUzs(amount) {
  return Number(amount).toLocaleString("ru-RU") + " so'm";
}

function setOrbState(mode, title, desc) {
  el.aiOrb.className = `ai-orb ${mode}`;
  el.orbStatusTitle.textContent = title;
  el.orbStatusDesc.textContent = desc;
}

function updateQueueIndicator() {
  if (!el.queueBadge) return;
  const count = state.turnQueue.length;
  if (count > 0) {
    el.queueBadge.textContent = `⏳ Navbatda: ${count} ta savol`;
    el.queueBadge.classList.remove("hidden");
  } else {
    el.queueBadge.textContent = "";
    el.queueBadge.classList.add("hidden");
  }
}

function formatQueueDesc(baseDesc) {
  if (state.turnQueue.length > 0) {
    return `${baseDesc} (Navbatda: ${state.turnQueue.length} ta savol kutilmoqda)`;
  }
  return baseDesc;
}

function appendMessage(role, text) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = text;
  el.chatMessages.appendChild(div);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
}

function renderSuggestions(list) {
  el.suggestionsBar.innerHTML = "";
  (list || []).forEach((txt) => {
    const btn = document.createElement("button");
    btn.className = "chip";
    btn.type = "button";
    btn.textContent = txt;
    btn.onclick = () => sendChatMessage(txt);
    el.suggestionsBar.appendChild(btn);
  });
}

function stopCurrentSpeech() {
  if (state.activeTtsAbort) {
    state.activeTtsAbort.abort();
    state.activeTtsAbort = null;
  }
  if (typeof state.stopCurrentSpeech === "function") {
    const stopper = state.stopCurrentSpeech;
    state.stopCurrentSpeech = null;
    stopper();
  }
  if (state.currentAudio) {
    try {
      state.currentAudio.pause();
    } catch {
      // ignore
    }
    state.currentAudio = null;
  }
  if ("speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // ignore
    }
  }
  state.isSpeaking = false;
}

function speakWithBrowserFallback(text, generation) {
  return new Promise((resolve) => {
    if (!("speechSynthesis" in window) || !state.voiceEnabled || generation !== state.turnGeneration) {
      resolve();
      return;
    }

    let settled = false;
    let safetyTimer = null;

    const finish = () => {
      if (settled) return;
      settled = true;
      if (safetyTimer) clearTimeout(safetyTimer);
      if (state.stopCurrentSpeech === finish) {
        state.stopCurrentSpeech = null;
      }
      resolve();
    };

    state.stopCurrentSpeech = finish;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = state.language === "ru" ? "ru-RU" : state.language === "en" ? "en-US" : "uz-UZ";
      utter.onend = finish;
      utter.onerror = finish;
      const maxDurationMs = Math.min(45000, Math.max(8000, text.length * 140));
      safetyTimer = setTimeout(finish, maxDurationMs);
      window.speechSynthesis.speak(utter);
    } catch {
      finish();
    }
  });
}

async function speakText(text, generation) {
  if (!state.voiceEnabled || !text || generation !== state.turnGeneration) return;
  stopCurrentSpeech();

  state.isSpeaking = true;
  setOrbState("speaking", "Javob bermoqdaman...", formatQueueDesc("Ovozli javob ijro etilmoqda"));

  const ttsAbort = new AbortController();
  state.activeTtsAbort = ttsAbort;

  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language: state.language }),
      signal: ttsAbort.signal,
    });
    if (state.activeTtsAbort === ttsAbort) {
      state.activeTtsAbort = null;
    }
    if (!res.ok) throw new Error("TTS failed");
    if (!state.voiceEnabled || generation !== state.turnGeneration) return;

    const blob = await res.blob();
    if (!state.voiceEnabled || generation !== state.turnGeneration) return;

    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    state.currentAudio = audio;

    await new Promise((resolve) => {
      let settled = false;
      const releaseAudio = () => {
        audio.onended = null;
        audio.onerror = null;
        try {
          audio.pause();
        } catch {
          // ignore
        }
        if (state.currentAudio === audio) {
          state.currentAudio = null;
        }
        URL.revokeObjectURL(url);
      };

      const finish = () => {
        if (settled) return;
        settled = true;
        releaseAudio();
        if (state.stopCurrentSpeech === finish) {
          state.stopCurrentSpeech = null;
        }
        resolve();
      };

      const fallbackToBrowser = () => {
        if (settled) return;
        releaseAudio();
        speakWithBrowserFallback(text, generation).then(() => {
          if (!settled) {
            settled = true;
            resolve();
          }
        });
      };

      state.stopCurrentSpeech = finish;
      audio.onended = finish;
      audio.onerror = fallbackToBrowser;

      audio.play().catch(fallbackToBrowser);
    });
  } catch (err) {
    if (state.activeTtsAbort === ttsAbort) {
      state.activeTtsAbort = null;
    }
    if (err && err.name === "AbortError") return;
    if (state.voiceEnabled && generation === state.turnGeneration) {
      await speakWithBrowserFallback(text, generation);
    }
  } finally {
    state.isSpeaking = false;
    state.stopCurrentSpeech = null;
  }
}

async function runSingleTurn({ text, autoConfirm, generation }) {
  if (generation !== state.turnGeneration) return;

  const finalMessage = autoConfirm ? `${text} (oshxonaga yubor)` : text;
  appendMessage("user", text);
  setOrbState("thinking", "O'ylayapman...", formatQueueDesc("Menyuni tekshirib javob tayyorlayapman"));

  const chatAbort = new AbortController();
  state.activeChatAbort = chatAbort;

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        message: finalMessage,
        table_number: state.tableNumber,
        language: state.language,
      }),
      signal: chatAbort.signal,
    });
    if (state.activeChatAbort === chatAbort) {
      state.activeChatAbort = null;
    }
    if (!res.ok) throw new Error("Chat request failed");

    const data = await res.json();
    if (generation !== state.turnGeneration) return;

    appendMessage("assistant", data.reply);
    renderCart(data.cart);
    renderSuggestions(data.suggested_replies);

    if (data.order_confirmed) {
      recordPlacedOrder(data.order_confirmed);
      showOrderModal(data.order_confirmed);
      await loadMyOrders();
    }
    if (state.voiceEnabled && generation === state.turnGeneration) {
      await speakText(data.reply, generation);
    }
    if (data.order_confirmed && generation === state.turnGeneration) {
      resetToNewChat({ keepTrackedOrders: true, stopSpeech: false });
    }
  } catch (err) {
    if (state.activeChatAbort === chatAbort) {
      state.activeChatAbort = null;
    }
    if (err && err.name === "AbortError") return;
    if (generation !== state.turnGeneration) return;
    appendMessage("assistant", "Kechirasiz, server bilan aloqada xatolik yuz berdi.");
    setOrbState("idle", "Xatolik", "Qaytadan urinib ko'ring");
  }
}

async function processTurnQueue() {
  if (state.isProcessingTurn) return;
  state.isProcessingTurn = true;

  try {
    while (state.turnQueue.length > 0) {
      const nextTurn = state.turnQueue.shift();
      updateQueueIndicator();
      if (!nextTurn || nextTurn.generation !== state.turnGeneration) continue;
      await runSingleTurn(nextTurn);
    }
  } finally {
    state.isProcessingTurn = false;
    updateQueueIndicator();
    if (!state.isRecording && !state.isSpeaking) {
      setOrbState("idle", "Men tinglashga tayyorman", "Mikrofon tugmasini bosing yoki yozing");
    }
  }
}

async function sendChatMessage(text, autoConfirm = false) {
  const clean = text.trim();
  if (!clean) return;

  el.chatInput.value = "";
  state.turnQueue.push({
    text: clean,
    autoConfirm,
    generation: state.turnGeneration,
  });
  updateQueueIndicator();

  if (state.isProcessingTurn) {
    if (state.isSpeaking) {
      setOrbState("speaking", "Javob bermoqdaman...", formatQueueDesc("Ovozli javob ijro etilmoqda"));
    } else if (!state.isRecording) {
      setOrbState("thinking", "O'ylayapman...", formatQueueDesc("Menyuni tekshirib javob tayyorlayapman"));
    }
  }

  await processTurnQueue();
}

// --- Web Speech API (STT - Gapirib buyurtma berish) ---
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

function toggleMicrophone() {
  if (!SpeechRecognition) {
    alert("Brauzeringiz Web Speech API ni qo'llab-quvvatlamaydi. Chrome yoki Edge brauzeridan foydalaning yoki matn yozing.");
    return;
  }

  if (state.isRecording && recognition) {
    recognition.stop();
    return;
  }

  const sttInstance = new SpeechRecognition();
  recognition = sttInstance;
  sttInstance.lang = state.language === "ru" ? "ru-RU" : state.language === "en" ? "en-US" : "uz-UZ";
  sttInstance.interimResults = true;
  sttInstance.continuous = false;
  sttInstance.maxAlternatives = 1;

  let handledFinal = false;
  let lastTranscript = "";

  sttInstance.onstart = () => {
    state.isRecording = true;
    el.micBtn.classList.add("recording");
    el.micBtnLabel.textContent = "To'xtatish";
    if (!state.isProcessingTurn && !state.isSpeaking) {
      setOrbState("listening", "Eshitmoqdaman...", "Buyurtmangiz yoki savolingizni ayting");
    }
  };

  sttInstance.onresult = (event) => {
    let interimText = "";
    let finalText = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      const textPart = result[0]?.transcript || "";
      if (result.isFinal) {
        finalText += textPart + " ";
      } else {
        interimText += textPart;
      }
    }

    const preview = (finalText || interimText).trim();
    if (preview) {
      lastTranscript = preview;
      if (!state.isProcessingTurn && !state.isSpeaking) {
        setOrbState("listening", "Eshitmoqdaman...", `"${preview}"`);
      }
    }

    const cleanFinal = finalText.trim();
    if (cleanFinal && !handledFinal) {
      handledFinal = true;
      sendChatMessage(cleanFinal);
    }
  };

  sttInstance.onerror = (event) => {
    if (state.isProcessingTurn || state.isSpeaking) return;
    const code = event?.error || "";
    if (code === "not-allowed" || code === "service-not-allowed") {
      setOrbState("idle", "Mikrofon ruxsati yo'q", "Brauzerdan mikrofonga ruxsat bering");
    } else if (code === "audio-capture") {
      setOrbState("idle", "Mikrofon topilmadi", "Mikrofon ulanganini tekshiring");
    } else if (code === "network") {
      setOrbState("idle", "STT tarmoq xatosi", "Internetni tekshiring yoki matn yozing");
    } else {
      setOrbState("idle", "Ovoz eshitilmadi", "Qaytadan gapiring yoki matn yozing");
    }
  };

  sttInstance.onend = () => {
    state.isRecording = false;
    el.micBtn.classList.remove("recording");
    el.micBtnLabel.textContent = "Gapirish";
    if (recognition === sttInstance) {
      recognition = null;
    }
    if (!handledFinal && lastTranscript.trim()) {
      handledFinal = true;
      sendChatMessage(lastTranscript);
      return;
    }
    if (!state.isProcessingTurn && !state.isSpeaking && el.aiOrb.classList.contains("listening")) {
      setOrbState("idle", "Men tinglashga tayyorman", "Mikrofon tugmasini bosing yoki yozing");
    }
  };

  sttInstance.start();
}

// --- Menyu, Savatcha va Buyurtmalar ---
async function loadMenu() {
  const [catRes, menuRes] = await Promise.all([
    fetch("/api/categories"),
    fetch("/api/menu"),
  ]);
  state.categories = await catRes.json();
  state.menuItems = await menuRes.json();
  renderCategories();
  renderMenu();
}

function renderCategories() {
  el.categoryTabs.innerHTML = "";
  const allBtn = document.createElement("button");
  allBtn.className = `cat-tab ${state.activeCategory === "" ? "active" : ""}`;
  allBtn.textContent = "Barchasi";
  allBtn.onclick = () => {
    state.activeCategory = "";
    renderCategories();
    renderMenu();
  };
  el.categoryTabs.appendChild(allBtn);

  state.categories.forEach((c) => {
    const btn = document.createElement("button");
    btn.className = `cat-tab ${state.activeCategory === c.slug ? "active" : ""}`;
    btn.textContent = c.name;
    btn.onclick = () => {
      state.activeCategory = c.slug;
      renderCategories();
      renderMenu();
    };
    el.categoryTabs.appendChild(btn);
  });
}

function renderMenu() {
  const q = state.searchQuery.toLowerCase().trim();
  const catObj = state.categories.find((c) => c.slug === state.activeCategory);
  const filtered = state.menuItems.filter((item) => {
    if (catObj && item.category_id !== catObj.id) return false;
    if (q) {
      const hay = `${item.name} ${item.aliases} ${item.ingredients}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  el.menuGrid.innerHTML = "";
  filtered.forEach((item) => {
    const card = document.createElement("div");
    card.className = `dish-card ${item.is_available ? "" : "sold-out"}`;
    card.innerHTML = `
      <div>
        <div class="dish-title">${item.name}</div>
        <div class="dish-desc">${item.description}</div>
        <div class="dish-meta">⏱ ${item.prep_time_min} daq • Allergen: ${item.allergens}</div>
      </div>
      <div class="dish-bottom">
        <span class="dish-price">${formatUzs(item.price)}</span>
        <div class="dish-actions">
          <button class="add-btn" ${item.is_available ? "" : "disabled"}>
            ${item.is_available ? "+ Savatcha" : "Tugagan"}
          </button>
        </div>
      </div>
    `;
    const addBtn = card.querySelector(".add-btn");
    if (item.is_available) {
      addBtn.onclick = () => addToCartDirect(item.id);
    }
    el.menuGrid.appendChild(card);
  });
}

async function addToCartDirect(itemId) {
  const res = await fetch(`/api/cart/${sessionId}/add`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      menu_item_id: itemId,
      quantity: 1,
      table_number: state.tableNumber,
    }),
  });
  if (res.ok) {
    renderCart(await res.json());
  } else {
    const err = await res.json();
    alert(err.detail || "Qo'shib bo'lmadi");
    loadMenu();
  }
}

async function updateCartQty(itemId, newQty) {
  const res = await fetch(`/api/cart/${sessionId}/set`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      menu_item_id: itemId,
      quantity: newQty,
      table_number: state.tableNumber,
    }),
  });
  if (res.ok) {
    renderCart(await res.json());
  }
}

function renderCart(cart) {
  el.cartCount.textContent = cart.item_count;
  el.cartTotal.textContent = formatUzs(cart.total_amount);
  el.confirmOrderBtn.disabled = cart.items.length === 0;

  if (cart.items.length === 0) {
    el.cartItems.innerHTML = `<p class="empty-hint">Savatcha bo'sh. AI ga ayting yoki menyudan tanlang.</p>`;
    return;
  }

  el.cartItems.innerHTML = "";
  cart.items.forEach((ci) => {
    const row = document.createElement("div");
    row.className = "cart-row";
    row.innerHTML = `
      <div class="cart-row-info">
        <strong>${ci.name}</strong>
        <span>${formatUzs(ci.unit_price)} × ${ci.quantity} = ${formatUzs(ci.subtotal)}</span>
      </div>
      <div class="qty-controls">
        <button class="qty-btn" data-op="dec">−</button>
        <span>${ci.quantity}</span>
        <button class="qty-btn" data-op="inc">+</button>
      </div>
    `;
    row.querySelector('[data-op="dec"]').onclick = () => updateCartQty(ci.menu_item_id, ci.quantity - 1);
    row.querySelector('[data-op="inc"]').onclick = () => updateCartQty(ci.menu_item_id, ci.quantity + 1);
    el.cartItems.appendChild(row);
  });
}

function recordPlacedOrder(order) {
  if (!order || !order.id) return;
  if (!state.trackedOrderIds.includes(order.id)) {
    state.trackedOrderIds.unshift(order.id);
    state.trackedOrderIds = state.trackedOrderIds.slice(0, 20);
    saveTrackedOrderIds(state.trackedOrderIds);
  }
  state.knownOrderStatuses[order.id] = order.status || "new";
}

function updateReadyBanner(orders) {
  if (!el.readyOrderBanner || !el.readyOrderBannerText) return;
  const readyOrders = (orders || []).filter((o) => o.status === "ready");
  if (readyOrders.length === 0) {
    el.readyOrderBanner.classList.add("hidden");
    el.readyOrderBannerText.textContent = "";
    return;
  }
  const labels = readyOrders.map((o) => `#${o.id} (${o.table_number}-stol)`).join(", ");
  el.readyOrderBannerText.textContent = `🎉 Buyurtmangiz tayyor bo'ldi! (${labels}) — oshxonadan olib ketishingiz yoki ofitsiantni kutishingiz mumkin.`;
  el.readyOrderBanner.classList.remove("hidden");
}

function formatCountdown(ms) {
  const totalSec = Math.max(0, Math.ceil(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function getOrderRemainingMs(order) {
  if (!order) return 0;
  const estMin = Number(order.estimated_minutes || 15);
  const readyTs = Number(order.ready_ts_ms || (Date.now() + estMin * 60 * 1000));
  return readyTs - Date.now();
}

function updateCountdownBanner(orders) {
  if (!el.orderCountdownBanner || !el.orderCountdownBannerText) return;
  const activeOrders = (orders || []).filter(
    (o) => (o.status === "new" || o.status === "preparing") && getOrderRemainingMs(o) > 0
  );
  if (activeOrders.length === 0) {
    el.orderCountdownBanner.classList.add("hidden");
    el.orderCountdownBannerText.textContent = "";
    return;
  }
  const parts = activeOrders.map((o) => {
    const rem = formatCountdown(getOrderRemainingMs(o));
    return `#${o.id} (${o.table_number}-stol): ${rem}`;
  });
  el.orderCountdownBannerText.textContent = `⏱ Buyurtmangiz tayyorlanmoqda — taxminiy kelish vaqti: ${parts.join(" • ")}`;
  el.orderCountdownBanner.classList.remove("hidden");
}

async function markOrderAutoReady(order) {
  if (!order || state.autoReadyPendingIds.has(order.id)) return;
  state.autoReadyPendingIds.add(order.id);
  const prev = state.knownOrderStatuses[order.id];
  order.status = "ready";
  state.knownOrderStatuses[order.id] = "ready";
  renderMyOrders(state.myOrders);

  try {
    await fetch(`/api/orders/${order.id}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "ready" }),
    });
  } catch {
    // ignore network glitch, next poll will sync
  } finally {
    state.autoReadyPendingIds.delete(order.id);
  }

  if (
    prev !== "ready" &&
    state.voiceEnabled &&
    !state.isProcessingTurn &&
    !state.isSpeaking &&
    !state.isRecording
  ) {
    const gen = state.turnGeneration;
    await speakText(`Diqqat! Buyurtma raqam ${order.id} tayyor bo'ldi!`, gen);
    if (!state.isProcessingTurn && !state.isSpeaking && !state.isRecording) {
      setOrbState("idle", "Men tinglashga tayyorman", "Mikrofon tugmasini bosing yoki yozing");
    }
  }
}

function tickOrderCountdowns() {
  if (!state.myOrders || state.myOrders.length === 0) {
    updateCountdownBanner([]);
    return;
  }
  const expiredOrders = [];
  state.myOrders.forEach((o) => {
    if (o.status === "new" || o.status === "preparing") {
      const remMs = getOrderRemainingMs(o);
      if (remMs <= 0) {
        expiredOrders.push(o);
      } else {
        const span = el.myOrdersList.querySelector(`.order-countdown[data-order-id="${o.id}"]`);
        if (span) {
          span.textContent = `⏱ ${formatCountdown(remMs)}`;
        }
      }
    }
  });
  updateCountdownBanner(state.myOrders);
  expiredOrders.forEach((o) => {
    markOrderAutoReady(o);
  });
}

function renderMyOrders(orders) {
  state.myOrders = orders || [];
  if (!orders || orders.length === 0) {
    el.myOrdersList.innerHTML = `<span class="empty-orders-hint">Hali tasdiqlangan buyurtma yo'q</span>`;
    updateReadyBanner([]);
    updateCountdownBanner([]);
    return;
  }
  el.myOrdersList.innerHTML = "";
  orders.forEach((o) => {
    const itemsText = o.items.map((i) => `${i.quantity}× ${i.item_name}`).join(", ");
    const row = document.createElement("div");
    row.className = `my-order-pill ${o.status === "ready" ? "order-ready" : ""}`;

    const leftDiv = document.createElement("div");
    const strongId = document.createElement("strong");
    strongId.textContent = `#${o.id} (${o.table_number}-stol)`;
    leftDiv.appendChild(strongId);
    leftDiv.appendChild(document.createTextNode(`: ${itemsText}`));

    const rightDiv = document.createElement("div");
    rightDiv.style.whiteSpace = "nowrap";
    rightDiv.style.textAlign = "right";
    const priceSpan = document.createElement("span");
    priceSpan.textContent = formatUzs(o.total_amount);
    const statusStrong = document.createElement("strong");
    statusStrong.textContent =
      o.status === "ready" ? "✅ Buyurtmangiz tayyor bo'ldi!" : (orderStatusText[o.status] || o.status);

    rightDiv.appendChild(priceSpan);
    rightDiv.appendChild(document.createTextNode(" • "));
    if (o.status === "new" || o.status === "preparing") {
      const remMs = getOrderRemainingMs(o);
      const timerSpan = document.createElement("span");
      timerSpan.className = "order-countdown";
      timerSpan.dataset.orderId = String(o.id);
      timerSpan.style.color = "var(--accent-strong)";
      timerSpan.style.fontWeight = "700";
      timerSpan.textContent = `⏱ ${formatCountdown(remMs)}`;
      rightDiv.appendChild(timerSpan);
      rightDiv.appendChild(document.createTextNode(" • "));
    }
    rightDiv.appendChild(statusStrong);

    row.appendChild(leftDiv);
    row.appendChild(rightDiv);
    el.myOrdersList.appendChild(row);
  });
  updateReadyBanner(orders);
  updateCountdownBanner(orders);
}

async function loadMyOrders() {
  const res = await fetch("/api/orders?limit=50");
  if (!res.ok) return;
  const allOrders = await res.json();
  const trackedSet = new Set(state.trackedOrderIds);
  const myOrders = allOrders.filter(
    (o) => trackedSet.has(o.id) || o.session_id === sessionId
  );

  const newlyReady = [];
  myOrders.forEach((o) => {
    const prev = state.knownOrderStatuses[o.id];
    if (o.status === "ready" && prev && prev !== "ready") {
      newlyReady.push(o);
    }
    state.knownOrderStatuses[o.id] = o.status;
  });

  renderMyOrders(myOrders);
  tickOrderCountdowns();

  if (
    newlyReady.length > 0 &&
    state.voiceEnabled &&
    !state.isProcessingTurn &&
    !state.isSpeaking &&
    !state.isRecording
  ) {
    const idsText = newlyReady.map((o) => o.id).join(", ");
    const gen = state.turnGeneration;
    await speakText(`Diqqat! Buyurtma raqam ${idsText} tayyor bo'ldi!`, gen);
    if (!state.isProcessingTurn && !state.isSpeaking && !state.isRecording) {
      setOrbState("idle", "Men tinglashga tayyorman", "Mikrofon tugmasini bosing yoki yozing");
    }
  }
}

function resetToNewChat({ keepTrackedOrders = true, stopSpeech = true } = {}) {
  state.turnGeneration += 1;
  state.turnQueue = [];
  updateQueueIndicator();
  if (state.activeChatAbort) {
    state.activeChatAbort.abort();
    state.activeChatAbort = null;
  }
  if (stopSpeech) {
    stopCurrentSpeech();
    if (state.isRecording && recognition) {
      recognition.stop();
    }
  }
  if (!keepTrackedOrders) {
    state.trackedOrderIds = [];
    state.knownOrderStatuses = {};
    state.myOrders = [];
    localStorage.removeItem("choyxona_tracked_orders");
    updateReadyBanner([]);
    updateCountdownBanner([]);
  }

  sessionId = "table-session-" + Math.random().toString(36).slice(2, 10);
  localStorage.setItem("choyxona_session_id", sessionId);

  el.chatMessages.innerHTML = "";
  appendMessage(
    "assistant",
    "Assalomu alaykum! Choyxona AI restoraniga xush kelibsiz. Menyudagi taomlar, narxlar, tarkibi haqida so'rashingiz yoki ovoz va matn orqali buyurtma berishingiz mumkin."
  );
  renderCart({
    session_id: sessionId,
    table_number: state.tableNumber,
    items: [],
    total_amount: 0,
    item_count: 0,
  });
  renderSuggestions(["Menyuda nimalar bor?", "To'y oshi necha pul?", "2 ta osh va 1 ta achichuk bering"]);
  if (!state.isRecording && !state.isSpeaking) {
    setOrbState("idle", "Men tinglashga tayyorman", "Mikrofon tugmasini bosing yoki yozing");
  }
  loadMyOrders();
}

async function confirmCurrentCart() {
  const res = await fetch(`/api/cart/${sessionId}/confirm?table_number=${state.tableNumber}`, { method: "POST" });
  if (res.ok) {
    const data = await res.json();
    recordPlacedOrder(data.order);
    showOrderModal(data.order);
    resetToNewChat({ keepTrackedOrders: true, stopSpeech: true });
  } else {
    const err = await res.json();
    alert(err.detail || "Tasdiqlashda xatolik");
  }
}

function showOrderModal(order) {
  el.modalOrderTitle.textContent = `Chek #${order.id}`;
  if (el.modalReceiptMeta) {
    el.modalReceiptMeta.innerHTML = "";
    const leftMeta = document.createElement("span");
    leftMeta.textContent = `Choyxona AI • ${order.table_number}-stol`;
    const rightMeta = document.createElement("span");
    rightMeta.textContent = order.created_at || new Date().toLocaleTimeString("uz-UZ", { hour: "2-digit", minute: "2-digit" });
    el.modalReceiptMeta.appendChild(leftMeta);
    el.modalReceiptMeta.appendChild(rightMeta);
  }

  if (el.modalReceiptItems) {
    el.modalReceiptItems.innerHTML = "";
    (order.items || []).forEach((item) => {
      const row = document.createElement("div");
      row.className = "receipt-row";

      const left = document.createElement("div");
      const nameDiv = document.createElement("div");
      nameDiv.className = "receipt-row-name";
      nameDiv.textContent = item.item_name;
      const subDiv = document.createElement("div");
      subDiv.className = "receipt-row-sub";
      subDiv.textContent = `${item.quantity} ta × ${formatUzs(item.unit_price)}`;
      left.appendChild(nameDiv);
      left.appendChild(subDiv);

      const amount = document.createElement("div");
      amount.className = "receipt-row-amount";
      amount.textContent = formatUzs(item.subtotal);

      row.appendChild(left);
      row.appendChild(amount);
      el.modalReceiptItems.appendChild(row);
    });
  }

  if (el.modalReceiptTotal) {
    const totalQty = (order.items || []).reduce((sum, item) => sum + Number(item.quantity || 0), 0);
    el.modalReceiptTotal.innerHTML = "";
    const labelSpan = document.createElement("span");
    labelSpan.textContent = `Jami (${totalQty} ta):`;
    const totalStrong = document.createElement("strong");
    totalStrong.textContent = formatUzs(order.total_amount);
    el.modalReceiptTotal.appendChild(labelSpan);
    el.modalReceiptTotal.appendChild(totalStrong);
  }

  if (el.modalReceiptEta) {
    const estMin = Number(order.estimated_minutes || 15);
    el.modalReceiptEta.textContent = `⏱ Taxminiy kelish vaqti: ~${estMin} daqiqa`;
  }

  el.modalOrderDetails.textContent = "Buyurtmangiz oshxonaga yuborildi. Vaqt tugagach yoki oshxona tayyorlagach ekranda xabar chiqadi!";
  el.orderModal.classList.remove("hidden");
}

async function loadSessionState() {
  const res = await fetch(`/api/chat/${encodeURIComponent(sessionId)}?table_number=${state.tableNumber}`);
  if (!res.ok) return;
  const data = await res.json();
  el.chatMessages.innerHTML = "";
  if (data.messages && data.messages.length > 0) {
    data.messages.forEach((m) => appendMessage(m.role, m.content));
  } else {
    appendMessage(
      "assistant",
      "Assalomu alaykum! Choyxona AI restoraniga xush kelibsiz. Menyudagi taomlar, narxlar, tarkibi haqida so'rashingiz yoki ovoz va matn orqali buyurtma berishingiz mumkin."
    );
  }
  renderCart(data.cart);
  (data.orders || []).forEach((o) => recordPlacedOrder(o));
  await loadMyOrders();
  renderSuggestions(["Menyuda nimalar bor?", "To'y oshi necha pul?", "2 ta osh va 1 ta achichuk bering"]);
}

// --- Hodisalar ---
el.tableSelect.value = String(state.tableNumber);
el.tableSelect.onchange = (e) => {
  state.tableNumber = Number(e.target.value);
  localStorage.setItem("choyxona_table_number", String(state.tableNumber));
};
el.langSelect.value = state.language;
el.langSelect.onchange = (e) => {
  state.language = e.target.value;
  localStorage.setItem("choyxona_lang", state.language);
};
el.voiceToggleBtn.onclick = () => {
  state.voiceEnabled = !state.voiceEnabled;
  el.voiceToggleBtn.classList.toggle("active", state.voiceEnabled);
  el.voiceToggleBtn.textContent = state.voiceEnabled ? "🔊 Ovoz: Yoqilgan" : "🔇 Ovoz: O'chiq";
  if (!state.voiceEnabled) {
    stopCurrentSpeech();
  }
};
el.newSessionBtn.onclick = () => {
  resetToNewChat({ keepTrackedOrders: false, stopSpeech: true });
};
el.micBtn.onclick = toggleMicrophone;
el.chatForm.onsubmit = (e) => {
  e.preventDefault();
  sendChatMessage(el.chatInput.value, false);
};
el.textOrderBtn.onclick = async () => {
  const txt = el.chatInput.value.trim();
  if (txt) {
    await sendChatMessage(txt, true);
  } else {
    await confirmCurrentCart();
  }
};
el.menuSearch.oninput = (e) => {
  state.searchQuery = e.target.value;
  renderMenu();
};
el.clearCartBtn.onclick = async () => {
  const res = await fetch(`/api/cart/${sessionId}?table_number=${state.tableNumber}`, { method: "DELETE" });
  renderCart(await res.json());
};
el.confirmOrderBtn.onclick = confirmCurrentCart;
el.closeModalBtn.onclick = () => el.orderModal.classList.add("hidden");

// Boshlang'ich yuklash va jonli status yangilash
loadMenu();
loadSessionState();
setInterval(loadMyOrders, 3000);
setInterval(tickOrderCountdowns, 1000);
