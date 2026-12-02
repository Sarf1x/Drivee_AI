/* Демо-данные, извлечённые из drivee_case_data.zip.
Имя/рейтинг/оплата пассажира — фронтенд-заглушки: этих полей нет в CSV.
*/
window.DRIVEE_DEMO = {
  "shift": {
    "id": "63353",
    "driverId": "486",
    "start": "2025-12-01 00:00:01",
    "end": "2025-12-01 08:29:00",
    "rides": 19,
    "earnings": 7330,
    "idleMinutes": 292,
    "aiAdvice": "Смена получилась стабильной. В следующий раз начинайте с зоны 37 — там было больше всего заказов."
  },
  "feed": {
    "snapshotTs": "2025-12-01 00:14:47",
    "driverZone": 37,
    "radiusM": 15000,
    "orders": [
      {
        "id": "1726980",
        "createdAt": "2025-12-01 00:14:36",
        "fromZone": "37",
        "toZone": "5",
        "tripDistanceM": 5320,
        "tripDurationS": 729,
        "passengerPrice": 340,
        "recommendedPrice": 340,
        "finalPrice": 340,
        "status": "done",
        "pickupM": 1025,
        "passenger": "Алексей К.",
        "rating": 4.9,
        "ratingCount": 24,
        "payment": "Перевод"
      },
      {
        "id": "1867717",
        "createdAt": "2025-12-01 00:14:39",
        "fromZone": "27",
        "toZone": "37",
        "tripDistanceM": 2049,
        "tripDurationS": 376,
        "passengerPrice": 190,
        "recommendedPrice": 190,
        "finalPrice": 240,
        "status": "done",
        "pickupM": 1568,
        "passenger": "Мария С.",
        "rating": 5.0,
        "ratingCount": 12,
        "payment": "Карта"
      },
      {
        "id": "947095",
        "createdAt": "2025-12-01 00:14:35",
        "fromZone": "53",
        "toZone": "37",
        "tripDistanceM": 835,
        "tripDurationS": 156,
        "passengerPrice": 150,
        "recommendedPrice": 150,
        "finalPrice": 150,
        "status": "done",
        "pickupM": 1624,
        "passenger": "Дмитрий В.",
        "rating": 4.8,
        "ratingCount": 57,
        "payment": "Наличными"
      },
      {
        "id": "1186238",
        "createdAt": "2025-12-01 00:14:37",
        "fromZone": "5",
        "toZone": "27",
        "tripDistanceM": 4696,
        "tripDurationS": 688,
        "passengerPrice": 350,
        "recommendedPrice": 350,
        "finalPrice": 350,
        "status": "done",
        "pickupM": 1785,
        "passenger": "Анна П.",
        "rating": 4.9,
        "ratingCount": 8,
        "payment": "Перевод"
      },
      {
        "id": "478242",
        "createdAt": "2025-12-01 00:14:41",
        "fromZone": "5",
        "toZone": "27",
        "tripDistanceM": 4616,
        "tripDurationS": 685,
        "passengerPrice": 300,
        "recommendedPrice": 300,
        "finalPrice": 300,
        "status": "done",
        "pickupM": 1738,
        "passenger": "Игорь Л.",
        "rating": 4.7,
        "ratingCount": 31,
        "payment": "Карта"
      },
      {
        "id": "869784",
        "createdAt": "2025-12-01 00:13:43",
        "fromZone": "27",
        "toZone": "5",
        "tripDistanceM": 5869,
        "tripDurationS": 814,
        "passengerPrice": 250,
        "recommendedPrice": 400,
        "finalPrice": null,
        "status": "cancel",
        "pickupM": 2464,
        "passenger": "Ольга М.",
        "rating": 5.0,
        "ratingCount": 19,
        "payment": "Наличными"
      },
      {
        "id": "584344",
        "createdAt": "2025-12-01 00:13:53",
        "fromZone": "24",
        "toZone": "37",
        "tripDistanceM": 8988,
        "tripDurationS": 1228,
        "passengerPrice": 400,
        "recommendedPrice": 600,
        "finalPrice": null,
        "status": "cancel",
        "pickupM": 2936,
        "passenger": "Сергей Т.",
        "rating": 4.9,
        "ratingCount": 46,
        "payment": "Перевод"
      },
      {
        "id": "1119045",
        "createdAt": "2025-12-01 00:13:19",
        "fromZone": "24",
        "toZone": "37",
        "tripDistanceM": 8334,
        "tripDurationS": 1130,
        "passengerPrice": 390,
        "recommendedPrice": 540,
        "finalPrice": 490,
        "status": "done",
        "pickupM": 3098,
        "passenger": "Екатерина Р.",
        "rating": 4.8,
        "ratingCount": 15,
        "payment": "Карта"
      }
    ],
    "fatigue": {
      "active": true,
      "hours": 6,
      "message": "Ты работаешь уже 6 часов!",
      "hint": "Рядом есть место для отдыха"
    }
  },
  "hotZone": {
    "zone": 37,
    "slot": "2025-12-01 00:00:00",
    "orders": 98,
    "drivers": 56
  },
  "smart": {
    "notification": {
      "orderId": "1785222",
      "sentAt": "2025-12-01 00:03:40",
      "price": 450,
      "pickupM": 710,
      "fromZone": "37",
      "toZone": "42",
      "tripDistanceM": 6325,
      "tripDurationS": 742,
      "driverZone": 37,
      "wave": 1,
      "profitable": true
    },
    "hidden": [
      {
        "id": "802442",
        "price": 260,
        "pickupM": 1960,
        "fromZone": "53",
        "toZone": "37",
        "tripDurationS": 540
      },
      {
        "id": "854784",
        "price": 200,
        "pickupM": 2653,
        "fromZone": "27",
        "toZone": "37",
        "tripDurationS": 555
      },
      {
        "id": "37409",
        "price": 200,
        "pickupM": 2510,
        "fromZone": "27",
        "toZone": "52",
        "tripDurationS": 294
      }
    ],
    "radiusM": 3000,
    "ttlSeconds": 6
  }
};
