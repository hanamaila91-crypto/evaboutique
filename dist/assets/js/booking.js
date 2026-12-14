/* EVA Boutique — accessible booking form. */
(function () {
  "use strict";

  var form = document.getElementById("booking-form");
  if (!form) {
    return;
  }

  var config = window.EVA_CONFIG || {};
  var maxQuantity = Number(config.maxQuantity) || 10;
  var endpoint = String(config.bookingEndpoint || "").trim();
  var isDemo = config.demoMode === true;
  var facebookUrl = String(config.facebook || "").trim();
  var phoneDisplay = String(config.phoneDisplay || "").trim();
  var phoneHref = String(config.phoneHref || "").trim();
  var submitButton = document.getElementById("submit-booking");
  var submitLabel = document.getElementById("submit-label");
  var formStatus = document.getElementById("form-status");
  var errorSummary = document.getElementById("error-summary");
  var errorList = document.getElementById("error-list");
  var successPanel = document.getElementById("booking-success");
  var successTitle = document.getElementById("success-title");
  var successName = document.getElementById("success-name");
  var successPhone = document.getElementById("success-phone");
  var successProduct = document.getElementById("success-product");
  var successOrder = document.getElementById("success-order");
  var successDemoNote = document.getElementById("success-demo-note");
  var successFacebook = document.getElementById("success-facebook");
  var resetButton = document.getElementById("reset-booking");

  var FIELD_IDS = {
    name: "customer-name",
    phone: "phone",
    city: "city",
    size: "size",
    color: "color",
    quantity: "quantity",
    notes: "notes"
  };

  var FIELD_LABELS = {
    name: "الاسم الكامل",
    phone: "رقم الهاتف",
    city: "المدينة",
    size: "المقاس",
    color: "اللون",
    quantity: "الكمية"
  };

  var REQUIRED = ["name", "phone", "city", "size", "color", "quantity"];

  function fieldByName(name) {
    return form.elements.namedItem(name);
  }

  function errorElement(name) {
    var id = FIELD_IDS[name];
    return id ? document.getElementById(id + "-error") : null;
  }

  function fieldExists(name) {
    var field = fieldByName(name);
    return !!(field && field.type !== "radio" && field.type !== "checkbox") || !!(field && field.length);
  }

  function normalizeDigits(value) {
    var arabic = "٠١٢٣٤٥٦٧٨٩";
    var persian = "۰۱۲۳۴۵۶۷۸۹";
    return String(value || "")
      .replace(/[٠-٩]/g, function (char) {
        return String(arabic.indexOf(char));
      })
      .replace(/[۰-۹]/g, function (char) {
        return String(persian.indexOf(char));
      });
  }

  function normalizePhone(value) {
    var text = normalizeDigits(value).trim();
    var digits = text.replace(/\D/g, "");
    if (!digits) {
      return "";
    }
    return text.charAt(0) === "+" ? "+" + digits : digits;
  }

  function validateField(name) {
    var field = fieldByName(name);
    var rawValue = field ? String(field.value || "").trim() : "";

    if (name === "notes") {
      if (rawValue.length > 300) {
        return "الملاحظات طويلة جداً. الحد الأقصى 300 حرف.";
      }
      return "";
    }

    if (!rawValue) {
      return name === "quantity" ? "يرجى إدخال الكمية." : "هذا الحقل مطلوب.";
    }

    switch (name) {
      case "name": {
        if (rawValue.length < 2) {
          return "يرجى إدخال الاسم الكامل (حرفان على الأقل).";
        }
        if (rawValue.length > 80) {
          return "الاسم طويل جداً. الحد الأقصى 80 حرفاً.";
        }
        return "";
      }
      case "phone": {
        var normalized = normalizePhone(rawValue);
        var digits = normalized.replace(/\D/g, "");
        if (!/^\+?[\d\s().-]+$/.test(normalizeDigits(rawValue))) {
          return "يرجى إدخال رقم هاتف ليبي صحيح باستخدام الأرقام فقط، مثال: 0911234567.";
        }
        if (digits.length < 8 || digits.length > 15) {
          return "يرجى إدخال رقم هاتف ليبي صحيح، مثال: 0911234567.";
        }
        return "";
      }
      case "city": {
        if (rawValue.length < 2) {
          return "يرجى إدخال اسم المدينة (حرفان على الأقل).";
        }
        if (rawValue.length > 80) {
          return "اسم المدينة طويل جداً.";
        }
        return "";
      }
      case "size": {
        return rawValue ? "" : "يرجى اختيار المقاس.";
      }
      case "color": {
        return rawValue ? "" : "يرجى اختيار اللون.";
      }
      case "quantity": {
        var quantity = Number(rawValue);
        if (!Number.isInteger(quantity) || quantity < 1 || quantity > maxQuantity) {
          return "يرجى إدخال كمية من 1 إلى " + maxQuantity + ".";
        }
        return "";
      }
      default:
        return "";
    }
  }

  function showFieldError(name, message) {
    var field = fieldByName(name);
    var error = errorElement(name);
    if (!field || !error) {
      return;
    }
    field.setAttribute("aria-invalid", "true");
    error.textContent = message;
    error.hidden = false;
  }

  function clearFieldError(name) {
    var field = fieldByName(name);
    var error = errorElement(name);
    if (field) {
      field.removeAttribute("aria-invalid");
    }
    if (error) {
      error.textContent = "";
      error.hidden = true;
    }
  }

  function clearAllErrors() {
    Object.keys(FIELD_IDS).forEach(clearFieldError);
    if (errorSummary) {
      errorSummary.hidden = true;
    }
    if (errorList) {
      errorList.replaceChildren();
    }
  }

  function showErrorSummary(errors) {
    if (!errorSummary || !errorList) {
      return;
    }
    errorList.replaceChildren();
    errors.forEach(function (item) {
      var li = document.createElement("li");
      var link = document.createElement("a");
      var fieldId = FIELD_IDS[item.name];
      link.href = "#" + fieldId;
      link.textContent = FIELD_LABELS[item.name] + ": " + item.message;
      li.appendChild(link);
      errorList.appendChild(li);
    });
    errorSummary.hidden = false;
    errorSummary.focus();
  }

  function validateForm() {
    var errors = [];
    REQUIRED.forEach(function (name) {
      if (!fieldExists(name)) {
        return;
      }
      var message = validateField(name);
      if (message) {
        errors.push({ name: name, message: message });
        showFieldError(name, message);
      } else {
        clearFieldError(name);
      }
    });
    var notesMessage = validateField("notes");
    if (notesMessage) {
      errors.push({ name: "notes", message: notesMessage });
      showFieldError("notes", notesMessage);
    }
    return errors;
  }

  function setLoading(loading) {
    if (submitButton) {
      submitButton.disabled = loading;
      submitButton.setAttribute("aria-busy", loading ? "true" : "false");
    }
    form.setAttribute("aria-busy", loading ? "true" : "false");
    if (submitLabel) {
      submitLabel.textContent = loading ? "جارٍ إرسال الطلب…" : "تأكيد الحجز";
    }
  }

  function clearStatus() {
    if (!formStatus) {
      return;
    }
    formStatus.hidden = true;
    formStatus.replaceChildren();
  }

  function appendContactLinks(container) {
    var links = [];
    if (facebookUrl) {
      links.push({ href: facebookUrl, label: "فيسبوك" });
    }
    if (phoneHref && phoneDisplay) {
      links.push({ href: phoneHref, label: phoneDisplay });
    }
    if (!links.length) {
      return;
    }
    container.appendChild(document.createTextNode(" تواصلي معنا عبر "));
    links.forEach(function (item, index) {
      if (index > 0) {
        container.appendChild(document.createTextNode(" أو "));
      }
      var link = document.createElement("a");
      link.href = item.href;
      link.textContent = item.label;
      if (item.href.indexOf("tel:") === 0) {
        link.setAttribute("dir", "ltr");
      }
      container.appendChild(link);
    });
    container.appendChild(document.createTextNode("."));
  }

  function showStatus(message) {
    if (!formStatus) {
      return;
    }
    formStatus.replaceChildren();
    formStatus.appendChild(document.createTextNode(message));
    appendContactLinks(formStatus);
    formStatus.hidden = false;
  }

  function readFormData() {
    var fields = {};
    Object.keys(FIELD_IDS).forEach(function (name) {
      var field = fieldByName(name);
      fields[name] = field ? String(field.value || "").trim() : "";
    });
    fields.phone = normalizePhone(fields.phone);
    return fields;
  }

  function readAttribution() {
    if (window.EVA && typeof window.EVA.getAttribution === "function") {
      return window.EVA.getAttribution() || {};
    }
    return {};
  }

  function currentVariant() {
    if (window.EVA_CATALOG && typeof window.EVA_CATALOG.getCurrent === "function") {
      var product = window.EVA_CATALOG.getCurrent();
      if (product) {
        return window.EVA_CATALOG.findVariant(
          product,
          String(fieldByName("size") ? fieldByName("size").value : ""),
          String(fieldByName("color") ? fieldByName("color").value : "")
        );
      }
    }
    return null;
  }

  function buildPayload() {
    var fields = readFormData();
    var attribution = readAttribution();
    var variant = currentVariant();
    var variantId = String(
      (variant && variant.variant_id) || form.getAttribute("data-variant-id") || ""
    ).trim();
    var productId = String(form.getAttribute("data-product-id") || "").trim();
    var quantity = Number(fields.quantity) || 0;
    var price = Number(form.getAttribute("data-price")) || 0;
    var productName = String(form.getAttribute("data-product-name") || "").slice(0, 140);

    return {
      /* The Apps Script booking API expects an items array. */
      items: [
        {
          product_id: /^\d+$/.test(productId) ? Number(productId) : productId,
          variant_id: variantId,
          quantity: quantity,
          price: price,
          size: fields.size.slice(0, 20),
          color: fields.color.slice(0, 40)
        }
      ],
      /* Customer details — flat fields plus a portable nested copy. */
      customer_name: fields.name.slice(0, 80),
      name: fields.name.slice(0, 80),
      customer_phone: fields.phone.slice(0, 20),
      phone: fields.phone.slice(0, 20),
      customer_city: fields.city.slice(0, 80),
      city: fields.city.slice(0, 80),
      customer_address: fields.city.slice(0, 80),
      address: fields.city.slice(0, 80),
      notes: fields.notes.slice(0, 300),
      customer: {
        name: fields.name.slice(0, 80),
        phone: fields.phone.slice(0, 20),
        city: fields.city.slice(0, 80),
        address: fields.city.slice(0, 80),
        notes: fields.notes.slice(0, 300)
      },
      currency: String(config.currencyCode || "LYD"),
      product_name: productName,
      total: quantity * price,
      language: document.documentElement.lang || "ar",
      submitted_at: new Date().toISOString(),
      page_url: window.location.href.slice(0, 700),
      source: String(attribution.utm_source || "").slice(0, 120),
      medium: String(attribution.utm_medium || "").slice(0, 120),
      campaign: String(attribution.utm_campaign || "").slice(0, 120),
      content: String(attribution.utm_content || "").slice(0, 120),
      term: String(attribution.utm_term || "").slice(0, 120),
      fbclid: String(attribution.fbclid || "").slice(0, 240),
      gclid: String(attribution.gclid || "").slice(0, 240),
      referrer: String(attribution.referrer || "").slice(0, 700),
      landing_page: String(attribution.landing_page || "").slice(0, 700),
      website: form.elements.namedItem("website") ? form.elements.namedItem("website").value : ""
    };
  }

  function demoOrderId() {
    var key = "eva_demo_orders_v1";
    var orders = [];
    try {
      orders = JSON.parse(window.sessionStorage.getItem(key) || "[]");
      if (!Array.isArray(orders)) {
        orders = [];
      }
    } catch (error) {
      orders = [];
    }
    var id = "EVA-DEMO-" + String(orders.length + 1).padStart(4, "0");
    orders.push({ orderId: id, createdAt: new Date().toISOString() });
    try {
      window.sessionStorage.setItem(key, JSON.stringify(orders.slice(-30)));
    } catch (error) {
      /* ignore storage limits */
    }
    return id;
  }

  function sendBooking(payload) {
    var controller = new AbortController();
    var timeout = window.setTimeout(function () {
      controller.abort();
    }, 25000);

    return fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "text/plain;charset=utf-8" },
      body: JSON.stringify(payload),
      signal: controller.signal,
      redirect: "follow"
    })
      .then(function (response) {
        return response.text().then(function (text) {
          var data = {};
          try {
            data = JSON.parse(text);
          } catch (error) {
            throw new Error("BAD_RESPONSE");
          }
          if (!response.ok || data.status !== "success") {
            var serverError = data && (data.message || data.error);
            var failure = new Error(serverError ? "SERVER_ERROR" : "REQUEST_FAILED");
            failure.serverMessage = serverError ? String(serverError) : "";
            throw failure;
          }
          return data;
        });
      })
      .finally(function () {
        window.clearTimeout(timeout);
      });
  }

  function showSuccess(payload, orderId, demo) {
    if (!successPanel) {
      return;
    }
    if (successName) {
      successName.textContent = payload.customer_name;
    }
    if (successPhone) {
      successPhone.textContent = payload.customer_phone;
    }
    if (successProduct) {
      successProduct.textContent = payload.product_name || "القطعة";
    }
    if (successOrder) {
      successOrder.textContent = orderId || "—";
    }
    if (successDemoNote) {
      successDemoNote.hidden = !demo;
    }
    if (successFacebook) {
      if (facebookUrl) {
        successFacebook.href = facebookUrl;
        successFacebook.hidden = false;
      } else {
        successFacebook.hidden = true;
      }
    }
    form.hidden = true;
    successPanel.hidden = false;
    clearStatus();
    if (errorSummary) {
      errorSummary.hidden = true;
    }
    if (successTitle) {
      successTitle.focus();
    } else {
      successPanel.focus();
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    clearStatus();

    var honeypot = form.elements.namedItem("website");
    if (honeypot && honeypot.value) {
      return;
    }

    var errors = validateForm();
    if (errors.length) {
      showErrorSummary(errors);
      return;
    }

    if (errorSummary) {
      errorSummary.hidden = true;
    }

    var payload = buildPayload();

    if (isDemo) {
      setLoading(true);
      window.setTimeout(function () {
        setLoading(false);
        showSuccess(payload, demoOrderId(), true);
      }, 550);
      return;
    }

    if (!/^https:\/\//i.test(endpoint)) {
      setLoading(false);
      showStatus(
        "الحجز الإلكتروني قيد التفعيل حالياً. لإتمام الحجز الآن،"
      );
      return;
    }

    setLoading(true);
    sendBooking(payload)
      .then(function (data) {
        setLoading(false);
        showSuccess(payload, data.order_id || data.orderId || "", false);
      })
      .catch(function (error) {
        setLoading(false);
        if (error && error.name === "AbortError") {
          showStatus("انتهت مهلة الإرسال. تحققي من اتصال الإنترنت وحاولي مرة أخرى، أو");
        } else if (error && error.message === "SERVER_ERROR" && error.serverMessage) {
          showStatus(error.serverMessage + " — أو تواصلي معنا عبر");
        } else if (error && error.message === "BAD_RESPONSE") {
          showStatus("تم استلام الطلب لكن تعذّر تأكيده. حاولي مرة أخرى، أو");
        } else {
          showStatus("تعذّر إرسال الحجز. تحققي من اتصال الإنترنت وحاولي مرة أخرى، أو");
        }
      });
  });

  form.addEventListener("focusout", function (event) {
    var name = event.target && event.target.name;
    if (!name || !FIELD_IDS[name] || name === "notes") {
      return;
    }
    var value = String(event.target.value || "").trim();
    if (!value) {
      return;
    }
    var message = validateField(name);
    if (message) {
      showFieldError(name, message);
    } else {
      clearFieldError(name);
    }
  });

  form.addEventListener("input", function (event) {
    var name = event.target && event.target.name;
    if (!name || !FIELD_IDS[name] || name === "notes") {
      return;
    }
    if (event.target.getAttribute("aria-invalid") === "true") {
      var message = validateField(name);
      if (message) {
        showFieldError(name, message);
      } else {
        clearFieldError(name);
      }
    }
  });

  form.addEventListener("change", function (event) {
    var name = event.target && event.target.name;
    if (!name || !FIELD_IDS[name]) {
      return;
    }
    var message = validateField(name);
    if (message && event.target.getAttribute("aria-invalid") === "true") {
      showFieldError(name, message);
    } else if (!message) {
      clearFieldError(name);
    }
  });

  if (errorList) {
    errorList.addEventListener("click", function (event) {
      var link = event.target.closest ? event.target.closest("a[href^='#']") : null;
      if (!link) {
        return;
      }
      var target = document.getElementById(link.getAttribute("href").slice(1));
      if (target) {
        event.preventDefault();
        target.focus();
        target.scrollIntoView({ block: "center", behavior: "smooth" });
      }
    });
  }

  if (resetButton) {
    resetButton.addEventListener("click", function () {
      form.hidden = false;
      if (successPanel) {
        successPanel.hidden = true;
      }
      form.reset();
      var quantity = fieldByName("quantity");
      if (quantity) {
        quantity.value = "1";
      }
      clearAllErrors();
      clearStatus();
      setLoading(false);
      var firstField = fieldByName("name");
      if (firstField) {
        firstField.focus();
        form.scrollIntoView({ block: "center", behavior: "smooth" });
      }
    });
  }
})();
