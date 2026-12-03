(function () {
  "use strict";

  const demo = window.DRIVEE_DEMO;
  const acceptedOrders = new Set();
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const rub = new Intl.NumberFormat("ru-RU");
  const API_BASE = String(window.DRIVEE_API_BASE || "").replace(/\/$/, "");

  async function request(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {})
      }
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `Ошибка сервера: ${response.status}`);
    }
    return data;
  }

  function answerFor(command) {
    const text = String(command || "").toLowerCase();
    if (text.includes("заработ") || text.includes("доход") || text.includes("сколько")) {
      const { earnings, rides } = demo.shift;
      const average = rides ? Math.round(earnings / rides) : 0;
      return {
        intent: "earnings",
        text: `За демо-смену ${rub.format(earnings)} ₽, ${rides} поездок. Средний чек — ${rub.format(average)} ₽.`
      };
    }
    if (text.includes("где") && text.includes("заказ")) {
      const zone = demo.hotZone;
      return { intent: "hot-zone", text: `В зоне ${zone.zone} — ${zone.orders} заказов за 15 минут.` };
    }
    if (text.includes("300")) {
      return { intent: "filter", text: "Запомнил: только от 300 ₽. Подобрал заказ рядом." };
    }
    if (text.includes("3") && text.includes("км")) {
      return { intent: "filter", text: "Запомнил: не дальше 3 км. Подобрал заказ рядом." };
    }
    if (text.includes("бери") || text.includes("принят") || text.includes("возьм")) {
      return { intent: "accept", text: "Команда распознана. Для принятия заказа требуется подключение к источнику заказов." };
    }
    if (text.includes("пропусти")) {
      return { intent: "skip", text: "Команда распознана. Для пропуска требуется подключение к источнику заказов." };
    }
    return { intent: "fallback", text: "Сформулируй вопрос о заказе, доходе или спросе по зонам." };
  }

  window.DriveeAPI = {
    async getShift() {
      await wait(60);
      return clone(demo.shift);
    },

    async getFeed() {
      await wait(140);
      const feed = clone(demo.feed);
      feed.orders = feed.orders.filter((order) => !acceptedOrders.has(String(order.id)));
      return feed;
    },

    async acceptOrder(orderId) {
      await wait(120);
      acceptedOrders.add(String(orderId));
      return { ok: true, orderId: String(orderId), demo: true };
    },

    async getSmartNotification() {
      await wait(120);
      return clone(demo.smart);
    },

    async acceptSmartOrder(orderId) {
      await wait(120);
      acceptedOrders.add(String(orderId));
      return { ok: true, orderId: String(orderId), demo: true };
    },

    async skipOrder(orderId) {
      await wait(100);
      acceptedOrders.add(String(orderId));
      return { ok: true, orderId: String(orderId), demo: true };
    },

    async askAssistant(command) {
      const message = String(command || "").trim();
      if (!message) return { intent: "fallback", text: "Скажи, чем помочь." };
      try {
        const data = await request("/api/assistant/message", {
          method: "POST",
          body: JSON.stringify({ message })
        });
        return { intent: "assistant", text: data.answer || "Получен пустой ответ." };
      } catch (error) {
        return {
          intent: "offline",
          text: `Не удалось связаться с ИИ-сервером: ${error.message}. Проверь запуск backend и адрес API.`
        };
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
      return { ok: true };
    }
  };
})();
