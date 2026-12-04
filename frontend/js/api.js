(function () {
  "use strict";

  const API_BASE = String(window.DRIVEE_API_BASE || "").replace(/\/$/, "");
  let currentState = null;
  let currentRecommendations = null;
  let loadedShift = null;
  let acceptedOrders = new Set();
  let revealedOrders = new Set();

  function responseErrorMessage(data, status) {
    const detail = data?.detail ?? data?.message ?? data?.error;
    if (typeof detail === "string" && detail.trim()) return detail.trim();
    if (detail && typeof detail === "object") {
      const message = detail.message || detail.detail || detail.error_description;
      if (typeof message === "string" && message.trim()) {
        const statusHint = detail.provider_status ? ` (код провайдера: ${detail.provider_status})` : "";
        return message.trim() + statusHint;
      }
      const type = detail.error_type || detail.type;
      if (type) return `Ошибка сервера: ${String(type)} (HTTP ${status})`;
    }
    return `Ошибка сервера: HTTP ${status}`;
  }

  async function request(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {"Content-Type": "application/json", ...(options.headers || {})}
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(responseErrorMessage(data, response.status));
    return data;
  }

  function nullableNumber(value) {
    if (value === null || value === undefined || value === "") return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function mapOrder(order) {
    return {
      id: String(order.id),
      createdAt: order.createdAt,
      fromZone: order.fromZone,
      toZone: order.toZone,
      passengerPrice: nullableNumber(order.passengerPrice),
      recommendedPrice: nullableNumber(order.recommendedPrice),
      tripDistanceM: nullableNumber(order.tripDistanceM),
      tripDurationS: nullableNumber(order.tripDurationS),
      pickupM: nullableNumber(order.pickupM),
      payment: "Взять",
      filtered: Boolean(order.filtered)
    };
  }

  async function ensureShift() {
    if (currentState) return currentState;
    const result = await request("/api/simulator/shifts");
    if (!result.shifts.length) throw new Error("В CSV не найдены смены");
    loadedShift = result.shifts[0].shift_id;
    const loaded = await request("/api/simulator/load", {
      method: "POST",
      body: JSON.stringify({shift_id: loadedShift})
    });
    currentState = loaded.state;
    currentRecommendations = null;
    return currentState;
  }

  async function refreshState() {
    const result = await request("/api/simulator/state");
    currentState = result.state;
    currentRecommendations = null;
    return currentState;
  }

  async function loadRecommendations() {
    if (!currentRecommendations) {
      currentRecommendations = await request("/api/simulator/recommendations");
    }
    return currentRecommendations;
  }

  window.DriveeAPI = {
    async diagnostics() {
      return request("/api/simulator/diagnostics");
    },

    async uploadDataset(files, token) {
      const form = new FormData();
      Array.from(files || []).forEach(file => form.append("files", file, file.name));
      const response = await fetch(`${API_BASE}/api/dataset/upload`, {
        method: "POST",
        headers: {"X-Upload-Token": String(token || "")},
        body: form
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = data.detail;
        const message = typeof detail === "string"
          ? detail
          : detail?.message || JSON.stringify(detail || `Ошибка сервера: ${response.status}`);
        throw new Error(message);
      }
      currentState = null;
      currentRecommendations = null;
      loadedShift = null;
      acceptedOrders.clear();
      revealedOrders.clear();
      return data;
    },

    async aiStatus() {
      return request("/api/assistant/status");
    },

    async listShifts() {
      const result = await request("/api/simulator/shifts");
      return result.shifts || [];
    },

    async loadShift(shiftId) {
      acceptedOrders.clear();
      revealedOrders.clear();
      const result = await request("/api/simulator/load", {
        method: "POST",
        body: JSON.stringify({shift_id: String(shiftId)})
      });
      loadedShift = String(shiftId);
      currentState = result.state;
      currentRecommendations = null;
      return currentState;
    },

    async getShift() {
      await ensureShift();
      const summary = await request("/api/simulator/summary");
      return {
        id: summary.shiftId,
        start: summary.start,
        end: summary.end,
        rides: summary.rides,
        earnings: summary.earnings,
        workMinutes: summary.workMinutes,
        idleMinutes: summary.idleMinutes,
        aiAdvice: summary.advice
      };
    },

    async completeTrip(orderId, amount) {
      return request("/api/simulator/trip/complete", {
        method: "POST",
        body: JSON.stringify({
          order_id: String(orderId),
          amount: Number(amount),
          real_ts: new Date().toISOString()
        })
      });
    },

    async getRecommendations() {
      return loadRecommendations();
    },

    async logAssistantEvent(action, text, orderId, realTs, bid) {
      return request("/api/simulator/event", {
        method: "POST",
        body: JSON.stringify({
          action,
          text,
          order_id: orderId || null,
          real_ts: realTs || new Date().toISOString(),
          bid: bid ?? null
        })
      });
    },

    async getFeed() {
      await ensureShift();
      const state = currentState || await refreshState();
      const recommendations = await loadRecommendations();
      const recommendedIds = new Set(
        (recommendations.orders || [])
          .filter(order => order.recommend)
          .map(order => String(order.id))
      );
      const orders = state.orders
        .filter(order => !order.filtered && !acceptedOrders.has(String(order.id)))
        .map(mapOrder);
      const otherOrders = [];
      if (state.notification) {
        const notificationId = String(state.notification.id);
        const existsInFeed = state.orders.some(order => String(order.id) === notificationId);
        if (!existsInFeed && !state.notification.filtered && !recommendedIds.has(notificationId) && !acceptedOrders.has(notificationId) && !otherOrders.some(order => order.id === notificationId)) {
          otherOrders.push({
            id: notificationId,
            price: nullableNumber(state.notification.passengerPrice),
            pickupM: nullableNumber(state.notification.pickupM),
            filtered: Boolean(state.notification.filtered),
            canEvaluate: [state.notification.passengerPrice, state.notification.pickupM, state.notification.tripDistanceM, state.notification.tripDurationS].every(value => value !== null && value !== undefined),
            smartNotification: true
          });
        }
      }
      if (state.notification && !state.notification.filtered && revealedOrders.has(String(state.notification.id)) && !acceptedOrders.has(String(state.notification.id)) && !orders.some(order => order.id === String(state.notification.id))) {
        orders.push(mapOrder({...state.notification, id: String(state.notification.id)}));
      }
      return {
        snapshotTs: state.clock,
        driverZone: state.driverZone,
        radiusM: state.radiusM,
        orders,
        otherOrders,
        recommendation: recommendations.best,
        finished: Boolean(state.finished),
        fatigue: {active: false}
      };
    },

    async acceptOrder(orderId) {
      await request("/api/simulator/driver-event", {
        method: "POST",
        body: JSON.stringify({action: "accept", text: "Водитель принял заказ в симуляции", order_id: String(orderId), real_ts: new Date().toISOString()})
      });
      acceptedOrders.add(String(orderId));
      return {ok: true, orderId: String(orderId), simulated: true};
    },

    async getSmartNotification() {
      await ensureShift();
      const state = currentState || await refreshState();
      const notification = state.notification;
      const recommendations = await loadRecommendations();
      const scored = notification
        ? (recommendations.orders || []).find(item => String(item.id) === String(notification.id))
        : null;
      const activeNotification = notification
        && !acceptedOrders.has(String(notification.id))
        && scored?.recommend
        ? notification
        : null;
      const hiddenCandidates = [...(state.orders || [])];
      if (notification && !hiddenCandidates.some(item => String(item.id) === String(notification.id))) {
        hiddenCandidates.push(notification);
      }
      return {
        notification: activeNotification ? {
          orderId: activeNotification.id,
          id: activeNotification.id,
          sentAt: activeNotification.sentAt,
          price: activeNotification.passengerPrice,
          pickupM: activeNotification.pickupM,
          fromZone: activeNotification.fromZone,
          toZone: activeNotification.toZone,
          tripDistanceM: activeNotification.tripDistanceM,
          tripDurationS: activeNotification.tripDurationS,
          driverZone: activeNotification.driverZone,
          profitable: null,
          score: scored.score,
          recommendation: true
        } : null,
        hidden: hiddenCandidates
          .filter(item => !acceptedOrders.has(String(item.id)) && (!activeNotification || String(item.id) !== String(activeNotification.id)))
          .map(item => ({
            id: String(item.id),
            price: nullableNumber(item.passengerPrice),
            pickupM: nullableNumber(item.pickupM),
            filtered: Boolean(item.filtered),
            canEvaluate: [item.passengerPrice, item.pickupM, item.tripDistanceM, item.tripDurationS].every(value => value !== null && value !== undefined)
          })),
        radiusM: state.radiusM,
        ttlSeconds: activeNotification ? activeNotification.ttlSeconds : 0
      };
    },

    async acceptSmartOrder(orderId) {
      await request("/api/simulator/driver-event", {
        method: "POST",
        body: JSON.stringify({action: "accept", text: "Водитель принял смарт-предложение в симуляции", order_id: String(orderId), real_ts: new Date().toISOString()})
      });
      acceptedOrders.add(String(orderId));
      return {ok: true, orderId: String(orderId), simulated: true};
    },

    async skipOrder(orderId) {
      await request("/api/simulator/driver-event", {
        method: "POST",
        body: JSON.stringify({action: "skip", text: "Водитель пропустил заказ в симуляции", order_id: String(orderId), real_ts: new Date().toISOString()})
      });
      acceptedOrders.add(String(orderId));
      return {ok: true, orderId: String(orderId), simulated: true};
    },

    async recognizeSpeech(audioBlob) {
      const response = await fetch(`${API_BASE}/api/speech/recognize`, {
        method: "POST",
        headers: {"Content-Type": "audio/wav"},
        body: audioBlob
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = data.detail;
        throw new Error(typeof detail === "string" ? detail : detail?.message || `Ошибка распознавания: ${response.status}`);
      }
      return data.text || "";
    },

    async synthesizeSpeech(text) {
      const response = await fetch(`${API_BASE}/api/speech/synthesize`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text: String(text || "").slice(0, 1500)})
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        const detail = data.detail;
        throw new Error(typeof detail === "string" ? detail : "Не удалось синтезировать речь");
      }
      return response.blob();
    },

    async askAssistant(command, realTs) {
      try {
        const data = await request("/api/simulator/command", {
          method: "POST",
          body: JSON.stringify({text: String(command || ""), real_ts: realTs || null})
        });
        if (loadedShift) {
          await refreshState();
        } else {
          currentState = null;
          currentRecommendations = null;
        }
        if (data.intent === "filter") revealedOrders.clear();
        if (["accept", "skip"].includes(data.intent) && data.orderId) {
          acceptedOrders.add(String(data.orderId));
        }
        const plainText = typeof data.text === "string"
          ? data.text
          : typeof data.answer === "string"
            ? data.answer
            : "";
        if (!plainText) {
          throw new Error("Сервер вернул ответ без текстового поля. Проверьте журнал backend.");
        }
        return {...data, text: plainText};
      } catch (error) {
        const message = error instanceof Error && error.message
          ? error.message
          : "Не удалось связаться с ИИ-помощником.";
        return {intent: "offline", text: message};
      }
    },

    async scoreOrder(payload) {
      return request("/api/assistant/score-order", {
        method: "POST",
        body: JSON.stringify(payload)
      });
    },

    async getZoneRecommendations(payload) {
      return request("/api/assistant/zone-recommendations", {
        method: "POST",
        body: JSON.stringify(payload)
      });
    },

    async showOrder(orderId) {
      revealedOrders.add(String(orderId));
      return {ok: true, orderId: String(orderId)};
    },

    async resetFeed() {
      acceptedOrders.clear();
      revealedOrders.clear();
      currentState = null;
      currentRecommendations = null;
      loadedShift = null;
      return {ok: true};
    },

    async advance(seconds = 5) {
      const data = await request("/api/simulator/advance", {
        method: "POST",
        body: JSON.stringify({seconds})
      });
      currentState = data.state;
      currentRecommendations = null;
      return data.state;
    },

    async downloadLogs() {
      window.location.assign(`${API_BASE}/api/simulator/logs`);
    }
  };
})();
