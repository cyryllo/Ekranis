// SPDX-FileCopyrightText: 2026 Cyryl Sochacki
// SPDX-License-Identifier: AGPL-3.0-only
// Drobne zachowania panelu. Reszta interakcji to HTMX (atrybuty hx-*).
(function () {
  "use strict";

  // Teksty w języku użytkownika: base.html wstawia je jako JSON (#panel-texts). „{n}” itp. to wstawki.
  var TEXTS = {};
  try { TEXTS = JSON.parse(document.getElementById("panel-texts").textContent); } catch (e) { /* zostają polskie */ }
  function tr(key, fallback, values) {
    var text = TEXTS[key] || fallback;
    Object.keys(values || {}).forEach(function (name) { text = text.split("{" + name + "}").join(values[name]); });
    return text;
  }

  // Zaznacz wszystkie + licznik zaznaczonych + włączanie przycisków akcji zbiorczych.
  function refreshBulk(form) {
    var boxes = form.querySelectorAll("input[data-row-check]");
    var checked = form.querySelectorAll("input[data-row-check]:checked").length;
    var counter = form.querySelector("[data-bulk-count]");
    if (counter) counter.textContent = tr("selected", "Zaznaczone: {n}", { n: checked });
    form.querySelectorAll("[data-bulk-action]").forEach(function (b) { b.disabled = checked === 0; });
    var all = form.querySelector("input[data-check-all]");
    if (all) all.checked = boxes.length > 0 && checked === boxes.length;
  }
  document.addEventListener("change", function (e) {
    var t = e.target;
    var form = t.closest("form[data-bulk]");
    if (!form) return;
    if (t.matches("input[data-check-all]")) {
      form.querySelectorAll("input[data-row-check]").forEach(function (b) { b.checked = t.checked; });
    }
    refreshBulk(form);
  });
  document.querySelectorAll("form[data-bulk]").forEach(refreshBulk);

  // Strefa upuszczania plików: przeciągnięte pliki trafiają do <input type=file> i formularz się wysyła.
  document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
    var input = zone.querySelector("input[type=file]");
    var form = zone.closest("form");
    ["dragenter", "dragover"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("over"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.remove("over"); });
    });
    zone.addEventListener("drop", function (e) {
      if (!input || !e.dataTransfer || !e.dataTransfer.files.length) return;
      input.files = e.dataTransfer.files;
      form.requestSubmit();
    });
    if (input && input.hasAttribute("data-autosubmit")) {
      input.addEventListener("change", function () { if (input.files.length) form.requestSubmit(); });
    }
  });

  // Formularze z data-confirm pytają przed wysłaniem (np. usuwanie).
  document.addEventListener("submit", function (e) {
    var msg = e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) e.preventDefault();
  });
  // Biblioteka: duży podgląd w oknie (wideo z odtwarzaczem albo obraz). Delegacja, bo siatkę podmienia HTMX.
  var dialog = document.querySelector("[data-preview-dialog]");
  if (dialog) {
    var body = dialog.querySelector("[data-preview-body]");
    var close = function () { if (dialog.open) dialog.close(); };
    document.addEventListener("click", function (e) {
      var trigger = e.target.closest("[data-preview]");
      if (!trigger) return;
      e.preventDefault();
      body.textContent = "";
      var media;
      if (trigger.getAttribute("data-preview-kind") === "video") {
        media = document.createElement("video");
        media.controls = true;
        media.autoplay = true;
        media.playsInline = true;
        media.preload = "metadata";
      } else {
        media = document.createElement("img");
        media.alt = trigger.getAttribute("data-preview-title") || "";
      }
      media.src = trigger.getAttribute("data-preview-src");
      body.appendChild(media);
      dialog.querySelector("[data-preview-heading]").textContent = trigger.getAttribute("data-preview-title") || tr("preview", "Podgląd");
      dialog.querySelector("[data-preview-editlink]").href = trigger.getAttribute("data-preview-edit") || "#";
      dialog.showModal();
    });
    dialog.querySelector("[data-preview-close]").addEventListener("click", close);
    // „Edytuj” i powrót przyciskiem Wstecz: przeglądarka odtwarza stronę z pamięci razem z otwartym,
    // pustym oknem. Zamykamy je przed wyjściem i po każdym powrocie na stronę.
    dialog.querySelector("[data-preview-editlink]").addEventListener("click", close);
    window.addEventListener("pagehide", close);
    window.addEventListener("pageshow", close);
    dialog.addEventListener("click", function (e) { if (e.target === dialog) close(); });  // klik w tło
    dialog.addEventListener("close", function () { body.textContent = ""; });            // zatrzymuje wideo
  }
  // Pola zależne od wyboru (np. rodzaj NAS): <select data-toggle-sections="x"> pokazuje
  // [data-section="x"][data-value="<wybrana wartość>"]. Delegacja, bo fragment odświeża HTMX.
  function toggleSections(select) {
    var group = select.getAttribute("data-toggle-sections");
    document.querySelectorAll('[data-section="' + group + '"]').forEach(function (el) {
      el.hidden = el.getAttribute("data-value") !== select.value;
    });
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches && e.target.matches("select[data-toggle-sections]")) toggleSections(e.target);
  });
  function initToggles() { document.querySelectorAll("select[data-toggle-sections]").forEach(toggleSections); }
  initToggles();
  document.addEventListener("htmx:afterSwap", initToggles);

  // Wybór godziny: pole tekstowe [data-timepick] z listą co 15 min. Wpis „730”, „7.30”, „7” → 07:30 / 07:00
  // (te same reguły rozumie serwer, więc bez skryptu też działa). Jedna lista na stronę, przypinana pod polem.
  var TIME_RE = /^(\d{1,2})(?:[:., h](\d{1,2})|(\d{2}))?$/;
  function normTime(text) {
    var m = TIME_RE.exec((text || "").trim());
    if (!m) return null;
    var h = +m[1], min = +(m[2] || m[3] || 0);
    if (h > 23 || min > 59) return null;
    return (h < 10 ? "0" : "") + h + ":" + (min < 10 ? "0" : "") + min;
  }
  var pick = { list: null, input: null, active: -1, nav: false };
  function pickList() {
    if (pick.list) return pick.list;
    var ul = document.createElement("ul");
    ul.className = "timepick-list";
    ul.id = "timepick-list";
    ul.setAttribute("role", "listbox");
    ul.hidden = true;
    for (var i = 0; i < 96; i++) {
      var li = document.createElement("li");
      var t = normTime(Math.floor(i / 4) + ":" + ("0" + (i % 4) * 15).slice(-2));
      li.textContent = t;
      li.id = "timepick-" + i;
      li.setAttribute("role", "option");
      li.setAttribute("data-time", t);
      ul.appendChild(li);
    }
    // mousedown zamiast click: pole nie traci fokusu, więc lista nie znika przed wyborem.
    ul.addEventListener("mousedown", function (e) {
      var li = e.target.closest("li[data-time]");
      e.preventDefault();
      if (li) choose(li.getAttribute("data-time"));
    });
    document.body.appendChild(ul);
    pick.list = ul;
    return ul;
  }
  function placeList() {
    if (!pick.input || pick.list.hidden) return;
    var r = pick.input.getBoundingClientRect();
    pick.list.style.left = (r.left + window.scrollX) + "px";
    pick.list.style.top = (r.bottom + window.scrollY + 4) + "px";
    pick.list.style.minWidth = r.width + "px";
  }
  function setActive(index, scroll) {
    var items = pick.list.children;
    if (pick.active >= 0 && items[pick.active]) items[pick.active].classList.remove("on");
    pick.active = index;
    if (index < 0) { pick.input.removeAttribute("aria-activedescendant"); return; }
    var li = items[index];
    li.classList.add("on");
    pick.input.setAttribute("aria-activedescendant", li.id);
    if (scroll) pick.list.scrollTop = li.offsetTop - pick.list.clientHeight / 2 + li.offsetHeight / 2;
  }
  function nearestIndex(value) {
    var t = normTime(value);
    if (!t) return -1;
    var minutes = +t.slice(0, 2) * 60 + +t.slice(3);
    return Math.min(95, Math.ceil(minutes / 15));  // pierwsza pozycja nie wcześniejsza niż wpis
  }
  function openList(input) {
    var ul = pickList();
    pick.input = input;
    input.setAttribute("aria-expanded", "true");
    ul.hidden = false;
    placeList();
    var current = normTime(input.value);
    Array.prototype.forEach.call(ul.children, function (li) {
      li.setAttribute("aria-selected", li.getAttribute("data-time") === current ? "true" : "false");
    });
    var idx = nearestIndex(input.value);
    setActive(idx, true);
    if (idx < 0) ul.scrollTop = ul.children[28].offsetTop;  // puste pole: lista od 7:00
    pick.nav = false;
  }
  function closeList() {
    if (!pick.list || pick.list.hidden) return;
    pick.list.hidden = true;
    if (pick.input) {
      pick.input.setAttribute("aria-expanded", "false");
      pick.input.removeAttribute("aria-activedescendant");
    }
    pick.active = -1;
  }
  function tidy(input) {
    var t = normTime(input.value);
    if (t) input.value = t;
    var bad = input.value.trim() !== "" && !t;
    if (bad) input.setAttribute("aria-invalid", "true"); else input.removeAttribute("aria-invalid");
  }
  function choose(value) {
    var input = pick.input;
    input.value = value;
    tidy(input);
    closeList();
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function isPick(el) { return el && el.matches && el.matches("input[data-timepick]"); }
  document.addEventListener("focusin", function (e) {
    if (!isPick(e.target)) return;
    e.target.setAttribute("role", "combobox");
    e.target.setAttribute("aria-autocomplete", "list");
    e.target.setAttribute("aria-controls", "timepick-list");
    openList(e.target);
  });
  document.addEventListener("click", function (e) {
    if (isPick(e.target) && (!pick.list || pick.list.hidden)) openList(e.target);
  });
  document.addEventListener("focusout", function (e) {
    if (!isPick(e.target)) return;
    tidy(e.target);
    closeList();
  });
  document.addEventListener("input", function (e) {
    if (!isPick(e.target) || !pick.list || pick.list.hidden) return;
    var idx = nearestIndex(e.target.value);
    if (idx >= 0) setActive(idx, true);
    pick.nav = false;  // Enter przyjmie to, co wpisano
  });
  document.addEventListener("keydown", function (e) {
    if (!isPick(e.target)) return;
    var open = pick.list && !pick.list.hidden;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) { openList(e.target); return; }
      var step = e.key === "ArrowDown" ? 1 : -1;
      var start = pick.active < 0 ? (step > 0 ? -1 : 96) : pick.active;
      setActive(Math.max(0, Math.min(95, start + step)), true);
      pick.nav = true;
    } else if (e.key === "Enter" && open) {
      // Pierwszy Enter wybiera (pozycję ze strzałek albo wpisany tekst) i zamyka listę, drugi wysyła formularz.
      e.preventDefault();
      if (pick.nav && pick.active >= 0) choose(pick.list.children[pick.active].getAttribute("data-time"));
      else { tidy(e.target); closeList(); }
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      closeList();
    }
  });
  window.addEventListener("resize", placeList);
  window.addEventListener("scroll", placeList, true);

  // Samoczynne odświeżanie stron z bieżącym stanem (pulpit, urządzenia, ekran, alerty, harmonogram):
  // <main data-autorefresh="60"> co tyle sekund pobiera tę samą stronę i podmienia swoją treść.
  // Nie odświeża, gdy karta jest w tle, ktoś coś wpisał albo zaznaczył, kursor jest w polu albo otwarte jest okno;
  // wtedy próbuje przy następnej okazji. Wyłączenie zapamiętuje przeglądarka (localStorage).
  var arRoot = document.querySelector("main[data-autorefresh]");
  if (arRoot) {
    var AR_KEY = "ekranis-autorefresh";
    var arEvery = Math.max(15, parseInt(arRoot.getAttribute("data-autorefresh"), 10) || 60) * 1000;
    var arLast = Date.now(), arBusy = false, arStopped = "";
    var arEnabled = function () {
      try { return window.localStorage.getItem(AR_KEY) !== "off"; } catch (e) { return true; }
    };
    var arDirty = function (root) {
      var fields = root.querySelectorAll("input, select, textarea");
      for (var i = 0; i < fields.length; i++) {
        var f = fields[i];
        if (f.type === "hidden" || f.type === "submit" || f.type === "button") continue;
        if (f.type === "checkbox" || f.type === "radio") { if (f.checked !== f.defaultChecked) return true; continue; }
        if (f.tagName === "SELECT") {
          if (f.multiple) {
            for (var j = 0; j < f.options.length; j++) if (f.options[j].selected !== f.options[j].defaultSelected) return true;
          } else {
            // Bez atrybutu selected przeglądarka wybiera pierwszą opcję: to nie jest zmiana.
            var initial = 0;
            for (var k = 0; k < f.options.length; k++) if (f.options[k].defaultSelected) { initial = k; break; }
            if (f.options.length && f.selectedIndex !== initial) return true;
          }
          continue;
        }
        if (f.value !== f.defaultValue) return true;
      }
      return false;
    };
    var arBlocked = function () {
      if (!arEnabled() || arStopped || document.visibilityState !== "visible") return true;
      var active = document.activeElement;
      // Kursor w polu tekstowym albo na liście wyboru (zaznaczenia pól wyboru sprawdza arDirty).
      if (active && arRoot.contains(active) &&
          active.matches("textarea, select, input:not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button])")) {
        return true;
      }
      if (document.querySelector("dialog[open]")) return true;
      return arDirty(arRoot);
    };
    var arBadge = document.createElement("div");
    arBadge.className = "autorefresh";
    arBadge.setAttribute("role", "status");
    var arText = document.createElement("span");
    var arToggle = document.createElement("button");
    arToggle.type = "button";
    arBadge.appendChild(arText);
    arBadge.appendChild(arToggle);
    document.body.appendChild(arBadge);
    var arTime = function (d) { return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); };
    var arShow = function () {
      var on = arEnabled();
      arText.textContent = arStopped ? arStopped
        : on ? tr("refresh_on", "Odświeżanie co {min} min · {time}",
                 { min: Math.round(arEvery / 60000), time: arTime(new Date(arLast)) })
          : tr("refresh_off", "Odświeżanie wyłączone");
      arToggle.textContent = on ? tr("turn_off", "wyłącz") : tr("turn_on", "włącz");
      arBadge.classList.toggle("off", !on || !!arStopped);
    };
    var arRefresh = function () {
      if (arBusy || arBlocked()) return;
      arBusy = true;
      fetch(window.location.href, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (resp) {
          if (resp.redirected && /\/logowanie\//.test(resp.url)) throw new Error("login");
          if (!resp.ok) throw new Error("http");
          return resp.text();
        })
        .then(function (html) {
          var fresh = new DOMParser().parseFromString(html, "text/html").querySelector("main#main");
          if (!fresh) throw new Error("login");
          if (arBlocked()) return;  // ktoś zaczął coś zmieniać w trakcie pobierania
          arRoot.innerHTML = fresh.innerHTML;
          if (window.htmx) window.htmx.process(arRoot);
          arRoot.querySelectorAll("form[data-bulk]").forEach(refreshBulk);
          initToggles();
          arLast = Date.now();
        })
        .catch(function (err) {
          // Sesja wygasła: nie podmieniamy strony na formularz logowania, tylko przestajemy odświeżać.
          if (err && err.message === "login") arStopped = tr("session_expired", "Sesja wygasła: odśwież stronę");
        })
        .then(function () { arBusy = false; arShow(); });
    };
    arToggle.addEventListener("click", function () {
      try { window.localStorage.setItem(AR_KEY, arEnabled() ? "off" : "on"); } catch (e) { /* bez pamięci: bez zmian */ }
      arLast = Date.now();
      arShow();
    });
    window.setInterval(function () { if (Date.now() - arLast >= arEvery) arRefresh(); }, 5000);
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible" && Date.now() - arLast >= arEvery) arRefresh();
    });
    window.ekranisAutoRefresh = arRefresh;  // do testów i ręcznego wywołania z konsoli
    arShow();
  }
})();
