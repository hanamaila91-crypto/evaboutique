/**
 * LEGACY / غير مستخدم — لا تنشري هذا الملف.
 * النسخة الفعلية التي تعمل عليها قاعدة البيانات منشورة من داخل Google Apps Script
 * وتدعم GET للكتالوج وPOST بـ items، وهي ليست جزءاً من ملفات الموقع.
 * هذا الملف محفوظ فقط كمرجع قديم، ولا يطابق واجهة الطرفية الحالية.
 */
/**
 * EVA Boutique — Google Sheets booking endpoint
 * =============================================
 * يعمل هذا الملف داخل Google Apps Script المرتبط بجدول بيانات المتجر.
 *
 * خطوات النشر المختصرة:
 *   1. أنشئي Google Sheet جديداً وسمّيه «EVA Boutique — الحجوزات».
 *   2. Extensions > Apps Script، ثم الصقي هذا الملف كاملاً واحفظي.
 *   3. اختاري الدالة setupSheet ثم Run ووافقي على الصلاحيات.
 *   4. Deploy > New deployment > Web app:
 *        Execute as: Me
 *        Who has access: Anyone
 *      ثم انسخي رابط /exec.
 *   5. ضعي الرابط في data/site.json في الحقل bookingEndpoint،
 *      واجعلي demoMode إلى false ثم شغّلي: python tools/build.py
 *
 * ملاحظات:
 *   - لا تحذفي أي عمود أو تغيّري ترتيبه؛ يعتمد الكود على الترتيب.
 *   - يمكنك تغيير حالة الحجز من القائمة المنسدلة في العمود K.
 *   - إعادة تشغيل setupSheet لا تحذف الحجوزات السابقة.
 */

var CONFIG = {
  sheetName: "الحجوزات",
  dashboardName: "لوحة المتابعة",
  statuses: ["جديد", "تم التأكيد", "قيد الشحن", "تم التسليم", "ملغي"],
  defaultStatus: "جديد",
  maxRows: 2000,
  timezone: "Africa/Cairo",
  duplicateWindowSeconds: 300
};

var HEADERS = [
  "رقم الطلب",
  "تاريخ ووقت الحجز",
  "اسم العميل",
  "رقم الهاتف",
  "المدينة",
  "اسم المنتج",
  "المقاس",
  "اللون",
  "الكمية",
  "ملاحظات",
  "حالة الحجز",
  "سعر الوحدة",
  "الإجمالي",
  "رابط المنتج",
  "رابط الصفحة",
  "المصدر",
  "الحملة",
  "معرّف الإعلان (fbclid)"
];

/* -------------------------------------------------------------------------
 * Menu & setup
 * ------------------------------------------------------------------------- */

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu("EVA Boutique")
    .addItem("تهيئة ورقة الحجوزات", "setupSheet")
    .addItem("فتح لوحة المتابعة", "openDashboard")
    .addItem("اختبار إضافة حجز", "testBooking")
    .addToUi();
}

