(function () {
  "use strict";

  const API_BASE = String(window.DRIVEE_API_BASE || "").replace(/\/$/, "");
  let currentState = null;
  let loadedShift = null;
  let acceptedOrders = new Set();

  async function request(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {"Content-Type": "application/json", ...(options.headers || {})}
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `Ошибка сервера: ${response.status}`);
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
    return currentState;
  }

  async function refreshState() {
    const result = await request("/api/simulator/state");
    currentState = result.state;
    return currentState;
  }

  window.DriveeAPI = {
    async listShifts() {
      const result = await request("/api/simulator/shifts");
      return result.shifts || [];
    },

    async loadShift(shiftId) {
      acceptedOrders.clear();
      const result = await request("/api/simulator/load", {
        method: "POST",
        body: JSON.stringify({shift_id: String(shiftId)})
      });
      loadedShift = String(shiftId);
      currentState = result.state;
      return currentState;
    },

    async getShift() {
      const state = await ensureShift();
      return {
        id: state.shiftId,
        driverId: state.driverId,
        start: state.startClock,
        end: state.clock,
        rides: null,
        earnings: null,
        idleMinutes: null,
        aiAdvice: "Итоги будут рассчитаны по доступным данным смены."
      };
    },

    async getRecommendations() {
      return request("/api/simulator/recommendations");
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
      const state = await request("/api/simulator/state").then(result => result.state);
      currentState = state;
      const recommendations = await request("/api/simulator/recommendations");
      return {
        snapshotTs: state.clock,
        driverZone: state.driverZone,
        radiusM: state.radiusM,
        orders: state.orders
          .filter(order => !acceptedOrders.has(String(order.id)) && !order.filtered)
          .map(mapOrder),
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
      const state = await request("/api/simulator/state").then(result => result.state);
      currentState = state;
      const notification = state.notification;
      if (!notification || acceptedOrders.has(String(notification.id))) {
        return {notification: null, hidden: [], ttlSeconds: 0};
      }
      const recommendations = await request("/api/simulator/recommendations");
      const scored = (recommendations.orders || []).find(item => String(item.id) === String(notification.id));
      if (!scored || !scored.recommend) return {notification: null, hidden: [], ttlSeconds: 0};
      return {
        notification: {
          orderId: notification.id,
          id: notification.id,
          sentAt: notification.sentAt,
          price: notification.passengerPrice,
          pickupM: notification.pickupM,
          fromZone: notification.fromZone,
          toZone: notification.toZone,
          tripDistanceM: notification.tripDistanceM,
          tripDurationS: notification.tripDurationS,
          driverZone: notification.driverZone,
          profitable: null,
          score: scored.score,
          recommendation: true
        },
        hidden: (state.orders || [])
          .filter(item => String(item.id) !== String(notification.id))
          .map(item => ({
            id: String(item.id),
            price: nullableNumber(item.passengerPrice),
            pickupM: nullableNumber(item.pickupM),
            canEvaluate: [item.passengerPrice, item.pickupM, item.tripDistanceM, item.tripDurationS].every(value => value !== null && value !== undefined)
          })),
        radiusM: state.radiusM,
        ttlSeconds: notification.ttlSeconds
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

    async askAssistant(command, realTs) {
      try {
        const data = await request("/api/simulator/command", {
          method: "POST",
          body: JSON.stringify({text: String(command || ""), real_ts: realTs || null})
        });
        currentState = await refreshState();
        if (["accept", "skip"].includes(data.intent) && data.orderId) {
          acceptedOrders.add(String(data.orderId));
        }
        return data;
      } catch (error) {
        return {intent: "offline", text: error.message};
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

    async resetFeed() {
      acceptedOrders.clear();
      currentState = null;
      loadedShift = null;
      return {ok: true};
    },

    async advance(seconds = 5) {
      const data = await request("/api/simulator/advance", {
        method: "POST",
        body: JSON.stringify({seconds})
      });
      currentState = data.state;
      return data.state;
    },

    async downloadLogs() {
      window.location.assign(`${API_BASE}/api/simulator/logs`);
    }
  };
})();
