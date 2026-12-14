/* EVA Boutique — shared page behaviour (no dependencies). */
(function () {
  "use strict";

  var ATTRIBUTION_KEY = "eva_attribution_v1";
  var ATTRIBUTION_FIELDS = [
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_content",
    "utm_term",
    "fbclid",
    "gclid"
  ];

  function readAttribution() {
    try {
      var raw = window.sessionStorage.getItem(ATTRIBUTION_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch (error) {
      return {};
    }
  }

  function saveAttribution(data) {
    try {
      window.sessionStorage.setItem(ATTRIBUTION_KEY, JSON.stringify(data));
    } catch (error) {
      /* Private browsing may block storage; the form still works. */
    }
  }

  function captureAttribution() {
    var data = readAttribution();
    var changed = false;

    try {
      var params = new URLSearchParams(window.location.search);
      ATTRIBUTION_FIELDS.forEach(function (key) {
        var value = params.get(key);
        if (value) {
          data[key] = String(value).slice(0, 240);
          changed = true;
        }
      });
    } catch (error) {
      /* Older browsers: ignore URL parsing. */
    }

    if (!data.landing_page) {
      data.landing_page = window.location.href.slice(0, 700);
      changed = true;
    }
    if (document.referrer && !data.referrer) {
      data.referrer = document.referrer.slice(0, 700);
      changed = true;
    }
    if (changed) {
      saveAttribution(data);
    }
    return data;
  }

  var attribution = captureAttribution();

  window.EVA = window.EVA || {};
  window.EVA.getAttribution = function () {
    return readAttribution();
  };

  /* ---------------------------------------------------------------- gallery */
  var mainImage = document.getElementById("gallery-main-img");
  var thumbs = Array.prototype.slice.call(document.querySelectorAll(".thumb"));

  if (mainImage && thumbs.length) {
    thumbs.forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        var nextSrc = thumb.getAttribute("data-src");
        var nextAlt = thumb.getAttribute("data-alt");
        if (!nextSrc) {
          return;
        }
        mainImage.src = nextSrc;
        if (nextAlt) {
          mainImage.alt = nextAlt;
        }
        thumbs.forEach(function (item) {
          item.setAttribute("aria-pressed", item === thumb ? "true" : "false");
        });
      });
    });
  }

  /* -------------------------------------------------------------- copy link */
  var copyButtons = Array.prototype.slice.call(document.querySelectorAll("[data-copy-link]"));
  var copyFeedback = document.getElementById("copy-feedback");

  function legacyCopy(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.insetBlockStart = "-9999px";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (error) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  }

  function announceCopy(message, isError) {
    if (!copyFeedback) {
      return;
    }
    copyFeedback.textContent = message;
    copyFeedback.style.color = isError ? "#8e2f2f" : "";
  }

  copyButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      var cleanUrl = window.location.href.split("#")[0].split("?")[0];
      var originalLabel = button.textContent;

      function done(ok) {
        if (ok) {
          button.textContent = "تم نسخ الرابط";
          announceCopy("تم نسخ رابط صفحة المنتج.");
          window.setTimeout(function () {
            button.textContent = originalLabel;
          }, 4000);
        } else {
          announceCopy("تعذّر نسخ الرابط تلقائياً. يمكنك نسخه من شريط عنوان المتصفح.", true);
        }
      }

      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(cleanUrl).then(function () {
          done(true);
        }).catch(function () {
          done(legacyCopy(cleanUrl));
        });
      } else {
        done(legacyCopy(cleanUrl));
      }
    });
  });
})();