function setupSheet() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  try {
    ss.setSpreadsheetTimeZone(CONFIG.timezone);
  } catch (error) {
    // Keep the spreadsheet's existing timezone if it cannot be changed.
  }

  var sheet = ss.getSheetByName(CONFIG.sheetName);
  if (!sheet) {
    sheet = ss.insertSheet(CONFIG.sheetName);
  }

  // Make sure there is room for validation and conditional formatting.
  if (sheet.getMaxRows() < CONFIG.maxRows) {
    sheet.insertRowsAfter(sheet.getMaxRows(), CONFIG.maxRows - sheet.getMaxRows());
  }

  // Only write headers; never clear existing bookings.
  sheet.getRange(1, 1, 1, HEADERS.length)
    .setValues([HEADERS])
    .setFontWeight("bold")
    .setFontColor("#FFFFFF")
    .setBackground("#4A2833")
    .setVerticalAlignment("middle")
    .setHorizontalAlignment("center")
    .setWrap(true);

  sheet.setFrozenRows(1);
  sheet.setRowHeight(1, 46);
  sheet.getRange(1, 1, 1, HEADERS.length).setNote("EVA Boutique — لا تغيّري ترتيب الأعمدة.");

  // Column formats and widths.
  var widths = [120, 170, 160, 140, 120, 190, 80, 110, 70, 220, 130, 100, 110, 260, 260, 110, 140, 180];
  for (var column = 1; column <= HEADERS.length; column++) {
    sheet.setColumnWidth(column, widths[column - 1]);
  }
  sheet.getRange("A:A").setNumberFormat("@");
  sheet.getRange("D:D").setNumberFormat("@");
  sheet.getRange("I:I").setNumberFormat("0");
  sheet.getRange("L:M").setNumberFormat("#,##0.00");

  // Status dropdown.
  var dataRows = Math.max(sheet.getMaxRows() - 1, 1);
  var statusRange = sheet.getRange(2, 11, dataRows, 1);
  statusRange.clearDataValidations();
  statusRange.setDataValidation(
    SpreadsheetApp.newDataValidation()
      .requireValueInList(CONFIG.statuses, true)
      .setAllowInvalid(false)
      .setHelpText("اختاري حالة الحجز من القائمة.")
      .build()
  );
  sheet.getRange(1, 11).setNote("القيم: " + CONFIG.statuses.join(" / "));

  // Colored statuses.
  sheet.clearConditionalFormatRules();
  var rules = [
    { value: "جديد", background: "#E8F0FE", font: "#173E7A" },
    { value: "تم التأكيد", background: "#E6F4EA", font: "#1E5B37" },
    { value: "قيد الشحن", background: "#FFF4E5", font: "#7A4B00" },
    { value: "تم التسليم", background: "#EDEDED", font: "#3C3C3C" },
    { value: "ملغي", background: "#FCE8E6", font: "#8A1F1F" }
  ];
  rules.forEach(function (rule) {
    var format = SpreadsheetApp.newConditionalFormatRule()
      .whenTextEqualTo(rule.value)
      .setBackground(rule.background)
      .setFontColor(rule.font)
      .setRanges([statusRange])
      .build();
    sheet.addConditionalFormatRule(format);
  });

  // Filter over headers and data.
  var existingFilter = sheet.getFilter();
  if (existingFilter) {
    existingFilter.remove();
  }
  sheet.getRange(1, 1, Math.max(sheet.getMaxRows(), 2), HEADERS.length).createFilter();

  buildDashboard_(ss);
  SpreadsheetApp.getActive().toast("تم تجهيز ورقة الحجوزات ولوحة المتابعة.", "EVA Boutique", 6);
}

function openDashboard() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var dashboard = ss.getSheetByName(CONFIG.dashboardName);
  if (!dashboard) {
    buildDashboard_(ss);
    dashboard = ss.getSheetByName(CONFIG.dashboardName);
  }
  ss.setActiveSheet(dashboard);
}

