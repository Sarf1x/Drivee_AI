/*
  Симулятор смены Drivee — логика интерфейса
*/

(function () {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const ROUTES = ["start", "orders", "income", "smart", "trip", "summary"];
  const TITLES = {
    start: "Drivee — начало смены",
    orders: "Drivee — лента заказов",
    income: "Drivee — доходы",
    smart: "Drivee — смарт-уведомление",
    trip: "Drivee — поездка",
    summary: "Drivee — итоги смены",
  };

  const screens = new Map(
    $$(".screen").map((screen) => [screen.dataset.screen, screen])
  );

  const state = {
    feedLoaded: false,
    loadingFeed: false,
    lastFeedRenderKey: null,
    feed: null,
    orders: [],
    fatigueSnoozedUntil: 0,
    announcedOrderIds: new Set(),
    fatigueTimer: null,
    voiceBusy: false,
    recognition: null,
    voiceAudio: null,
    voiceTimer: null,
    simulationTimer: null,
    simulationBusy: false,
    currentRoute: null,
    activeTrip: null,
    today: null,
    smart: {
      data: null,
      loading: false,
      empty: false,
      expanded: false,
      expired: false,
      timeLeft: 6,
      timer: null,
      currentId: null,
      displayedIds: new Set(),
    },
  };

  const rub = new Intl.NumberFormat("ru-RU");

  const els = {
    startShift: $("#start-shift"),
    shiftSelect: $("#shift-select"),
    csvDiagnostics: $("#csv-diagnostics"),
    csvUploadFiles: $("#csv-upload-files"),
    csvUploadToken: $("#csv-upload-token"),
    csvUploadSubmit: $("#csv-upload-submit"),
    csvUploadStatus: $("#csv-upload-status"),
    openDetails: $("#open-details"),
    orderList: $("#order-list"),
    feedScroll: $("#feed-scroll"),
    feedEmpty: $("#feed-empty"),
    feedFoot: $("#feed-foot"),
    openOtherOrders: $("#open-other-orders"),
    openOtherOrdersLabel: $("#open-other-orders-label"),
    incomeAmount: $("#income-amount"),
    incomeRides: $("#income-rides"),
    incomeHours: $("#income-hours"),
    openSummary: $("#open-summary"),
    incomeDetails: $("#income-details"),
    tripPrice: $("#trip-price"),
    tripRoute: $("#trip-route"),
    tripPickup: $("#trip-pickup"),
    tripDuration: $("#trip-duration"),
    finishTrip: $("#finish-trip"),
    summaryEarnings: $("#summary-earnings"),
    summaryRides: $("#summary-rides"),
    summaryWork: $("#summary-work"),
    summaryIdle: $("#summary-idle"),
    summaryAdvice: $("#summary-advice"),
    closeShift: $("#close-shift"),
    downloadLog: $("#download-log"),
    summaryDetails: $("#summary-details"),
    smartTitle: $("#smart-title"),
    smartSubtitle: $("#smart-subtitle"),
    smartMascot: $("#smart-mascot"),
    smartBubble: $("#smart-bubble"),
    smartFound: $("#smart-found"),
    smartEmpty: $("#smart-empty"),
    smartPrice: $("#smart-price"),
    smartRoute: $("#smart-route"),
    smartPickup: $("#smart-pickup"),
    smartDuration: $("#smart-duration"),
    smartTimerText: $("#smart-timer"),
    smartProgress: $("#smart-progress-fill"),
    smartAccept: $("#smart-accept"),
    smartSkip: $("#smart-skip"),
    smartBid: $("#smart-bid"),
    smartReset: $("#smart-reset"),
    smartNote: $("#smart-note"),
    smartScroll: $("#smart-scroll"),
    hiddenToggle: $("#hidden-toggle"),
    hiddenToggleLabel: $("#hidden-toggle-label"),
    hiddenOrders: $("#hidden-orders"),
    hiddenOrdersList: $("#hidden-orders-list"),
    hiddenCollapse: $("#hidden-collapse"),
    voiceOpenSmart: $("#voice-open-smart"),
    toast: $("#toast"),
    detailsOverlay: $("#details-overlay"),
    voiceOverlay: $("#voice-overlay"),
    voiceSheet: $(".sheet--voice"),
    voiceTitle: $("#voice-title"),
    voiceSub: $("#voice-sub"),
    voiceState: $("#voice-state"),
    voiceResult: $("#voice-result"),
    voiceSaid: $("#voice-said"),
    voiceAnswerText: $("#voice-answer-text"),
    voiceMic: $("#voice-mic"),
    voiceAgain: $("#voice-again"),
    voiceChips: $("#voice-chips"),
    voiceManualForm: $("#voice-manual-form"),
    voiceManualInput: $("#voice-manual-input"),
  };


  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (char) => {
      return {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;",
      }[char];
    });
  }

  function formatInteger(value) {
    if (value === null || value === undefined || value === "" || !Number.isFinite(Number(value))) return "—";
    return rub.format(Number(value)).replace(/\u00A0/g, " ");
  }

  function formatRating(value) {
    return Number(value).toFixed(1).replace(".", ",");
  }

  function formatDistance(meters) {
    const value = Number(meters);
    if (!Number.isFinite(value) || value <= 0) return "~— м";
    if (value < 1000) return `~${Math.round(value)} м`;
    if (value < 10000) {
      return `~${(value / 1000).toFixed(1).replace(".", ",")} км`;
    }
    return `~${Math.round(value / 1000)} км`;
  }

  function zoneLabel(zone) {
    if (zone === "other") return "Другие зоны";
    if (zone === undefined || zone === null || zone === "") return "Зона неизвестна";
    return `Зона ${zone}`;
  }

  function formatDistancePlain(meters) {
    return formatDistance(meters).replace(/^~/, "");
  }

  function formatMinutes(seconds) {
    const value = Number(seconds);
    if (seconds === null || seconds === undefined || seconds === "" || !Number.isFinite(value) || value <= 0) return "—";
    const minutes = Math.max(1, Math.round(value / 60));
    return `${minutes} мин в пути`;
  }

  function formatHoursMinutes(minutes) {
    const total = Math.max(0, Math.round(Number(minutes) || 0));
    const hours = Math.floor(total / 60);
    const rest = total % 60;
    return `${hours} ч ${rest} м`;
  }

  function formatTimer(seconds) {
    return `00:${String(Math.max(0, Number(seconds))).padStart(2, "0")}`;
  }

  function pluralOrders(count) {
    const mod10 = count % 10;
    const mod100 = count % 100;
    if (mod10 === 1 && mod100 !== 11) return "заказ";
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "заказа";
    return "заказов";
  }

  function parseDate(value) {
    const match = String(value).match(
      /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/
    );
    if (!match) return new Date(value);
    return new Date(
      Number(match[1]),
      Number(match[2]) - 1,
      Number(match[3]),
      Number(match[4]),
      Number(match[5]),
      Number(match[6] || 0)
    );
  }



  function renderOrderCard(order, index) {
    const hasRating = order.rating !== undefined && order.rating !== null;
    const hasRatingCount =
      order.ratingCount !== undefined && order.ratingCount !== null;
    const payment = order.payment || "Перевод";

    const ratingMarkup = hasRating
      ? `<span class="rating">
           <svg class="icon" aria-hidden="true"><use href="#i-star"/></svg>${formatRating(
             order.rating
           )}${
          hasRatingCount
            ? `<span class="rating-count">(${escapeHtml(
                order.ratingCount
              )})</span>`
            : ""
        }
         </span>`
      : '<span class="rating rating--muted">Рейтинг не указан</span>';

    const label = `Взять заказ: ${zoneLabel(order.fromZone)} — ${zoneLabel(
      order.toZone
    )}, ${formatInteger(order.passengerPrice)} ₽, ${payment}`;

    return `
      <li class="order-card" data-order-id="${escapeHtml(order.id)}" style="--i:${Math.min(index, 10)}">
        <div class="order-main">
          <div class="order-top">
            <span class="passenger">${escapeHtml(order.passenger || "Пассажир")}</span>
            ${ratingMarkup}
            <span class="order-actual">актуален</span>
          </div>
          <div class="order-route">
            <span>${escapeHtml(zoneLabel(order.fromZone))}</span>
            <svg class="icon" aria-hidden="true"><use href="#i-arrow"/></svg>
            <span>${escapeHtml(zoneLabel(order.toZone))}</span>
          </div>
          <div class="order-bottom">
            <span class="price">${formatInteger(order.passengerPrice)}</span><span class="price__currency">₽</span>
            <span class="pickup">${formatDistance(order.pickupM)}</span>
          </div>
        </div>
        <button class="order-action" type="button" data-action="accept" aria-label="${escapeHtml(
          label
        )}">${escapeHtml(payment)}</button>
      </li>
    `;
  }

  function renderFatigueWarning(fatigue) {
    const message =
      fatigue.message ||
      `Ты работаешь уже ${fatigue.hours || 6} часов!`;
    const hint = fatigue.hint || "Рядом есть место для отдыха";

    return `
      <li class="fatigue-warning" id="fatigue-warning">
        <p class="fatigue-warning__title">Предупреждение!</p>
        <div class="fatigue-warning__row">
          <div class="mascot mascot--warning fatigue-warning__mascot" aria-hidden="true"></div>
          <div class="fatigue-warning__bubble">
            <strong>${escapeHtml(message)}</strong>
            <span>${escapeHtml(hint)}</span>
          </div>
        </div>
        <button class="fatigue-warning__snooze" type="button" data-fatigue-snooze>Напомнить позже</button>
      </li>
    `;
  }

  function fatigueIsSnoozed() {
    return Date.now() < state.fatigueSnoozedUntil;
  }

  function snoozeFatigue() {
    const warning = document.getElementById("fatigue-warning");
    if (warning) {
      warning.classList.add("is-leaving");
      window.setTimeout(() => warning.remove(), 240);
    }

    state.fatigueSnoozedUntil = Date.now() + 60_000;
    window.clearTimeout(state.fatigueTimer);
    state.fatigueTimer = window.setTimeout(() => {
      state.fatigueSnoozedUntil = 0;
      if (routeFromHash() === "orders" && state.orders.length > 0) {
        renderFeed();
      }
    }, 60_000);
  }

  function renderFeed() {
    const feed = state.feed;
    if (!feed) return;

    const cards = state.orders.map((order, index) =>
      renderOrderCard(order, index)
    );

    if (
      feed.fatigue?.active &&
      state.orders.length > 0 &&
      !fatigueIsSnoozed()
    ) {
      cards.splice(
        Math.min(4, cards.length),
        0,
        renderFatigueWarning(feed.fatigue)
      );
    }

    els.orderList.innerHTML = cards.join("");

    syncFeedEmpty();
  }

  function syncFeedEmpty() {
    const isEmpty = state.orders.length === 0;
    els.feedEmpty.hidden = !isEmpty;
    els.feedFoot.hidden = isEmpty;
    if (isEmpty) els.orderList.innerHTML = "";
  }

  function startSimulationClock() {
    window.clearInterval(state.simulationTimer);
    state.simulationTimer = window.setInterval(async () => {
      if (!state.feedLoaded || state.currentRoute === "start" || state.simulationBusy) return;
      state.simulationBusy = true;
      try {
        const tick = await window.DriveeAPI.advance(1);
        await loadFeed();
        if (tick.finished) {
          window.clearInterval(state.simulationTimer);
          state.simulationTimer = null;
          showToast("Фрагмент смены завершён");
          return;
        }
        const smart = await window.DriveeAPI.getSmartNotification();
        if (smart?.notification) {
          const smartId = String(smart.notification.id || smart.notification.orderId);
          const smartEventId = `${smartId}:${smart.notification.sentAt || ""}`;
          if (smartEventId !== state.smart.currentId) {
            state.smart.currentId = smartEventId;
            state.smart.expired = false;
          }
          state.smart.data = smart;
          state.smart.empty = false;
          if (state.currentRoute !== "trip") {
            announceRecommendation(smart.notification);
            if (state.currentRoute === "orders" && !state.smart.displayedIds.has(smartEventId)) {
              state.smart.displayedIds.add(smartEventId);
              await openSmart();
            }
          }
        } else if (state.smart.data?.notification) {
          state.smart.data = smart;
          state.smart.currentId = null;
          state.smart.empty = true;
          state.smart.expired = true;
          stopSmartTimer();
          if (state.currentRoute === "smart") {
            navigate("orders");
            showToast("Время предложения истекло");
          }
        } else {
          state.smart.data = smart;
        }
      } catch (error) {
        window.clearInterval(state.simulationTimer);
        state.simulationTimer = null;
        showToast("Симуляция смены завершена или недоступна");
      } finally {
        state.simulationBusy = false;
      }
    }, 1000);
  }

  function announceRecommendation(order) {
    const orderId = String(order?.id ?? order?.orderId ?? "");
    if (!orderId || state.announcedOrderIds.has(orderId) || state.currentRoute === "trip") return;
    state.announcedOrderIds.add(orderId);

    const price = order.passengerPrice ?? order.price;
    const pickup = order.pickupM;
    const announceText = `Заказ ${formatInteger(price)} рублей, подача ${formatDistancePlain(pickup)}.`;
    const recommendText = "Рекомендую взять.";
    const phrase = `${announceText} ${recommendText}`;
    showToast(phrase);

    const logStart = async (realTs) => {
      await window.DriveeAPI.logAssistantEvent("announce", announceText, orderId, realTs);
      await window.DriveeAPI.logAssistantEvent("recommend", recommendText, orderId, realTs);
    };

    logStart(new Date().toISOString()).catch(() => {});
  }

  async function loadFeed(options = {}) {
    if (state.loadingFeed) return;
    state.loadingFeed = true;

    if (options.reset) {
      await window.DriveeAPI.resetFeed();
      state.lastFeedRenderKey = null;
      state.announcedOrderIds.clear();
    }

    try {
      const feed = await window.DriveeAPI.getFeed();
      const nextOrders = feed.orders.slice();
      const renderKey = JSON.stringify({orders: nextOrders, fatigue: feed.fatigue});
      state.feed = feed;
      state.orders = nextOrders;
      const otherCount = (feed.otherOrders || []).length;
      els.openOtherOrders.hidden = otherCount === 0;
      els.openOtherOrdersLabel.textContent = `Показать другие предложения · ${otherCount}`;
      state.feedLoaded = true;
      if (state.today?.startedAt) {
        const currentTime = parseDate(feed.snapshotTs).getTime();
        state.today.workMinutes = Math.max(0, Math.round((currentTime - state.today.startedAt) / 60000));
        renderShiftNumbers();
      }
      if (renderKey !== state.lastFeedRenderKey) {
        renderFeed();
        state.lastFeedRenderKey = renderKey;
      }
      if (feed.recommendation) announceRecommendation(feed.recommendation);
    } catch (error) {
      console.error("Feed loading failed:", error);
      showToast("Не удалось загрузить ленту заказов");
    } finally {
      state.loadingFeed = false;
    }
  }

  async function acceptOrder(orderId, button) {
    const order = state.orders.find((item) => String(item.id) === String(orderId));
    if (!order || button.disabled) return;

    button.disabled = true;
    button.classList.add("is-busy");
    button.textContent = "Берём…";

    try {
      await window.DriveeAPI.acceptOrder(orderId);

      button.classList.remove("is-busy");
      button.classList.add("is-accepted");
      button.textContent = "Принят";

      showToast(
        `Заказ принят · ${zoneLabel(order.fromZone)} → ${zoneLabel(order.toZone)}`
      );

      window.setTimeout(() => {
        if (state.currentRoute === "orders") startTrip(order);
      }, 650);

      window.setTimeout(() => {
        const card = button.closest(".order-card");
        if (!card) return;
        card.classList.add("is-leaving");
        window.setTimeout(() => {
          card.remove();
          state.orders = state.orders.filter(
            (item) => String(item.id) !== String(orderId)
          );
          syncFeedEmpty();
        }, 300);
      }, 620);
    } catch (error) {
      console.error("Accept failed:", error);
      button.disabled = false;
      button.classList.remove("is-busy");
      button.textContent = order.payment;
      showToast("Не получилось принять заказ, попробуйте ещё раз");
    }
  }



  function normalizeTrip(source) {
    return {
      id: String(source.id ?? source.orderId ?? ""),
      price: source.passengerPrice ?? source.price ?? null,
      fromZone: source.fromZone,
      toZone: source.toZone,
      pickupM: source.pickupM ?? null,
      tripDurationS: source.tripDurationS ?? null,
    };
  }

  function renderTrip() {
    const trip = state.activeTrip;
    if (!trip) return;

    els.tripPrice.textContent = formatInteger(trip.price);
    els.tripRoute.textContent = `${zoneLabel(trip.fromZone)} – ${zoneLabel(
      trip.toZone
    )}`;
    els.tripPickup.textContent = formatDistancePlain(trip.pickupM);
    els.tripDuration.textContent = formatMinutes(trip.tripDurationS);
  }

  function startTrip(source) {
    state.activeTrip = normalizeTrip(source);
    renderTrip();
    navigate("trip");
  }

  async function ensureActiveTrip() {
    if (state.activeTrip) {
      renderTrip();
      return state.activeTrip;
    }

    const smart = await ensureSmartData();
    if (smart?.notification) {
      state.activeTrip = normalizeTrip(smart.notification);
      renderTrip();
    }
    return state.activeTrip;
  }

  async function finishTrip() {
    const completed = state.activeTrip;
    if (!completed) return;

    const amount = Number(completed.price);
    if (!completed.id || completed.price == null || !Number.isFinite(amount) || amount < 0) {
      showToast("Не удалось определить заказ или сумму поездки");
      return;
    }

    if (els.finishTrip) els.finishTrip.disabled = true;
    try {
      await window.DriveeAPI.completeTrip(completed.id, amount);
      state.activeTrip = null;
      await loadShiftSummary();
      await loadFeed();
      navigate("orders");
      showToast("Поездка завершена. Выплата учтена в итогах смены.");
    } catch (error) {
      showToast(error.message || "Не удалось сохранить завершение поездки");
    } finally {
      if (els.finishTrip) els.finishTrip.disabled = false;
    }
  }

  function openSummary() {
    navigate("summary");
  }

  function closeShift() {
    window.clearInterval(state.simulationTimer);
    state.simulationTimer = null;
    state.activeTrip = null;
    stopSmartTimer();
    navigate("start");
    showToast("Смена закрыта");
  }



  let smartRequest = null;

  async function ensureSmartData() {
    if (state.smart.data) return state.smart.data;

    if (!smartRequest) {
      smartRequest = window.DriveeAPI.getSmartNotification()
        .then((data) => {
          state.smart.data = data;
          return data;
        })
        .catch((error) => {
          console.error("Smart notification loading failed:", error);
          showToast("Не удалось загрузить смарт-уведомление");
          return null;
        })
        .finally(() => {
          smartRequest = null;
        });
    }

    return smartRequest;
  }

  function renderHiddenOrders() {
    const data = state.smart.data;
    if (!data) return;

    const hidden = data.hidden || [];
    els.hiddenToggleLabel.textContent = `Показать ещё ${hidden.length} ${pluralOrders(
      hidden.length
    )}`;

    els.hiddenOrdersList.innerHTML = hidden
      .map(
        (order) => `
          <li class="hidden-order">
            <div class="hidden-order__info">
              <strong class="hidden-order__price">${formatInteger(order.price)} ₽</strong>
              <span class="hidden-order__pickup">Подача по прямой ${formatDistancePlain(
                order.pickupM
              )}</span>
              ${order.canEvaluate === false ? '<span class="hidden-order__pickup">Недостаточно данных для оценки</span>' : ""}
            </div>
            <button class="hidden-order__show" type="button" data-hidden-show="${escapeHtml(
              order.id
            )}">Показать</button>
          </li>
        `
      )
      .join("");

    const expanded = state.smart.expanded;
    els.hiddenToggle.hidden = expanded || hidden.length === 0;
    els.hiddenOrders.hidden = !expanded || hidden.length === 0;
    els.hiddenToggle.setAttribute("aria-expanded", expanded ? "true" : "false");
  }

  function updateSmartTimer() {
    const ttl = state.smart.data?.ttlSeconds || 6;
    const left = Math.max(0, state.smart.timeLeft);
    els.smartTimerText.textContent = formatTimer(left);
    els.smartProgress.style.width = `${(left / ttl) * 100}%`;
  }

  function startSmartTimer() {
    window.clearInterval(state.smart.timer);
    state.smart.timer = null;

    const data = state.smart.data;
    if (!data || state.smart.empty || state.smart.expired) return;

    state.smart.timeLeft = data.ttlSeconds || 6;
    updateSmartTimer();

    state.smart.timer = window.setInterval(() => {
      state.smart.timeLeft = Math.max(0, state.smart.timeLeft - 1);
      updateSmartTimer();
      if (state.smart.timeLeft === 0) {
        window.clearInterval(state.smart.timer);
        state.smart.timer = null;
        expireSmartNotification();
      }
    }, 1000);
  }

  function expireSmartNotification() {
    stopSmartTimer();
    if (routeFromHash() !== "smart" || state.smart.empty) return;

    state.smart.expired = true;
    if (!overlays.voice.element.hidden) closeOverlay("voice");
    navigate("orders");
    showToast("Время вышло — заказ больше недоступен");
  }

  function stopSmartTimer() {
    window.clearInterval(state.smart.timer);
    state.smart.timer = null;
  }

  function renderSmart() {
    const data = state.smart.data;
    if (!data) return;

    const notification = data.notification;
    const empty = state.smart.empty;
    const hiddenCount = (data.hidden || []).length;

    els.smartTitle.textContent = empty
      ? "Другие заказы рядом"
      : "Заказы рядом";
    els.smartSubtitle.hidden = empty;
    const radiusKm = Number(data.radiusM) / 1000;
    els.smartSubtitle.textContent = Number.isFinite(radiusKm) && radiusKm > 0
      ? `В радиусе ${Math.round(radiusKm)} км`
      : "Радиус неизвестен";

    els.smartMascot.className = `mascot smart-intro__mascot ${
      empty ? "mascot--sad" : "mascot--listening"
    }`;
    els.smartBubble.textContent = empty
      ? hiddenCount ? "Подходящего уведомления сейчас нет. Остальные заказы можно открыть ниже." : "Заказов для показа сейчас нет."
      : "Нашёл подходящий заказ по оценке Drivee Score";

    els.smartFound.hidden = empty;
    els.smartEmpty.hidden = !empty;
    els.smartNote.hidden = empty;

    if (!empty && notification) {
      els.smartPrice.textContent = formatInteger(notification.price);
      els.smartRoute.textContent = `${zoneLabel(notification.fromZone)} – ${zoneLabel(
        notification.toZone
      )}`;
      els.smartPickup.textContent = formatDistancePlain(notification.pickupM);
      els.smartDuration.textContent = formatMinutes(notification.tripDurationS);
      els.smartAccept.textContent = `Принять за ${formatInteger(notification.price)} ₽`;
      els.smartAccept.disabled = false;
    }

    renderHiddenOrders();
  }

  function setSmartEmpty(empty) {
    state.smart.empty = empty;
    state.smart.expanded = false;
    renderSmart();

    if (routeFromHash() === "smart") {
      if (empty) {
        stopSmartTimer();
      } else {
        startSmartTimer();
      }
      els.smartScroll.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function toggleHiddenOrders(expanded) {
    state.smart.expanded = expanded;
    renderSmart();

    window.requestAnimationFrame(() => {
      if (expanded) {
        els.smartScroll.scrollTo({
          top: els.smartScroll.scrollHeight,
          behavior: "smooth",
        });
      } else {
        els.smartScroll.scrollTo({ top: 0, behavior: "smooth" });
      }
    });
  }

  async function openSmart(options = {}) {
    let data;
    try {
      data = await window.DriveeAPI.getSmartNotification();
      state.smart.data = data;
    } catch (error) {
      showToast("Не удалось загрузить другие предложения");
      return;
    }
    if (!data) return;

    state.smart.empty = Boolean(options.empty || !data.notification);
    state.smart.expanded = false;
    state.smart.expired = false;
    state.smart.timeLeft = data.ttlSeconds || 6;
    renderSmart();

    navigate("smart");
    if (state.smart.empty) {
      stopSmartTimer();
    } else {
      startSmartTimer();
    }
    showToast(state.smart.empty ? "Подходящих предложений сейчас нет" : "Помощник подобрал заказ рядом");
  }

  async function acceptSmartOffer() {
    const notification = state.smart.data?.notification;
    if (!notification || els.smartAccept.disabled) return;

    els.smartAccept.disabled = true;
    els.smartAccept.textContent = "Принимаем…";

    try {
      await window.DriveeAPI.acceptSmartOrder(notification.orderId);
      stopSmartTimer();
      showToast(`Заказ принят · ${formatInteger(notification.price)} ₽`);
      window.setTimeout(() => {
        if (state.currentRoute === "smart") startTrip(notification);
      }, 550);
    } catch (error) {
      console.error("Smart accept failed:", error);
      els.smartAccept.disabled = false;
      els.smartAccept.textContent = `Принять за ${formatInteger(
        notification.price
      )} ₽`;
      showToast("Не получилось принять заказ");
    }
  }

  async function skipSmartOffer() {
    const notification = state.smart.data?.notification;
    if (notification) {
      try {
        await window.DriveeAPI.skipOrder(notification.orderId || notification.id);
      } catch (error) {
        showToast("Не удалось записать пропуск заказа");
        return;
      }
    }
    state.smart.empty = true;
    state.smart.expanded = false;
    stopSmartTimer();
    renderSmart();
    showToast("Заказ пропущен");
    window.DriveeAPI.logAssistantEvent("info", "Заказ пропущен.", notification?.orderId || notification?.id, new Date().toISOString()).catch(() => {});
    els.smartScroll.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function resetSmartFilters() {
    const spokenAt = new Date().toISOString();
    const result = await window.DriveeAPI.askAssistant("сбрось фильтры", spokenAt);
    state.smart.empty = false;
    state.smart.expanded = false;
    state.smart.data = null;
    stopSmartTimer();
    await loadFeed();
    if (state.currentRoute === "smart") navigate("orders");
    showToast(result.text || "Ограничения сброшены");
    window.DriveeAPI.logAssistantEvent(
      "info",
      result.text || "Ограничения сброшены",
      null,
      new Date().toISOString()
    ).catch(() => {});
  }


  function renderShiftNumbers() {
    const today = state.today;
    if (!today) return;

    els.incomeAmount.textContent = today.earnings == null ? "—" : formatInteger(today.earnings);
    els.incomeRides.textContent = today.rides == null ? "—" : String(today.rides);
    els.incomeHours.textContent = today.workMinutes == null ? "—" : formatHoursMinutes(today.workMinutes);

    els.summaryEarnings.textContent = today.earnings == null ? "—" : formatInteger(today.earnings);
    els.summaryRides.textContent = today.rides == null ? "—" : String(today.rides);
    els.summaryWork.textContent = today.workMinutes == null ? "—" : formatHoursMinutes(today.workMinutes);
    els.summaryIdle.textContent = today.idleMinutes == null ? "—" : formatHoursMinutes(today.idleMinutes);
    els.summaryAdvice.textContent = today.advice;
  }

  async function loadShiftSummary() {
    try {
      const shift = await window.DriveeAPI.getShift();
      const start = parseDate(shift.start);
      const end = parseDate(shift.end);
      const minutes = Math.max(0, Math.round((end - start) / 60000));

      state.today = {
        earnings: shift.earnings == null ? null : Number(shift.earnings),
        rides: shift.rides == null ? null : Number(shift.rides),
        workMinutes: Number.isFinite(minutes) ? minutes : null,
        startedAt: start.getTime(),
        idleMinutes: shift.idleMinutes == null ? null : Number(shift.idleMinutes),
        advice:
          shift.aiAdvice ||
          "Совет пока недоступен: в доступных данных нет оснований для расчёта.",
      };

      renderShiftNumbers();
    } catch (error) {
      console.error("Shift loading failed:", error);
    }
  }


  function routeFromHash() {
    const route = window.location.hash.replace(/^#\/?/, "");
    return ROUTES.includes(route) ? route : "start";
  }

  function applyRoute() {
    const route = routeFromHash();
    let tabRoute = route;
    if (route === "smart" || route === "trip") {
      tabRoute = "orders";
    } else if (route === "summary") {
      tabRoute = "income";
    }

    if (route === "smart" && state.smart.expired) {
      navigate("orders");
      showToast("Время вышло — заказ больше недоступен");
      return;
    }

    screens.forEach((screen, name) => {
      screen.hidden = name !== route;
    });

    $$(".tab").forEach((tab) => {
      const isActive = tab.dataset.route === tabRoute;
      tab.classList.toggle("tab--active", isActive);
      if (isActive) {
        tab.setAttribute("aria-current", "page");
      } else {
        tab.removeAttribute("aria-current");
      }
    });

    if (route === "smart") {
      if (state.currentRoute !== "smart") {
        ensureSmartData().then((data) => {
          if (!data || routeFromHash() !== "smart") return;
          renderSmart();
          startSmartTimer();
        });
      } else {
        renderSmart();
      }
    } else if (state.currentRoute === "smart") {
      stopSmartTimer();
    }

    if (route === "trip") {
      ensureActiveTrip().then((trip) => {
        if (!trip || routeFromHash() !== "trip") return;
        renderTrip();
      });
    }

    if (
      route === "orders" &&
      state.feed &&
      state.orders.length > 0 &&
      state.feed.fatigue?.active &&
      !fatigueIsSnoozed() &&
      !document.getElementById("fatigue-warning")
    ) {
      renderFeed();
    }

    state.currentRoute = route;
    document.title = TITLES[route];
  }

  function navigate(route) {
    if (!ROUTES.includes(route)) return;
    if (routeFromHash() === route) {
      applyRoute();
      return;
    }
    window.location.hash = route;
  }



  let toastTimer = null;
  let toastHideTimer = null;

  function showToast(message) {
    window.clearTimeout(toastTimer);
    window.clearTimeout(toastHideTimer);

    els.toast.textContent = message;
    els.toast.hidden = false;
    void els.toast.offsetWidth;
    els.toast.classList.add("is-visible");

    toastTimer = window.setTimeout(() => {
      els.toast.classList.remove("is-visible");
      toastHideTimer = window.setTimeout(() => {
        if (!els.toast.classList.contains("is-visible")) {
          els.toast.hidden = true;
        }
      }, 220);
    }, 2400);
  }



  const overlays = {
    details: { element: els.detailsOverlay, opener: null, hideTimer: null },
    voice: { element: els.voiceOverlay, opener: null, hideTimer: null },
  };

  function openOverlay(name) {
    const entry = overlays[name];
    if (!entry) return;
    if (!entry.element.hidden && entry.element.classList.contains("is-open")) return;

    entry.opener = document.activeElement;
    entry.element.hidden = false;
    void entry.element.offsetWidth;
    entry.element.classList.add("is-open");
    window.clearTimeout(entry.hideTimer);

    if (name === "voice") {
      if (state.recognition) {
        try {
          state.recognition.stop();
        } catch (error) {
          state.recognition = null;
        }
      }
      resetVoice();
    }

    window.requestAnimationFrame(() => {
      const dialog = $('[role="dialog"]', entry.element);
      if (dialog) dialog.focus({ preventScroll: true });
    });
  }

  function closeOverlay(name) {
    const entry = overlays[name];
    if (!entry || entry.element.hidden) return;

    entry.element.classList.remove("is-open");
    if (name === "voice") {
      const recognition = state.recognition;
      state.recognition = null;
      if (recognition) {
        try {
          recognition.stop();
        } catch (error) {
          state.recognition = null;
        }
      }
      resetVoice();
    }

    window.clearTimeout(entry.hideTimer);
    entry.hideTimer = window.setTimeout(() => {
      entry.element.hidden = true;
      if (entry.opener && entry.opener.isConnected) {
        entry.opener.focus({ preventScroll: true });
      }
    }, 340);
  }

  function closeTopOverlay() {
    if (!overlays.voice.element.hidden) {
      closeOverlay("voice");
      return true;
    }
    if (!overlays.details.element.hidden) {
      closeOverlay("details");
      return true;
    }
    return false;
  }

  function trapFocus(event) {
    if (event.key !== "Tab") return;
    const overlay = event.currentTarget;
    const focusable = $$(
      'button:not([disabled]), [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      overlay
    ).filter((element) => !element.hidden);

    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    const dialog = $('[role="dialog"]', overlay);

    if (document.activeElement === dialog) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
      return;
    }

    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }



  function resetVoice() {
    window.clearTimeout(state.voiceTimer);
    state.voiceBusy = false;
    if (!els.voiceSheet) return;

    if (state.voiceAudio) { state.voiceAudio.pause(); state.voiceAudio = null; }
    if (state.recognition) {
      const recognition = state.recognition;
      state.recognition = null;
      try {
        recognition.stop();
      } catch (error) {
        state.recognition = null;
      }
    }
    els.voiceSheet.classList.remove("is-listening", "is-processing", "has-result");
    els.voiceTitle.textContent = "Скажите команду";
    els.voiceSub.textContent =
      "Нажмите на микрофон и произнесите команду.";
    els.voiceState.textContent = "Нажмите на микрофон";
    els.voiceResult.hidden = true;
    els.voiceOpenSmart.hidden = true;
    els.voiceSaid.textContent = "";
    els.voiceAnswerText.textContent = "";
  }

  function assistantAnswerText(value) {
    if (typeof value === "string") return value.trim();
    if (value === null || value === undefined) return "";
    if (typeof value === "number" || typeof value === "boolean") return String(value);
    if (Array.isArray(value)) {
      return value.map(assistantAnswerText).filter(Boolean).join("\\n");
    }
    if (typeof value === "object") {
      for (const key of ["text", "answer", "message", "content", "output_text", "response"]) {
        if (value[key] !== undefined && value[key] !== value) {
          const candidate = assistantAnswerText(value[key]);
          if (candidate) return candidate;
        }
      }
      if (Array.isArray(value.output)) {
        const output = assistantAnswerText(value.output);
        if (output) return output;
      }
      try {
        return JSON.stringify(value, null, 2);
      } catch (error) {
        return "Получен ответ в неподдерживаемом формате.";
      }
    }
    return "";
  }

  async function startVoice(command, realTs) {
    if (state.voiceBusy) return;

    const chosen = String(command || "").trim();
    if (!chosen) return;
    state.voiceBusy = true;
    els.voiceResult.hidden = true;
    els.voiceOpenSmart.hidden = true;
    els.voiceSheet.classList.remove("has-result");
    els.voiceSheet.classList.remove("is-listening");
    els.voiceSheet.classList.add("is-processing");
    els.voiceTitle.textContent = "Обрабатываю…";
    els.voiceSub.textContent = "Команда отправлена помощнику.";
    els.voiceState.textContent = "Анализирую команду";
    els.voiceSaid.textContent = `«${chosen}»`;

    const answerStartedAt = new Date().toISOString();
    let answer;
    try {
      answer = await window.DriveeAPI.askAssistant(chosen, realTs || answerStartedAt);
    } catch (error) {
      answer = {intent: "offline", text: "Не удалось обработать команду. Проверьте соединение с сервером."};
    }

    if (answer.intent === "filter") {
      await waitForSimulationIdle();
      await loadFeed();
    }

    if (overlays.voice.element.hidden) {
      state.voiceBusy = false;
      return;
    }

    els.voiceSheet.classList.remove("is-listening", "is-processing");
    els.voiceSheet.classList.add("has-result");
    els.voiceTitle.textContent = "Готово";
    els.voiceSub.textContent = "Ответ сформирован.";
    els.voiceState.textContent = "Команда обработана";
    const spokenAnswer = typeof answer?.text === "string"
      ? answer.text.trim()
      : assistantAnswerText(answer?.answer ?? answer);
    els.voiceAnswerText.textContent = spokenAnswer || "ИИ не вернул текстовый ответ.";
    if (spokenAnswer && answer.intent !== "offline") {
      window.DriveeAPI.synthesizeSpeech(spokenAnswer).then(blob => {
        if (overlays.voice.element.hidden) return;
        if (state.voiceAudio) state.voiceAudio.pause();
        const audioUrl = URL.createObjectURL(blob);
        const audio = new Audio(audioUrl);
        state.voiceAudio = audio;
        audio.onended = () => { URL.revokeObjectURL(audioUrl); if (state.voiceAudio === audio) state.voiceAudio = null; };
        audio.play().catch(() => {
          els.voiceSub.textContent = "Ответ готов. Нажмите на него, чтобы прослушать.";
          els.voiceAnswerText.style.cursor = "pointer";
          els.voiceAnswerText.onclick = () => audio.play().catch(() => {});
        });
      }).catch(error => {
        console.warn("SpeechKit TTS unavailable:", error);
        els.voiceSub.textContent = "Ответ сформирован. Озвучивание временно недоступно.";
      });
    }
    els.voiceOpenSmart.hidden = answer.intent !== "filter";
    els.voiceResult.hidden = false;
    state.voiceBusy = false;

    if (answer.intent === "accept" && answer.orderId && state.currentRoute !== "trip") {
      const order = state.orders.find(item => String(item.id) === String(answer.orderId))
        || state.smart.data?.notification;
      if (order) {
        closeOverlay("voice");
        startTrip(order);
      }
    }
  }

  function encodeWav(samples, sampleRate) {
    const bytesPerSample = 2;
    const buffer = new ArrayBuffer(44 + samples.length * bytesPerSample);
    const view = new DataView(buffer);
    const writeText = (offset, value) => {
      for (let index = 0; index < value.length; index += 1) view.setUint8(offset + index, value.charCodeAt(index));
    };
    writeText(0, "RIFF");
    view.setUint32(4, 36 + samples.length * bytesPerSample, true);
    writeText(8, "WAVE");
    writeText(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * bytesPerSample, true);
    view.setUint16(32, bytesPerSample, true);
    view.setUint16(34, 16, true);
    writeText(36, "data");
    view.setUint32(40, samples.length * bytesPerSample, true);
    let offset = 44;
    for (const sample of samples) {
      const clipped = Math.max(-1, Math.min(1, sample));
      view.setInt16(offset, clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff, true);
      offset += 2;
    }
    return new Blob([buffer], {type: "audio/wav"});
  }

  async function beginVoiceCapture() {
    if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
      els.voiceState.textContent = "Микрофон недоступен";
      els.voiceSub.textContent = "Откройте приложение в Chrome или Яндекс Браузере через localhost и разрешите доступ к микрофону.";
      return;
    }
    if (state.recognition) {
      state.recognition.stopRequested = true;
      state.recognition.stop();
      return;
    }
    let stream;
    let audioContext;
    let processor;
    let source;
    let silentGain;
    const chunks = [];
    let recording = true;
    let speechStarted = false;
    let silenceMs = 0;
    let totalMs = 0;
    const targetRate = 16000;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true}
      });
      try {
        audioContext = new AudioContext({sampleRate: targetRate});
      } catch (sampleRateError) {
        audioContext = new AudioContext();
      }
      await audioContext.resume();
      source = audioContext.createMediaStreamSource(stream);
      processor = audioContext.createScriptProcessor(4096, 1, 1);
      silentGain = audioContext.createGain();
      silentGain.gain.value = 0;
      source.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(audioContext.destination);
      const actualRate = audioContext.sampleRate;
      const downsample = (input) => {
        if (actualRate === targetRate) return input;
        const ratio = actualRate / targetRate;
        const outputLength = Math.floor(input.length / ratio);
        const output = new Float32Array(outputLength);
        for (let i = 0; i < outputLength; i += 1) {
          const start = Math.floor(i * ratio);
          const end = Math.min(Math.floor((i + 1) * ratio), input.length);
          let sum = 0;
          for (let j = start; j < end; j += 1) sum += input[j];
          output[i] = sum / Math.max(1, end - start);
        }
        return output;
      };
      processor.onaudioprocess = (event) => {
        if (!recording) return;
        const input = event.inputBuffer.getChannelData(0);
        let peak = 0;
        for (let i = 0; i < input.length; i += 1) peak = Math.max(peak, Math.abs(input[i]));
        const duration = input.length / actualRate * 1000;
        totalMs += duration;
        if (peak > 0.006) {
          speechStarted = true;
          silenceMs = 0;
        } else if (speechStarted) {
          silenceMs += duration;
        }
        chunks.push(downsample(input));
        if ((speechStarted && silenceMs > 1300) || totalMs > 12000) finishRecording();
      };
      const cleanup = async () => {
        recording = false;
        if (processor) {
          processor.onaudioprocess = null;
          try { processor.disconnect(); } catch (error) {}
        }
        try { source?.disconnect(); } catch (error) {}
        try { silentGain?.disconnect(); } catch (error) {}
        stream?.getTracks().forEach(track => track.stop());
        if (audioContext && audioContext.state !== "closed") await audioContext.close();
        if (state.recognition?.cleanup === cleanup) state.recognition = null;
      };
      const finishRecording = async () => {
        if (!recording) return;
        recording = false;
        const stopRequested = state.recognition?.stopRequested;
        await cleanup();
        els.voiceSheet.classList.remove("is-listening");
        if (!speechStarted || chunks.length === 0) {
          els.voiceTitle.textContent = "Речь не обнаружена";
          els.voiceState.textContent = "Микрофон не уловил голос";
          els.voiceSub.textContent = "Проверьте выбранный микрофон и уровень громкости, затем попробуйте ещё раз.";
          return;
        }
        els.voiceState.textContent = "Отправляю запись в SpeechKit";
        els.voiceSub.textContent = "Yandex распознаёт вашу речь…";
        try {
          const length = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
          const samples = new Float32Array(length);
          let position = 0;
          chunks.forEach(chunk => { samples.set(chunk, position); position += chunk.length; });
          const wav = encodeWav(samples, targetRate);
          const phrase = await window.DriveeAPI.recognizeSpeech(wav);
          if (!phrase.trim()) throw new Error("SpeechKit не распознал слова. Попробуйте ещё раз.");
          startVoice(phrase, new Date().toISOString());
        } catch (error) {
          els.voiceTitle.textContent = "Не распознано";
          els.voiceState.textContent = "Не удалось распознать речь";
          els.voiceSub.textContent = error.message || "Ошибка SpeechKit. Проверьте доступ к API и повторите попытку.";
        }
      };
      state.recognition = {stop: finishRecording, cleanup};
      els.voiceTitle.textContent = "Слушаю…";
      els.voiceSub.textContent = "Говорите. Запись закончится после короткой паузы.";
      els.voiceState.textContent = "Микрофон включён · SpeechKit";
      els.voiceSheet.classList.add("is-listening");
      els.voiceSheet.classList.remove("is-processing");
    } catch (error) {
      stream?.getTracks().forEach(track => track.stop());
      if (audioContext && audioContext.state !== "closed") await audioContext.close();
      state.recognition = null;
      els.voiceState.textContent = "Микрофон не запущен";
      els.voiceSub.textContent = error.name === "NotAllowedError"
        ? "Разрешите доступ к микрофону в настройках браузера."
        : error.message || "Проверьте подключение микрофона и повторите попытку.";
    }
  }


  async function loadAvailableShifts() {
    if (!els.shiftSelect) return;
    if (els.startShift) els.startShift.disabled = true;
    try {
      const diagnostics = await window.DriveeAPI.diagnostics();
      let aiStatus = null;
      try {
        aiStatus = await window.DriveeAPI.aiStatus();
      } catch (error) {
        console.warn("Yandex AI status unavailable:", error);
      }
      if (els.csvDiagnostics) {
        const messages = [...(diagnostics.errors || []), ...(diagnostics.warnings || [])];
        messages.push(
          aiStatus?.configured
            ? "Yandex AI: ключ и Folder ID найдены; доступность API проверится при первом запросе."
            : "Yandex AI: добавьте YANDEX_API_KEY и YANDEX_FOLDER_ID в backend/.env."
        );
        messages.push(
          diagnostics.upload_enabled
            ? "Загрузка CSV организаторов включена."
            : "Загрузка CSV отключена: задайте DRIVEE_UPLOAD_TOKEN в backend/.env."
        );
        els.csvDiagnostics.dataset.status = diagnostics.ready
          ? diagnostics.recommendations_ready && aiStatus?.configured ? "success" : "warning"
          : "error";
        els.csvDiagnostics.textContent = messages.join(" · ");
      }
      if (!diagnostics.ready) {
        els.shiftSelect.replaceChildren(new Option("Начать без CSV-файлов", "__empty__"));
        els.shiftSelect.disabled = false;
        if (els.startShift) els.startShift.disabled = false;
        return;
      }

      const shifts = await window.DriveeAPI.listShifts();
      els.shiftSelect.replaceChildren();
      if (!shifts.length) {
        els.shiftSelect.add(new Option("Смены не найдены", ""));
        els.shiftSelect.disabled = true;
        if (els.startShift) els.startShift.disabled = true;
        return;
      }
      els.shiftSelect.disabled = false;
      if (els.startShift) els.startShift.disabled = false;
      shifts.forEach((shift) => {
        const label = `Смена ${shift.shift_id} · ${shift.start || "начало неизвестно"}`;
        els.shiftSelect.add(new Option(label, String(shift.shift_id)));
      });
      const requested = new URLSearchParams(window.location.search).get("shift_id");
      if (requested && shifts.some((shift) => String(shift.shift_id) === requested)) {
        els.shiftSelect.value = requested;
      }
    } catch (error) {
      els.shiftSelect.replaceChildren(new Option("Начать без CSV-файлов", "__empty__"));
      els.shiftSelect.disabled = false;
      if (els.startShift) els.startShift.disabled = false;
      if (els.csvDiagnostics) {
        els.csvDiagnostics.dataset.status = "error";
        els.csvDiagnostics.textContent = error.message || "Не удалось проверить CSV";
      }
      showToast(error.message || "Не удалось загрузить смены");
    }
  }

  async function waitForSimulationIdle() {
    const deadline = Date.now() + 10000;
    while ((state.simulationBusy || state.loadingFeed) && Date.now() < deadline) {
      await new Promise((resolve) => window.setTimeout(resolve, 40));
    }
  }

  function bindEvents() {
    if (els.csvUploadSubmit) {
      els.csvUploadSubmit.addEventListener("click", async () => {
        const files = Array.from(els.csvUploadFiles?.files || []);
        const token = els.csvUploadToken?.value || "";
        if (!files.length) {
          showToast("Сначала выберите CSV-файлы организаторов");
          return;
        }
        if (!token.trim()) {
          showToast("Введите код доступа к загрузке CSV");
          return;
        }
        els.csvUploadSubmit.disabled = true;
        if (els.csvUploadStatus) els.csvUploadStatus.textContent = "Проверяю файлы и загружаю…";
        try {
          const result = await window.DriveeAPI.uploadDataset(files, token);
          if (els.csvUploadStatus) {
            els.csvUploadStatus.textContent = `Загружено: ${(result.uploaded || []).join(", ")}. Выберите смену заново.`;
          }
          if (els.csvUploadFiles) els.csvUploadFiles.value = "";
          if (els.csvUploadToken) els.csvUploadToken.value = "";
          state.feedLoaded = false;
          state.feed = null;
          state.orders = [];
          state.today = null;
          state.activeTrip = null;
          state.lastFeedRenderKey = null;
          window.clearInterval(state.simulationTimer);
          state.simulationTimer = null;
          await loadAvailableShifts();
          showToast("Новые CSV проверены и подключены");
        } catch (error) {
          console.error("CSV upload failed:", error);
          if (els.csvUploadStatus) els.csvUploadStatus.textContent = error.message || "Не удалось загрузить CSV";
          showToast(error.message || "Ошибка загрузки CSV");
        } finally {
          els.csvUploadSubmit.disabled = false;
        }
      });
    }

    if (els.startShift) {
      els.startShift.addEventListener("click", async () => {
        els.startShift.disabled = true;
        window.clearInterval(state.simulationTimer);
        state.simulationTimer = null;
        stopSmartTimer();
        try {
          await waitForSimulationIdle();
          const shiftId = els.shiftSelect?.value;
          if (shiftId === "__empty__" || !shiftId) {
            state.activeTrip = null;
            state.feedLoaded = true;
            state.loadingFeed = false;
            state.today = null;
            state.smart.data = null;
            state.smart.empty = true;
            state.smart.expired = false;
            state.feed = {snapshotTs: new Date().toISOString(), orders: [], otherOrders: [], fatigue: {active: false}};
            state.orders = [];
            state.lastFeedRenderKey = null;
            state.feedLoaded = true;
            state.today = {
              earnings: null,
              rides: null,
              workMinutes: null,
              startedAt: Date.now(),
              idleMinutes: null,
              advice: "Итоги и рекомендации появятся после загрузки данных смены."
            };
            if (els.csvDiagnostics) {
              els.csvDiagnostics.dataset.status = "warning";
              els.csvDiagnostics.textContent = "Смена запущена без CSV. Заказы и аналитика пока недоступны.";
            }
            if (els.feedEmpty) {
              const title = $(".feed-empty__title", els.feedEmpty);
              const description = $(".feed-empty__text", els.feedEmpty);
              if (title) title.textContent = "CSV-файлы пока не загружены";
              if (description) description.textContent = "Смена открыта. Лента заказов и аналитика появятся после загрузки файлов организаторов.";
            }
            renderShiftNumbers();
            renderFeed();
            navigate("orders");
            showToast("Смена начата без CSV · ожидание данных");
            return;
          }
          if (!shiftId) throw new Error("Выберите смену из CSV");
          state.feedLoaded = false;
          state.loadingFeed = false;
          state.feed = null;
          state.orders = [];
          state.today = null;
          state.lastFeedRenderKey = null;
          state.activeTrip = null;
          state.smart.expired = false;
          state.smart.empty = true;
          state.smart.currentId = null;
          state.smart.data = null;
          state.smart.displayedIds.clear();
          state.announcedOrderIds.clear();
          await window.DriveeAPI.loadShift(shiftId);
          state.fatigueSnoozedUntil = 0;
          window.clearTimeout(state.fatigueTimer);
          navigate("orders");
          showToast("Смена начата · лента заказов");
          await Promise.all([loadFeed(), loadShiftSummary()]);
          startSimulationClock();
        } catch (error) {
          showToast(error.message || "Не удалось открыть выбранную смену");
        } finally {
          els.startShift.disabled = false;
        }
      });
    }

    if (els.openDetails) {
      els.openDetails.addEventListener("click", () => openOverlay("details"));
    }

    if (els.orderList) {
      els.orderList.addEventListener("click", (event) => {
        if (event.target.closest("[data-fatigue-snooze]")) {
          snoozeFatigue();
        }
      });
    }

    if (els.openOtherOrders) {
      els.openOtherOrders.addEventListener("click", () => openSmart({empty: true}));
    }

    if (els.finishTrip) {
      els.finishTrip.addEventListener("click", finishTrip);
    }

    if (els.openSummary) {
      els.openSummary.addEventListener("click", openSummary);
    }

    if (els.closeShift) {
      els.closeShift.addEventListener("click", closeShift);
    }

    if (els.downloadLog) {
      els.downloadLog.addEventListener("click", () => {
        window.DriveeAPI.downloadLogs();
      });
    }

    if (els.incomeDetails) {
      els.incomeDetails.addEventListener("click", () => {
        const today = state.today;
        if (!today) {
          showToast("Сначала запустите смену, чтобы появились данные");
          return;
        }
        const earnings = today.earnings == null ? "нет данных о доходе" : `${formatInteger(today.earnings)} ₽`;
        const rides = today.rides == null ? "число поездок неизвестно" : `${today.rides} поездок`;
        showToast(`За смену: ${earnings}, ${rides}`);
      });
    }

    if (els.summaryDetails) {
      els.summaryDetails.addEventListener("click", () => {
        const today = state.today;
        if (!today) {
          showToast("Итоги смены пока не загружены");
          return;
        }
        const idle = today.idleMinutes == null
          ? "время простоя не рассчитывается по имеющимся данным"
          : `простой ${formatHoursMinutes(today.idleMinutes)}`;
        showToast(`Работа: ${formatHoursMinutes(today.workMinutes)}, ${idle}`);
      });
    }

    document.addEventListener("click", (event) => {
      const routeButton = event.target.closest("[data-route]");
      if (routeButton) {
        navigate(routeButton.dataset.route);
        return;
      }

      const closeButton = event.target.closest("[data-close]");
      if (closeButton) {
        closeOverlay(closeButton.dataset.close);
        return;
      }

      const acceptButton = event.target.closest('[data-action="accept"]');
      if (acceptButton) {
        const card = acceptButton.closest(".order-card");
        if (card) acceptOrder(card.dataset.orderId, acceptButton);
      }
    });

    ["open-voice", "open-voice-income", "open-voice-smart", "open-voice-trip", "open-voice-summary"].forEach((id) => {
      const button = document.getElementById(id);
      if (button) {
        button.addEventListener("click", () => openOverlay("voice"));
      }
    });

    if (els.voiceMic) {
      els.voiceMic.addEventListener("click", () => {
        if (els.voiceSheet.classList.contains("has-result")) resetVoice();
        beginVoiceCapture();
      });
    }

    if (els.voiceAgain) {
      els.voiceAgain.addEventListener("click", () => {
        resetVoice();
        beginVoiceCapture();
      });
    }

    if (els.voiceChips) {
      els.voiceChips.addEventListener("click", (event) => {
        const chip = event.target.closest("[data-command]");
        if (chip) startVoice(chip.dataset.command);
      });
    }

    if (els.voiceManualForm && els.voiceManualInput) {
      els.voiceManualForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const command = els.voiceManualInput.value.trim();
        if (!command) return;
        els.voiceManualInput.value = "";
        startVoice(command, new Date().toISOString());
      });
    }

    if (els.voiceOpenSmart) {
      els.voiceOpenSmart.addEventListener("click", () => {
        closeOverlay("voice");
        window.setTimeout(() => openSmart(), 320);
      });
    }

    if (els.smartAccept) {
      els.smartAccept.addEventListener("click", acceptSmartOffer);
    }

    if (els.smartSkip) {
      els.smartSkip.addEventListener("click", skipSmartOffer);
    }

    if (els.smartBid) {
      els.smartBid.addEventListener("click", async () => {
        const notification = state.smart.data?.notification;
        const amount = window.prompt("Сумма ставки, ₽", notification?.price ? String(Math.round(notification.price)) : "");
        if (amount === null) return;
        const bid = Number(String(amount).replace(",", "."));
        if (!Number.isFinite(bid) || bid <= 0) {
          showToast("Введите корректную сумму");
          return;
        }
        const spokenAt = new Date().toISOString();
        const result = await window.DriveeAPI.askAssistant(`ставь ${bid}`, spokenAt);
        showToast(result.text || "Ставка обработана");
        window.DriveeAPI.logAssistantEvent(
          "info",
          result.text || "Ставка обработана",
          result.orderId || notification?.orderId,
          new Date().toISOString(),
          bid
        ).catch(() => {});
      });
    }

    if (els.smartReset) {
      els.smartReset.addEventListener("click", resetSmartFilters);
    }

    if (els.hiddenToggle) {
      els.hiddenToggle.addEventListener("click", () => {
        toggleHiddenOrders(true);
      });
    }

    if (els.hiddenCollapse) {
      els.hiddenCollapse.addEventListener("click", () => {
        toggleHiddenOrders(false);
      });
    }

    if (els.hiddenOrdersList) {
      els.hiddenOrdersList.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-hidden-show]");
        if (!button) return;
        const order = state.smart.data?.hidden?.find(
          (item) => String(item.id) === String(button.dataset.hiddenShow)
        );
        if (!order) return;
        await window.DriveeAPI.showOrder(order.id);
        await loadFeed();
        navigate("orders");
        showToast(`Заказ ${formatInteger(order.price)} ₽ показан в ленте.`);
        window.setTimeout(() => {
          const card = Array.from(document.querySelectorAll(".order-card"))
            .find(item => item.dataset.orderId === String(order.id));
          card?.scrollIntoView({behavior: "smooth", block: "center"});
        }, 320);
      });
    }

    Object.values(overlays).forEach((entry) => {
      entry.element.addEventListener("keydown", trapFocus);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeTopOverlay();
    });

    window.addEventListener("hashchange", applyRoute);
  }


  function readPreviewParams() {
    const params = new URLSearchParams(window.location.search);
    const requestedScreen = params.get("screen");

    if (ROUTES.includes(requestedScreen)) {
      const nextUrl = `${window.location.pathname}${window.location.search}#${requestedScreen}`;
      window.history.replaceState(null, "", nextUrl);
    }

    const modal = params.get("modal");
    if (modal === "details" || modal === "voice") {
      window.setTimeout(() => openOverlay(modal), 320);
    }

    const smartMode = params.get("smart");
    if (smartMode === "empty" || smartMode === "expanded") {
      window.setTimeout(async () => {
        const data = await ensureSmartData();
        if (!data) return;

        if (routeFromHash() !== "smart") navigate("smart");

        state.smart.empty = smartMode === "empty";
        state.smart.expanded = smartMode === "expanded";
        renderSmart();

        if (state.smart.empty) {
          stopSmartTimer();
        } else {
          startSmartTimer();
        }

        if (state.smart.expanded) {
          window.requestAnimationFrame(() => {
            els.smartScroll.scrollTo({
              top: els.smartScroll.scrollHeight,
              behavior: "auto",
            });
          });
        }
      }, 360);
    }
  }

  function init() {
    if (!window.location.hash) {
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${window.location.search}#start`
      );
    }

    bindEvents();
    applyRoute();
    readPreviewParams();
    loadAvailableShifts();
  }

  init();
})();
