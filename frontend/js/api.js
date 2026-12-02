(function () {
  "use strict";

  const demo = window.DRIVEE_DEMO;
  const acceptedOrders = new Set();

  const clone = (value) => JSON.parse(JSON.stringify(value));
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const rub = new Intl.NumberFormat("ru-RU");

  function answerFor(command) {
    const text = String(command || "").toLowerCase();

    if (text.includes("заработ") || text.includes("доход") || text.includes("сколько")) {
      const { earnings, rides } = demo.shift;
      const average = Math.round(earnings / rides);
      return {
        intent: "earnings",
        text: `За демо-смену ${rub.format(earnings)} ₽, ${rides} поездок. Средний чек — ${rub.format(average)} ₽.`,
      };
    }

    if (text.includes("где") && text.includes("заказ")) {
      const zone = demo.hotZone;
      return {
        intent: "hot-zone",
        text: `В зоне ${zone.zone} — ${zone.orders} заказов за 15 минут.`,
      };
    }

    if (text.includes("300")) {
      return {
        intent: "filter",
        text: "Запомнил: только от 300 ₽. Подобрал заказ рядом.",
      };
    }

    if (text.includes("3") && text.includes("км")) {
      return {
        intent: "filter",
        text: "Запомнил: не дальше 3 км. Подобрал заказ рядом.",
      };
    }

    if (text.includes("бери") || text.includes("принят") || text.includes("возьм")) {
      return { intent: "accept", text: "Принято. Заказ добавлен в смену." };
    }

    if (text.includes("пропусти")) {
      return { intent: "skip", text: "Пропустил. Следующий заказ уже в ленте." };
    }

    return {
      intent: "fallback",
      text: "Пока умею подсказать доход и горячую зону.",
    };
  }

  window.DriveeAPI = {
    /** Возвращает сводку демо-смены. */
    async getShift() {
      await wait(60);
      return clone(demo.shift);
    },

    /** Возвращает снимок ленты. Позже: GET /api/shifts/:id/feed*/
    async getFeed() {
      await wait(140);
      const feed = clone(demo.feed);
      feed.orders = feed.orders.filter((order) => !acceptedOrders.has(order.id));
      return feed;
    },

    /** Принимает заказ. Позже: POST /api/orders/:id/accept */
    async acceptOrder(orderId) {
      await wait(420);
      acceptedOrders.add(String(orderId));
      return { ok: true, orderId: String(orderId) };
    },

    /** Умное уведомление для текущей смены. Позже: GET /api/shifts/:id/smart */
    async getSmartNotification() {
      await wait(120);
      return clone(demo.smart);
    },

    /** Принимает предложение из умного уведомления. Позже: POST /api/smart/:orderId/accept */
    async acceptSmartOrder(orderId) {
      await wait(420);
      acceptedOrders.add(String(orderId));
      return { ok: true, orderId: String(orderId) };
    },

    /** Пропускает заказ. Позже: POST /api/orders/:id/skip */
    async skipOrder(orderId) {
      await wait(220);
      acceptedOrders.add(String(orderId));
      return { ok: true, orderId: String(orderId) };
    },

    /** Демо-ответ ассистента. Позже: настоящий STT + LLM + запись в log.csv. */
    async askAssistant(command) {
      await wait(520);
      return answerFor(command);
    },

    /** Используется на стартовом экране для повторного воспроизведения той же фейковой смены. */
    async resetFeed() {
      acceptedOrders.clear();
      return { ok: true };
    },
  };
})();