function buildDashboard_(ss) {
  var dashboard = ss.getSheetByName(CONFIG.dashboardName);
  if (!dashboard) {
    dashboard = ss.insertSheet(CONFIG.dashboardName);
  }
  dashboard.clear();
  dashboard.getCharts().forEach(function (chart) {
    dashboard.removeChart(chart);
  });

  var bookings = "'" + CONFIG.sheetName + "'";

  dashboard.getRange("A1").setValue("لوحة متابعة EVA Boutique");
  dashboard.getRange("A1").setFontSize(20).setFontWeight("bold").setFontColor("#4A2833");
  dashboard.getRange("A2").setValue("تُحدّث الأرقام تلقائياً عند إضافة حجز أو تغيير حالته.");
  dashboard.getRange("A2").setFontColor("#6E5F63").setFontSize(10);

  dashboard.getRange("A4:B4").setValues([["المؤشر", "القيمة"]]);
  dashboard.getRange("A4:B4").setFontWeight("bold").setBackground("#4A2833").setFontColor("#FFFFFF");

  var rows = [
    ["إجمالي الحجوزات", "=COUNTA(" + bookings + "!A2:A)"],
    ["حجوزات جديدة", "=COUNTIF(" + bookings + "!K2:K,\"جديد\")"],
    ["تم التأكيد", "=COUNTIF(" + bookings + "!K2:K,\"تم التأكيد\")"],
    ["قيد الشحن", "=COUNTIF(" + bookings + "!K2:K,\"قيد الشحن\")"],
    ["تم التسليم", "=COUNTIF(" + bookings + "!K2:K,\"تم التسليم\")"],
    ["ملغي", "=COUNTIF(" + bookings + "!K2:K,\"ملغي\")"],
    ["عدد القطع المحجوزة (غير الملغاة)", "=SUMIF(" + bookings + "!K2:K,\"<>ملغي\"," + bookings + "!I2:I)"],
    ["قيمة الحجوزات المؤكدة والمسلّمة", "=SUMIF(" + bookings + "!K2:K,\"تم التأكيد\"," + bookings + "!M2:M)+SUMIF(" + bookings + "!K2:K,\"تم التسليم\"," + bookings + "!M2:M)"],
    ["آخر حجز", "=IFERROR(LOOKUP(2,1/(" + bookings + "!A2:A<>\"\")," + bookings + "!B2:B),\"لا توجد حجوزات بعد\")"]
  ];

  rows.forEach(function (row, index) {
    var rowNumber = 5 + index;
    dashboard.getRange(rowNumber, 1).setValue(row[0]);
    dashboard.getRange(rowNumber, 2).setFormula(row[1]);
  });

  dashboard.getRange("A5:B13").setBorder(true, true, true, true, true, true, "#E7DCD2", SpreadsheetApp.BorderStyle.SOLID);
  dashboard.getRange("A5:A13").setBackground("#FAF7F2").setFontWeight("bold");
  dashboard.getRange("B13").setNumberFormat("@");

  // Status chart.
  var chartRange = dashboard.getRange("A6:B10");
  var chart = dashboard.newChart()
    .setChartType(Charts.ChartType.PIE)
    .addRange(chartRange)
    .setPosition(4, 4, 0, 0)
    .setOption("title", "توزيع حالات الحجوزات")
    .setOption("legend", { position: "right" })
    .setOption("width", 420)
    .setOption("height", 300)
    .build();
  dashboard.insertChart(chart);

  dashboard.setColumnWidth(1, 300);
  dashboard.setColumnWidth(2, 180);
  dashboard.getRange("A15").setValue("غيّري حالة الحجز من القائمة المنسدلة في ورقة «" + CONFIG.sheetName + "». لا تحذفي الأعمدة أو تغيّري ترتيبها.");
  dashboard.getRange("A15").setFontColor("#6E5F63").setFontSize(10).setWrap(true);
  dashboard.setHiddenGridlines(true);

  try {
    dashboard.protect().setDescription("لوحة تلقائية — التعديل قد يكسر المعادلات").setWarningOnly(true);
  } catch (error) {
    // Protection is optional.
  }
}

/* -------------------------------------------------------------------------
 * Web App endpoints
 * ------------------------------------------------------------------------- */

function doGet(event) {
  return jsonOutput_({
    ok: true,
    service: "EVA Boutique Booking API",
    version: "1.0.0",
    time: new Date().toISOString()
  });
}

function doPost(event) {
  try {
    var payload = parseBody_(event);
    if (!payload || typeof payload !== "object") {
      return jsonOutput_({ ok: false, error: "invalid_payload" });
    }

    // Honeypot: bots usually fill hidden fields. Pretend success.
    if (payload.website) {
      return jsonOutput_({ ok: true, ignored: true });
    }

    var result = createBooking_(payload);
    return jsonOutput_(result);
  } catch (error) {
    if (error && error.name === "ValidationError") {
      return jsonOutput_({ ok: false, error: "validation", message: error.message });
    }
    console.error("EVA booking error: " + (error && error.stack ? error.stack : error));
    return jsonOutput_({
      ok: false,
      error: "server_error",
      message: "تعذّر حفظ الحجز. حاولي مرة أخرى."
    });
  }
}

function testBooking() {
  setupSheet();
  var result;
  try {
    result = createBooking_({
      name: "طلب اختبار EVA",
      phone: "01000000000",
      city: "القاهرة",
      productName: "طلب تجريبي — يمكن حذفه",
      productSlug: "test-booking",
      productUrl: "https://example.com/products/test/",
      pageUrl: "https://example.com/products/test/",
      size: "M",
      color: "بيج",
      quantity: 1,
      price: 0,
      currency: "EGP",
      notes: "تم إنشاؤه من زر اختبار Apps Script. احذفي هذا الصف بعد التأكد.",
      source: "apps-script-test",
      medium: "manual",
      campaign: "setup",
      fbclid: "",
      submittedAt: new Date().toISOString()
    });
  } catch (error) {
    result = { ok: false, message: error && error.message ? error.message : String(error) };
  }
  var message = result.ok
    ? "تم إضافة حجز تجريبي بنجاح.\nرقم الطلب: " + result.orderId + (result.duplicate ? "\n(كان موجوداً مسبقاً ولم يُضف مرة أخرى)" : "")
    : "تعذّر إضافة الحجز: " + (result.message || result.error);
  try {
    SpreadsheetApp.getUi().alert("EVA Boutique", message, SpreadsheetApp.getUi().ButtonSet.OK);
  } catch (error) {
    console.log(message);
  }
}

