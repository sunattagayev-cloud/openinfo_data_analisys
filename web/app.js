// Qobiq: til, kun/tun, ro'yxat, qidiruv va bo'limlar. Hisob-kitob yo'q: matn va grafiklar oldindan tayyorlangan.
(() => {
  "use strict";
  const config = JSON.parse(document.getElementById("config").textContent);
  const embed = JSON.parse(document.getElementById("embed").textContent);
  const view = document.getElementById("view"), tip = document.getElementById("tip"), root = document.documentElement;
  const SECTORS = ["bank", "insurance", "jsc", "microfinance"];
  const $ = (selector, parent = document) => parent.querySelector(selector);
  const $$ = (selector, parent = document) => [...parent.querySelectorAll(selector)];
  const store = {
    get(key) { try { return localStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch { /* xotira yopiq bo'lsa ham sahifa ishlayveradi */ } },
  };
  const make = (tag, props = {}, ...children) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  };

  // --- Holat: manzil qatorida saqlanadi, Streamlit ilovasidagi parametrlar bilan bir xil ---
  const query = new URLSearchParams(location.search);
  const pick = (value, options, fallback) => options.includes(value) ? value : fallback;
  const state = {
    lang: pick(query.get("lang") || (embed ? embed.lang : store.get("lang")), Object.keys(config.languages), "uz"),
    sector: "bank", org: null, period: null, years: "3", tab: "overview", search: "",
  };
  const readUrl = () => {
    const params = new URLSearchParams(location.search);
    state.sector = pick(params.get("sector"), SECTORS, "bank");
    state.org = params.get("org");
    state.period = params.get("period");
    state.years = pick(params.get("years"), ["2", "3"], "3");
    state.tab = pick(params.get("tab"), config.tabs, "overview");
  };
  const address = (changes = {}) => {
    const s = {...state, ...changes}, params = new URLSearchParams();
    if (s.sector !== "bank") params.set("sector", s.sector);
    if (s.org) {
      params.set("org", s.org);
      if (s.period) params.set("period", s.period);
      if (s.years !== "3") params.set("years", s.years);
      if (s.tab !== "overview") params.set("tab", s.tab);
    }
    if (s.lang !== "uz") params.set("lang", s.lang);
    const text = params.toString();
    return text ? "?" + text : location.pathname;
  };
  const go = (changes, {push = false} = {}) => {
    Object.assign(state, changes);
    if (!embed) { try { history[push ? "pushState" : "replaceState"](null, "", address()); } catch { /* file:// */ } }
  };
  const t = (key) => config.texts[state.lang][key];

  // --- Ma'lumot ---
  const unzip = async (bytes) => {
    if (typeof DecompressionStream === "function") {
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
      return new Response(stream).text();
    }
    return new TextDecoder().decode(gunzipOld(bytes));
  };
  const fromBase64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  const cache = new Map();
  const load = (name) => {
    if (!cache.has(name)) {
      const job = (async () => {
        let bytes;
        if (embed) bytes = fromBase64(embed.data[state.lang]);
        else {
          const reply = await fetch(`data/${name}.bin`);
          if (!reply.ok) throw Object.assign(new Error(name), {missing: reply.status === 404});
          bytes = new Uint8Array(await reply.arrayBuffer());
        }
        return JSON.parse(await unzip(bytes));
      })();
      cache.set(name, job);
      job.catch(() => cache.delete(name));
    }
    return cache.get(name);
  };

  // --- Umumiy qism ---
  const segment = (box, options, current, onPick) => {
    box.replaceChildren(...options.map(([value, label]) => {
      const button = make("button", {type: "button", textContent: label, onclick: () => onPick(value)});
      button.setAttribute("aria-pressed", String(value === current));
      return button;
    }));
  };
  const paintFrame = () => {
    root.lang = state.lang;
    $$("[data-t]").forEach((node) => { node.textContent = t(node.dataset.t); });
    const [before, after] = t("app.basis").split("{site}");
    $("#basis").replaceChildren(before, make("a", {href: "https://openinfo.uz", target: "_blank", rel: "noopener", textContent: "openinfo.uz"}), after);
    const languages = $("#languages"), themes = $("#themes");
    languages.setAttribute("aria-label", t("set.language"));
    themes.setAttribute("aria-label", t("set.theme"));
    segment(languages, Object.entries(config.languages), state.lang, (lang) => { store.set("lang", lang); go({lang}); show(); });
    const theme = store.get("theme") || "system";
    segment(themes, [["system", t("set.theme_system")], ["light", t("set.theme_light")], ["dark", t("set.theme_dark")]], theme, (value) => {
      store.set("theme", value); applyTheme(value); paintFrame();
    });
  };
  const applyTheme = (value) => { if (value === "light" || value === "dark") root.dataset.theme = value; else delete root.dataset.theme; };
  const message = (text, retry) => {
    const box = make("div", {className: "warning"}, make("p", {textContent: text}));
    if (retry) box.append(make("button", {type: "button", className: "button", textContent: t("web.retry"), onclick: () => show()}));
    return box;
  };

  let turn = 0;  // kechikkan javob yangi sahifani bosib ketmasin
  const show = async () => {
    const mine = ++turn;
    paintFrame();
    const waiting = setTimeout(() => { if (mine === turn) view.replaceChildren(make("p", {className: "note", textContent: t("web.loading")})); }, 150);
    try {
      if (embed || state.org) await showReport(mine); else await showList(mine);
    } catch (error) {
      if (mine !== turn) return;
      if (error.missing && state.org) { go({org: null, period: null}); await show(); view.prepend(message(t("web.missing"))); }
      else { console.error(error); view.replaceChildren(message(t("web.failed"), true)); }
    } finally { clearTimeout(waiting); }
  };

  // --- Tashkilotlar ro'yxati ---
  const plain = (text) => text.toLowerCase().replace(/[‘’ʻʼ`´]/g, "'").replace(/["“”«»]/g, "");
  const showList = async (mine) => {
    const home = await load(`home.${state.lang}`);
    if (mine !== turn) return;
    document.title = t("app.title");
    const sectors = make("div", {className: "seg wrap"});
    sectors.setAttribute("aria-label", t("pick.sector"));
    segment(sectors, SECTORS.map((key) => [key, `${t("sector." + key)} (${home.counts[key]})`]), state.sector, (sector) => { go({sector, search: ""}); show(); });
    const input = make("input", {type: "search", className: "field search", placeholder: t("web.search"), value: state.search, autocomplete: "off"});
    input.setAttribute("aria-label", t("web.search"));
    const table = make("div", {className: "list", innerHTML: home.tables[state.sector]});
    const empty = make("p", {className: "note", textContent: t("pick.nothing"), hidden: true});
    const rows = $$("tbody tr", table), names = rows.map((row) => plain(row.cells[0].textContent));
    const filter = () => {
      state.search = input.value;
      const words = plain(input.value).split(/\s+/).filter(Boolean);
      let found = 0;
      rows.forEach((row, i) => { const fits = words.every((word) => names[i].includes(word)); row.hidden = !fits; found += fits; });
      empty.hidden = found > 0;
    };
    input.oninput = filter;
    $$("a[data-org]", table).forEach((link) => { link.href = address({org: link.dataset.org, period: null, tab: "overview"}); });
    view.replaceChildren(sectors, make("p", {className: "note", textContent: `${t("web.choose")} ${home.updated}`}), input, table, empty);
    filter();
  };
  const sortBy = (button) => {
    const head = button.closest("th"), body = head.closest("table").tBodies[0], column = head.cellIndex;
    const up = head.getAttribute("aria-sort") === "descending";
    $$("th", head.parentNode).forEach((th) => th.removeAttribute("aria-sort"));
    head.setAttribute("aria-sort", up ? "ascending" : "descending");
    const value = (row) => { const cell = row.cells[column]; return cell.dataset.v === undefined ? plain(cell.textContent) : Number(cell.dataset.v); };
    const order = (a, b) => typeof a === "string" ? b.localeCompare(a) : b - a;
    body.append(...[...body.rows].map((row) => [value(row), row]).sort((a, b) => up ? order(b[0], a[0]) : order(a[0], b[0])).map(([, row]) => row));
  };

  // --- Hisobot ---
  const showReport = async (mine) => {
    const report = await load(embed ? `embed.${state.lang}` : `${state.sector}/${encodeURIComponent(state.org)}.${state.lang}`);
    if (mine !== turn) return;
    const page = report.pages.find((p) => p.key === state.period) || report.pages[0];
    if (!embed && state.period !== page.key) go({period: page.key});
    document.title = `${report.short}: ${page.label}`;

    const controls = make("div", {className: "bar-row"});
    if (!embed) controls.append(make("a", {className: "button", href: address({org: null, period: null}), textContent: "← " + t("web.all"), onclick: (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault(); go({org: null, period: null, tab: "overview"}, {push: true}); show(); scrollTo(0, 0);
    }}));
    if (report.pages.length > 1) {
      const select = make("select", {className: "field", onchange: () => { go({period: select.value}); show(); }});
      select.setAttribute("aria-label", t("pick.period"));
      for (const [annual, key] of [[false, "pick.quarter"], [true, "pick.annual"]]) {
        const group = make("optgroup", {label: t(key)}, ...report.pages.filter((p) => p.annual === annual).map((p) => make("option", {value: p.key, textContent: p.label})));
        if (group.children.length) select.append(group);
      }
      select.value = page.key;
      controls.append(select);
    }
    if (page.years === 3) {
      const years = make("div", {className: "seg"});
      years.setAttribute("aria-label", t("pick.compare"));
      const paint = () => {
        segment(years, [["2", config.years[state.lang][0]], ["3", config.years[state.lang][1]]], state.years, (value) => { go({years: value}); paint(); });
        view.dataset.years = state.years;
      };
      paint();
      controls.append(years);
    } else delete view.dataset.years;
    controls.append(make("span", {className: "gap"}), make("button", {type: "button", className: "button", textContent: t("web.print"), onclick: () => print()}));
    if (!embed) controls.append(make("button", {type: "button", className: "button", textContent: t("web.download"), onclick: (event) => download(report, page, event.target)}));

    const [top, rest] = page.html.split("<!--tabs-->");
    const tabs = make("div", {className: "tabs"});
    tabs.setAttribute("role", "tablist");
    const body = make("div", {innerHTML: rest});
    const openTab = (name) => {
      $$("button", tabs).forEach((b) => { const on = b.dataset.tab === name; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
      $$(".panel", body).forEach((p) => p.classList.toggle("on", p.id === "panel-" + name));
      $$(".panel.on .scroll", body).forEach((box) => { box.scrollLeft = box.scrollWidth; });  // telefonda oxirgi choraklar ko'rinsin
    };
    for (const name of config.tabs) {
      const button = make("button", {type: "button", textContent: t("tab." + name), onclick: () => { go({tab: name}); openTab(name); }});
      button.dataset.tab = name;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-controls", "panel-" + name);
      tabs.append(button);
    }
    tabs.onkeydown = (event) => {
      const step = {ArrowRight: 1, ArrowLeft: -1}[event.key];
      if (!step) return;
      const all = $$("button", tabs), next = all[(all.indexOf(document.activeElement) + step + all.length) % all.length];
      next.focus(); next.click();
    };
    const more = make("p", {className: "note no-print"});
    if (embed) more.append(t("web.offline") + " ", make("a", {href: config.site + address({...pageState(report, page)}), textContent: config.site, target: "_blank", rel: "noopener"}));
    else more.append(make("a", {href: config.app + address({...pageState(report, page), tab: "overview"}), textContent: t("web.app"), target: "_blank", rel: "noopener"}));
    view.replaceChildren(controls, make("div", {innerHTML: top}), tabs, body, more);
    openTab(state.tab);
  };
  const pageState = (report, page) => ({sector: report.sector, org: report.key, period: page.key});

  // Yuklab olinadigan fayl: shu qobiqning o'zi va ichiga joylangan uch tildagi tahlil.
  const download = async (report, page, button) => {
    button.disabled = true;
    try {
      const path = `data/${report.sector}/${encodeURIComponent(report.key)}`, data = {};
      const [shell, ...files] = await Promise.all([fetch(location.pathname).then((r) => r.text()),
        ...Object.keys(config.languages).map(async (lang) => [lang, new Uint8Array(await (await fetch(`${path}.${lang}.bin`)).arrayBuffer())])]);
      for (const [lang, bytes] of files) {
        let text = "";
        for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
        data[lang] = btoa(text);
      }
      const mark = '<script id="embed" type="application/json">';
      const html = shell.replace(mark + "null", () => mark + JSON.stringify({lang: state.lang, period: page.key, data}));
      const link = make("a", {href: URL.createObjectURL(new Blob([html], {type: "text/html"})), download: fileName(`${report.short}_${page.label}`) + ".html"});
      document.body.append(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    } catch (error) { console.error(error); view.prepend(message(t("web.failed"))); }
    button.disabled = false;
  };
  const fileName = (text) => text.replace(/[^\p{L}\p{N}-]+/gu, "_").replace(/^_+|_+$/g, "");

  // --- Hodisalar ---
  document.addEventListener("click", (event) => {
    const part = event.target.closest("[data-show]"), sort = event.target.closest("th button"), link = event.target.closest("a[data-org]");
    if (part) {
      const box = part.closest(".switcher");
      for (const button of part.parentNode.children) button.setAttribute("aria-pressed", String(button === part));
      for (const body of box.children) if (body.dataset.part) body.hidden = body.dataset.part !== part.dataset.show;
      $$(".scroll", box).forEach((area) => { area.scrollLeft = area.scrollWidth; });
    } else if (sort) sortBy(sort);
    else if (link && !(event.ctrlKey || event.metaKey || event.shiftKey)) {
      event.preventDefault();
      go({org: link.dataset.org, period: null, tab: "overview"}, {push: true}); show(); scrollTo(0, 0);
    }
  });
  const showTip = (event) => {
    const mark = event.target.closest && event.target.closest("[data-tip]");
    tip.hidden = !mark;
    if (!mark) return;
    tip.textContent = mark.dataset.tip;
    const {width, height} = tip.getBoundingClientRect(), x = event.clientX, y = event.clientY;
    tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - width - 8)) + "px";
    tip.style.top = (y + 18 + height > innerHeight ? Math.max(8, y - height - 14) : y + 18) + "px";
  };
  document.addEventListener("pointermove", showTip);
  document.addEventListener("pointerdown", showTip);
  document.addEventListener("scroll", () => { tip.hidden = true; }, {passive: true, capture: true});
  $("#home").onclick = (event) => {
    event.preventDefault();
    if (embed) { scrollTo(0, 0); return; }
    go({org: null, period: null, tab: "overview", search: ""}, {push: true}); show();
  };
  addEventListener("popstate", () => { readUrl(); show(); });

  applyTheme(store.get("theme"));
  if (embed) state.period = embed.period || null; else readUrl();
  show();
})();
