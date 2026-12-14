/* EVA Boutique — live catalog loader (products from the store database). */
(function () {
  "use strict";

  var config = window.EVA_CONFIG || {};
  var endpoint = String(config.catalogEndpoint || config.bookingEndpoint || "").trim();
  var CACHE_KEY = "eva_catalog_v1";
  var CACHE_TTL = 3 * 60 * 1000;
  var PLACEHOLDER = "assets/img/product-placeholder.svg";

  var CATEGORY_AR = {
    Dresses: "فساتين",
    Dress: "فساتين",
    Bags: "حقائب",
    Bag: "حقائب",
    Shoes: "أحذية",
    Shoe: "أحذية",
    Accessories: "إكسسوارات",
    Accessory: "إكسسوارات",
    Abayas: "عبايات",
    Abaya: "عبايات",
    Suits: "بدل",
    Suit: "بدل",
    Sets: "أطقم",
    Set: "أطقم"
  };

  var state = {
    categories: [],
    products: [],
    active: "all",
    current: null
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function categoryLabel(name) {
    var key = String(name === undefined || name === null ? "" : name).trim();
    return CATEGORY_AR[key] || key || "منتجات";
  }

  function formatMoney(value) {
    var number = Number(value);
    if (!isFinite(number)) {
      return "—";
    }
    return number.toLocaleString("en-US", { maximumFractionDigits: 2 });
  }

  function imageUrl(value) {
    var text = String(value === undefined || value === null ? "" : value).trim();
    if (/^https?:\/\//i.test(text) || /^assets\//.test(text)) {
      return text;
    }
    return PLACEHOLDER;
  }

  function categoryOf(product) {
    for (var i = 0; i < state.categories.length; i += 1) {
      if (String(state.categories[i].category_id) === String(product.category_id)) {
        return state.categories[i];
      }
    }
    return null;
  }

  function variantsOf(product) {
    return Array.isArray(product && product.variants) ? product.variants : [];
  }

  function availableVariants(product) {
    return variantsOf(product).filter(function (variant) {
      return (Number(variant.quantity) || 0) > 0;
    });
  }

  function productQuantity(product) {
    var variants = variantsOf(product);
    if (!variants.length) {
      return Number(product.quantity) || 0;
    }
    return variants.reduce(function (total, variant) {
      return total + (Number(variant.quantity) || 0);
    }, 0);
  }

  function stockInfo(product) {
    var quantity = productQuantity(product);
    if (quantity <= 0) {
      return { key: "sold_out", label: "غير متوفر", note: "هذه القطعة غير متوفرة حالياً. تواصلي معنا لمعرفة موعد التوفر." };
    }
    if (quantity <= 3) {
      return { key: "low_stock", label: "كمية محدودة", note: "الكمية المتوفرة محدودة — احجزي الآن قبل نفادها." };
    }
    return { key: "in_stock", label: "متوفر", note: "جاهز للحجز — سنؤكد التوفر والمقاس عند التواصل." };
  }

  function uniqueValues(variants, key) {
    var seen = {};
    var values = [];
    variants.forEach(function (variant) {
      var value = String(variant[key] === undefined || variant[key] === null ? "" : variant[key]).trim();
      if (value && !seen[value]) {
        seen[value] = true;
        values.push(value);
      }
    });
    return values;
  }

  function findVariant(product, size, color) {
    var variants = variantsOf(product);
    for (var i = 0; i < variants.length; i += 1) {
      var variant = variants[i];
      if (
        String(variant.size) === String(size) &&
        String(variant.color) === String(color) &&
        (Number(variant.quantity) || 0) > 0
      ) {
        return variant;
      }
    }
    return null;
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined) {
      node.textContent = text;
    }
    return node;
  }

  function setText(id, value) {
    var node = byId(id);
    if (node) {
      node.textContent = value;
    }
  }

  function setStatus(message, isError) {
    var status = byId("catalog-status");
    if (!status) {
      return;
    }
    status.textContent = message || "";
    status.hidden = !message;
    status.classList.toggle("catalog-status--error", !!isError);
  }

  function readCache() {
    try {
      var raw = window.sessionStorage.getItem(CACHE_KEY);
      if (!raw) {
        return null;
      }
      var parsed = JSON.parse(raw);
      if (!parsed || !Array.isArray(parsed.products)) {
        return null;
      }
      if (Date.now() - Number(parsed.savedAt || 0) > CACHE_TTL) {
        return null;
      }
      return parsed;
    } catch (error) {
      return null;
    }
  }

  function writeCache(data) {
    try {
      window.sessionStorage.setItem(
        CACHE_KEY,
        JSON.stringify({ savedAt: Date.now(), categories: data.categories, products: data.products })
      );
    } catch (error) {
      /* Storage may be blocked; the site still works without it. */
    }
  }

  function normalize(data) {
    if (!data || data.status !== "success") {
      throw new Error((data && data.message) || "تعذّر تحميل المنتجات.");
    }
    var categories = (Array.isArray(data.categories) ? data.categories : []).filter(function (category) {
      return !category.status || String(category.status).toLowerCase() === "active";
    });
    var products = (Array.isArray(data.products) ? data.products : []).filter(function (product) {
      return product && (!product.status || String(product.status).toLowerCase() === "active");
    });
    return { categories: categories, products: products };
  }

  function fetchCatalog() {
    if (!endpoint) {
      return Promise.reject(new Error("لم يتم ربط قاعدة البيانات بالموقع بعد."));
    }
    var controller = new AbortController();
    var timeout = window.setTimeout(function () {
      controller.abort();
    }, 20000);
    return fetch(endpoint, {
      method: "GET",
      cache: "no-store",
      redirect: "follow",
      signal: controller.signal
    })
      .then(function (response) {
        if (!response.ok) {
          throw new Error("تعذّر الاتصال بقاعدة البيانات.");
        }
        return response.json();
      })
      .then(normalize)
      .finally(function () {
        window.clearTimeout(timeout);
      });
  }

  function loadCatalog(force) {
    if (!force) {
      var cached = readCache();
      if (cached) {
        state.categories = cached.categories;
        state.products = cached.products;
        return Promise.resolve(cached);
      }
    }
    return fetchCatalog().then(function (data) {
      state.categories = data.categories;
      state.products = data.products;
      writeCache(data);
      return data;
    });
  }

  /* ------------------------------------------------------------- home grid */

  function renderFilter() {
    var container = byId("category-filter");
    if (!container) {
      return;
    }
    container.replaceChildren();
    var used = {};
    state.products.forEach(function (product) {
      used[String(product.category_id)] = true;
    });
    var categories = state.categories.filter(function (category) {
      return used[String(category.category_id)];
    });

    function chip(label, value) {
      var button = element("button", "filter-chip", label);
      button.type = "button";
      button.setAttribute("data-category", value);
      var pressed = String(state.active) === String(value);
      button.setAttribute("aria-pressed", pressed ? "true" : "false");
      button.addEventListener("click", function () {
        state.active = value;
        renderFilter();
        renderGrid();
      });
      return button;
    }

    container.appendChild(chip("الكل", "all"));
    categories.forEach(function (category) {
      container.appendChild(chip(categoryLabel(category.category_name), String(category.category_id)));
    });
    container.hidden = categories.length < 2;
  }

  function productCard(product) {
    var stock = stockInfo(product);
    var category = categoryOf(product);
    var article = element("article", "product-card");
    var link = element("a", "product-media");
    link.href = "product.html?id=" + encodeURIComponent(product.product_id);
    link.setAttribute("aria-label", "عرض تفاصيل " + product.product_name);

    var image = document.createElement("img");
    image.src = imageUrl(product.image_url);
    image.alt = product.product_name || "صورة المنتج";
    image.width = 800;
    image.height = 1000;
    image.loading = "lazy";
    image.decoding = "async";
    image.addEventListener("error", function () {
      image.src = PLACEHOLDER;
    });
    link.appendChild(image);
    article.appendChild(link);

    var body = element("div", "product-body");
    var stockLine = element("p", "stock stock--" + stock.key);
    stockLine.appendChild(element("span", "stock-dot"));
    stockLine.lastChild.setAttribute("aria-hidden", "true");
    stockLine.appendChild(document.createTextNode(stock.label));
    body.appendChild(stockLine);

    if (category) {
      var eyebrow = element("p", "product-category", categoryLabel(category.category_name));
      body.appendChild(eyebrow);
    }

    var heading = element("h3");
    var titleLink = element("a", null, product.product_name || "قطعة");
    titleLink.href = link.href;
    heading.appendChild(titleLink);
    body.appendChild(heading);

    var price = element("p", "price", formatMoney(product.price) + " ");
    price.appendChild(element("span", null, config.currency || ""));
    body.appendChild(price);

    var cta = element("a", "btn btn-outline", "عرض التفاصيل");
    cta.href = link.href;
    body.appendChild(cta);

    article.appendChild(body);
    return article;
  }

  function renderGrid() {
    var grid = byId("product-grid");
    if (!grid) {
      return;
    }
    grid.replaceChildren();
    var products = state.products.filter(function (product) {
      return state.active === "all" || String(product.category_id) === String(state.active);
    });

    if (!products.length) {
      var empty = element("p", "catalog-empty");
      empty.appendChild(document.createTextNode("لا توجد قطع متاحة في هذا القسم حالياً. "));
      if (config.facebook) {
        var fb = element("a", null, "تابعينا على فيسبوك");
        fb.href = config.facebook;
        empty.appendChild(fb);
        empty.appendChild(document.createTextNode(" لمعرفة الجديد."));
      }
      grid.appendChild(empty);
      return;
    }
    products.forEach(function (product) {
      grid.appendChild(productCard(product));
    });
  }

  function initHome() {
    if (!byId("product-grid")) {
      return;
    }
    setStatus("جارٍ تحميل القطع…");
    loadCatalog(false)
      .then(function () {
        setStatus("");
        renderFilter();
        renderGrid();
        window.dispatchEvent(new CustomEvent("eva:catalog-ready"));
      })
      .catch(function (error) {
        setStatus(
          (error && error.name === "AbortError"
            ? "انتهت مهلة تحميل المنتجات."
            : (error && error.message) || "تعذّر تحميل المنتجات.") +
            " تحققي من اتصال الإنترنت أو تواصلي معنا.",
          true
        );
        var grid = byId("product-grid");
        if (grid) {
          grid.replaceChildren();
          var retry = element("button", "btn btn-outline", "إعادة المحاولة");
          retry.type = "button";
          retry.addEventListener("click", function () {
            initHome();
          });
          grid.appendChild(retry);
        }
      });
  }

  /* ----------------------------------------------------------- product page */

  function productFromUrl() {
    var params = new URLSearchParams(window.location.search);
    var id = params.get("id") || params.get("product_id") || params.get("product");
    if (!id && state.products.length === 1) {
      return state.products[0];
    }
    for (var i = 0; i < state.products.length; i += 1) {
      if (String(state.products[i].product_id) === String(id)) {
        return state.products[i];
      }
    }
    return null;
  }

  function showProductError() {
    var status = byId("product-status");
    var layout = byId("product-layout");
    var error = byId("product-error");
    if (status) {
      status.hidden = true;
    }
    if (layout) {
      layout.hidden = true;
    }
    if (error) {
      error.hidden = false;
    }
  }

  function setProductImage(id, src, alt) {
    var image = byId(id);
    if (!image) {
      return;
    }
    image.src = src;
    image.alt = alt;
    image.addEventListener("error", function () {
      image.src = PLACEHOLDER;
    });
  }

  function updateStockText(prefix, stock) {
    var line = byId(prefix + "-stock");
    var label = byId(prefix + "-stock-label");
    if (line) {
      line.className = "stock stock--" + stock.key;
    }
    if (label) {
      label.textContent = stock.label;
    }
  }

  function syncVariant() {
    var form = byId("booking-form");
    var product = state.current;
    if (!form || !product) {
      return null;
    }
    var size = form.elements.namedItem("size").value;
    var color = form.elements.namedItem("color").value;
    var variant = findVariant(product, size, color);
    var submit = byId("submit-booking");
    var quantity = form.elements.namedItem("quantity");
    var hint = byId("quantity-hint");

    if (!variant) {
      form.setAttribute("data-variant-id", "");
      if (submit) {
        submit.disabled = !size || !color;
      }
      if (quantity) {
        quantity.max = String(Number(config.maxQuantity) || 10);
      }
      if (hint) {
        hint.textContent = size && color ? "هذا المقاس واللون غير متوفرين. اختاري ترکیبة أخرى." : "اختاري المقاس واللون لعرض الكمية المتاحة.";
      }
      return null;
    }

    form.setAttribute("data-variant-id", variant.variant_id);
    var available = Number(variant.quantity) || 0;
    var max = Math.max(1, Math.min(available, Number(config.maxQuantity) || 10));
    if (quantity) {
      quantity.max = String(max);
      if ((Number(quantity.value) || 1) > max) {
        quantity.value = String(max);
      }
    }
    if (hint) {
      hint.textContent = "الكمية المتاحة من هذا المقاس واللون: " + available + ".";
    }
    setText("product-sku", variant.sku || "—");
    if (submit) {
      submit.disabled = false;
    }
    return variant;
  }

  function fillOptions(select, values, placeholder) {
    if (!select) {
      return;
    }
    var previous = select.value;
    select.replaceChildren();
    var first = document.createElement("option");
    first.value = "";
    first.textContent = placeholder;
    select.appendChild(first);
    values.forEach(function (value) {
      var option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      select.appendChild(option);
    });
    if (values.indexOf(previous) !== -1) {
      select.value = previous;
    }
  }

  function refreshVariantFields() {
    var form = byId("booking-form");
    var product = state.current;
    if (!form || !product) {
      return;
    }
    var variants = availableVariants(product);
    var sizeSelect = form.elements.namedItem("size");
    var colorSelect = form.elements.namedItem("color");
    var chosenSize = sizeSelect.value;
    var chosenColor = colorSelect.value;

    var colorsForSize = variants.filter(function (variant) {
      return !chosenSize || String(variant.size) === chosenSize;
    });
    var sizesForColor = variants.filter(function (variant) {
      return !chosenColor || String(variant.color) === chosenColor;
    });

    fillOptions(sizeSelect, uniqueValues(sizesForColor, "size"), "اختاري المقاس");
    fillOptions(colorSelect, uniqueValues(colorsForSize, "color"), "اختاري اللون");
    if (chosenSize && sizeSelect.querySelector('option[value="' + chosenSize.replace(/"/g, '\\"') + '"]')) {
      sizeSelect.value = chosenSize;
    }
    if (chosenColor && colorSelect.querySelector('option[value="' + chosenColor.replace(/"/g, '\\"') + '"]')) {
      colorSelect.value = chosenColor;
    }
    syncVariant();
  }

  function initProductPage() {
    if (!byId("product-layout") && !byId("product-error")) {
      return;
    }
    loadCatalog(false)
      .then(function () {
        var product = productFromUrl();
        if (!product) {
          showProductError();
          return;
        }
        state.current = product;
        var stock = stockInfo(product);
        var category = categoryOf(product);
        var pageUrl = window.location.href.split("#")[0];

        document.title = (product.product_name || "تفاصيل القطعة") + " — " + (config.storeName || "بوتيك ايڤا Eva Boutique");
        var descriptionMeta = document.querySelector('meta[name="description"]');
        if (descriptionMeta && product.description) {
          descriptionMeta.setAttribute("content", String(product.description).slice(0, 160));
        }

        setText("product-crumb", product.product_name || "تفاصيل القطعة");
        setText("product-title", product.product_name || "قطعة");
        setText("product-price", formatMoney(product.price));
        setText("product-description", product.description || "");
        setText("product-category", category ? categoryLabel(category.category_name) : "بوتيك ايڤا Eva Boutique");
        setProductImage("product-image", imageUrl(product.image_url), product.product_name || "صورة المنتج");
        setProductImage("booking-product-image", imageUrl(product.image_url), product.product_name || "صورة المنتج");

        updateStockText("product", stock);
        updateStockText("booking-product", stock);
        setText("product-stock-note", stock.note);
        setText("booking-product-name", product.product_name || "القطعة");
        setText("booking-product-price", formatMoney(product.price));

        var variants = availableVariants(product);
        setText("product-sizes", uniqueValues(variants, "size").join("، ") || "—");
        setText("product-colors", uniqueValues(variants, "color").join("، ") || "—");
        setText("product-sku", variants.length ? variants[0].sku || "—" : "—");

        var layout = byId("product-layout");
        var status = byId("product-status");
        var booking = byId("booking");
        var unavailable = byId("product-unavailable");
        if (status) {
          status.hidden = true;
        }

        if (productQuantity(product) <= 0 || !variants.length) {
          if (unavailable) {
            unavailable.hidden = false;
          }
          if (booking) {
            booking.hidden = true;
          }
          if (layout) {
            layout.hidden = false;
          }
          window.dispatchEvent(new CustomEvent("eva:catalog-ready", { detail: product }));
          return;
        }

        if (layout) {
          layout.hidden = false;
        }
        if (booking) {
          booking.hidden = false;
        }

        var form = byId("booking-form");
        if (form) {
          form.setAttribute("data-product-id", String(product.product_id));
          form.setAttribute("data-product-name", product.product_name || "");
          form.setAttribute("data-product-url", pageUrl);
          form.setAttribute("data-price", String(Number(product.price) || 0));
          form.setAttribute("data-variant-id", "");

          var sizeSelect = form.elements.namedItem("size");
          var colorSelect = form.elements.namedItem("color");
          fillOptions(sizeSelect, uniqueValues(variants, "size"), "اختاري المقاس");
          fillOptions(colorSelect, uniqueValues(variants, "color"), "اختاري اللون");
          sizeSelect.addEventListener("change", refreshVariantFields);
          colorSelect.addEventListener("change", refreshVariantFields);
          refreshVariantFields();
        }

        window.dispatchEvent(new CustomEvent("eva:catalog-ready", { detail: product }));
      })
      .catch(function (error) {
        var status = byId("product-status");
        if (status) {
          status.textContent =
            (error && error.name === "AbortError"
              ? "انتهت مهلة تحميل تفاصيل القطعة."
              : (error && error.message) || "تعذّر تحميل تفاصيل القطعة.") +
            " تحققي من اتصال الإنترنت وحاولي مرة أخرى.";
          status.hidden = false;
        }
        var layout = byId("product-layout");
        if (layout) {
          layout.hidden = true;
        }
      });
  }

  window.EVA_CATALOG = {
    load: loadCatalog,
    getCurrent: function () {
      return state.current;
    },
    findVariant: findVariant,
    refresh: function () {
      return loadCatalog(true).then(function (data) {
        if (byId("product-grid")) {
          renderFilter();
          renderGrid();
        }
        return data;
      });
    }
  };

  document.addEventListener("DOMContentLoaded", function () {
    initHome();
    initProductPage();
  });
})();