/* -------------------------------------------------------------------------
 * Booking logic
 * ------------------------------------------------------------------------- */

function createBooking_(payload) {
  var booking = validateBooking_(payload);
  var cache = CacheService.getScriptCache();
  var duplicateKey = "eva_" + sha256_([
    booking.phone,
    booking.productSlug,
    booking.size,
    booking.color,
    booking.quantity
  ].join("|")).slice(0, 40);
  var existing = cache.get(duplicateKey);
  if (existing) {
    try {
      var previous = JSON.parse(existing);
      if (previous && previous.orderId) {
        return { ok: true, orderId: previous.orderId, duplicate: true };
      }
    } catch (error) {
      // Ignore a corrupted cache entry.
    }
  }

  var lock = LockService.getScriptLock();
  if (!lock.tryLock(15000)) {
    return { ok: false, error: "busy", message: "الخدمة مشغولة. حاولي مرة أخرى بعد لحظات." };
  }

  try {
    var sheet = getBookingsSheet_();
    var orderId = nextOrderId_(sheet);
    var timestamp = Utilities.formatDate(new Date(), CONFIG.timezone, "yyyy-MM-dd HH:mm:ss");
    var total = Math.round(booking.price * booking.quantity * 100) / 100;
    var sourceLabel = [booking.source, booking.medium].filter(Boolean).join(" / ");
    var campaignLabel = [booking.campaign, booking.content].filter(Boolean).join(" / ");

    var row = [
      safeCell_(orderId),
      safeCell_(timestamp),
      safeCell_(booking.name),
      safeCell_(booking.phone),
      safeCell_(booking.city),
      safeCell_(booking.productName),
      safeCell_(booking.size),
      safeCell_(booking.color),
      booking.quantity,
      safeCell_(booking.notes),
      safeCell_(CONFIG.defaultStatus),
      booking.price,
      total,
      safeCell_(booking.productUrl),
      safeCell_(booking.pageUrl),
      safeCell_(sourceLabel),
      safeCell_(campaignLabel),
      safeCell_(booking.fbclid)
    ];

    sheet.appendRow(row);
    var rowNumber = sheet.getLastRow();
    sheet.getRange(rowNumber, 9).setNumberFormat("0");
    sheet.getRange(rowNumber, 12, 1, 2).setNumberFormat("#,##0.00");

    cache.put(
      duplicateKey,
      JSON.stringify({ orderId: orderId, at: new Date().toISOString() }),
      CONFIG.duplicateWindowSeconds
    );

    return { ok: true, orderId: orderId, row: rowNumber };
  } finally {
    lock.releaseLock();
  }
}

function validateBooking_(payload) {
  function clean(value, maxLength) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/\u0000/g, "")
      .trim()
      .slice(0, maxLength);
  }

  var name = clean(payload.name, 80);
  var phone = normalizePhone_(clean(payload.phone, 20));
  var city = clean(payload.city, 80);
  var productName = clean(payload.productName, 140);
  var productSlug = clean(payload.productSlug, 80);
  var size = clean(payload.size, 20);
  var color = clean(payload.color, 40);
  var notes = clean(payload.notes, 300);
  var quantity = Number(payload.quantity);
  var price = Number(payload.price);

  var missing = [];
  if (name.length < 2) missing.push("name");
  if (phone.replace(/\D/g, "").length < 8 || phone.replace(/\D/g, "").length > 15) missing.push("phone");
  if (city.length < 2) missing.push("city");
  if (productName.length < 2) missing.push("productName");
  if (!size) missing.push("size");
  if (!quantity || !isFinite(quantity) || Math.floor(quantity) !== quantity || quantity < 1 || quantity > 20) {
    missing.push("quantity");
  }

  if (missing.length) {
    return throwValidation_("حقول ناقصة أو غير صالحة: " + missing.join(", "));
  }

  if (!isFinite(price) || price < 0) {
    price = 0;
  }

  return {
    name: name,
    phone: phone,
    city: city,
    productName: productName,
    productSlug: productSlug,
    size: size,
    color: color,
    quantity: quantity,
    price: price,
    notes: notes,
    productUrl: safeUrl_(clean(payload.productUrl, 700)),
    pageUrl: safeUrl_(clean(payload.pageUrl, 700)),
    source: clean(payload.source, 120),
    medium: clean(payload.medium, 120),
    campaign: clean(payload.campaign, 120),
    content: clean(payload.content, 120),
    term: clean(payload.term, 120),
    fbclid: clean(payload.fbclid, 240),
    gclid: clean(payload.gclid, 240),
    referrer: clean(payload.referrer, 700),
    landingPage: safeUrl_(clean(payload.landingPage, 700))
  };
}

function throwValidation_(message) {
  var error = new Error(message);
  error.name = "ValidationError";
  throw error;
}

function normalizePhone_(value) {
  var arabic = "٠١٢٣٤٥٦٧٨٩";
  var persian = "۰۱۲۳۴۵۶۷۸۹";
  var text = String(value || "")
    .replace(/[٠-٩]/g, function (char) {
      return String(arabic.indexOf(char));
    })
    .replace(/[۰-۹]/g, function (char) {
      return String(persian.indexOf(char));
    })
    .trim();
  var digits = text.replace(/\D/g, "");
  if (!digits) return "";
  return text.charAt(0) === "+" ? "+" + digits : digits;
}

function safeUrl_(value) {
  var text = String(value || "").trim();
  return /^https?:\/\//i.test(text) ? text : "";
}

function safeCell_(value) {
  var text = String(value === undefined || value === null ? "" : value);
  // Prevent spreadsheet formula injection (=, +, -, @, tab, CR).
  if (/^[=+\-@\t\r]/.test(text)) {
    return "'" + text;
  }
  return text;
}

function nextOrderId_(sheet) {
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) {
    return "EVA-0001";
  }
  var values = sheet.getRange(2, 1, lastRow - 1, 1).getValues();
  var max = 0;
  for (var i = 0; i < values.length; i++) {
    var match = String(values[i][0]).match(/^EVA-(\d{3,})$/);
    if (match) {
      var number = parseInt(match[1], 10);
      if (number > max) max = number;
    }
  }
  return "EVA-" + String(max + 1).padStart(4, "0");
}

function getBookingsSheet_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss.getSheetByName(CONFIG.sheetName);
  if (!sheet) {
    setupSheet();
    sheet = ss.getSheetByName(CONFIG.sheetName);
  }
  var lastColumn = sheet.getLastColumn();
  if (lastColumn < HEADERS.length) {
    throw new Error("ورقة الحجوزات تحتوي أعمدة أقل من المتوقع. أعيدي تشغيل setupSheet.");
  }
  return sheet;
}

/* -------------------------------------------------------------------------
 * Request/payload helpers
 * ------------------------------------------------------------------------- */

function parseBody_(event) {
  if (!event || !event.postData || !event.postData.contents) {
    return {};
  }
  var raw = String(event.postData.contents);
  var type = String(event.postData.type || "");

  if (raw.trim().charAt(0) === "{") {
    return JSON.parse(raw);
  }

  if (type.indexOf("application/x-www-form-urlencoded") !== -1 || raw.indexOf("=") !== -1) {
    var result = {};
    raw.split("&").forEach(function (pair) {
      if (!pair) return;
      var parts = pair.split("=");
      var key = decodeURIComponent((parts[0] || "").replace(/\+/g, " "));
      var value = decodeURIComponent((parts.slice(1).join("=") || "").replace(/\+/g, " "));
      result[key] = value;
    });
    return result;
  }

  try {
    return JSON.parse(raw);
  } catch (error) {
    return {};
  }
}

function jsonOutput_(data) {
  return ContentService
    .createTextOutput(JSON.stringify(data))
    .setMimeType(ContentService.MimeType.JSON);
}

function sha256_(text) {
  var digest = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, String(text), Utilities.Charset.UTF_8);
  return digest.map(function (byte) {
    var value = byte < 0 ? byte + 256 : byte;
    return (value < 16 ? "0" : "") + value.toString(16);
  }).join("");
}
