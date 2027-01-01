// Qobiq: til, kun/tun, ro'yxat, qidiruv va bo'limlar. Hisob-kitob yo'q: matn va grafiklar oldindan tayyorlangan.
(() => {
  "use strict";
  const config = JSON.parse(document.getElementById("config").textContent);
  const embed = JSON.parse(document.getElementById("embed").textContent);
  const view = document.getElementById("view"), lead = document.getElementById("lead"), tip = document.getElementById("tip"), root = document.documentElement;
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
  let jump = false;  // yangi sahifa tepasidan ochilsin
  const go = (changes, {push = false} = {}) => {
    Object.assign(state, changes);
    jump = jump || push;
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
    if ($$("button", box).length !== options.length) box.replaceChildren(...options.map(() => make("button", {type: "button"})));
    $$("button", box).forEach((button, i) => {
      const [value, label] = options[i];
      if (button.textContent !== label) button.textContent = label;
      button.onclick = (event) => onPick(value, event);
      button.setAttribute("aria-pressed", String(value === current));
    });
    motion.slide(box);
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
    segment(themes, [["system", t("set.theme_system")], ["light", t("set.theme_light")], ["dark", t("set.theme_dark")]], theme, (value, event) => {
      const box = event.currentTarget.getBoundingClientRect();
      root.style.setProperty("--from", `${box.left + box.width / 2}px ${box.top + box.height / 2}px`);
      store.set("theme", value);
      motion.swap(() => { applyTheme(value); paintFrame(); }, "theme");
    });
  };
  const applyTheme = (value) => { if (value === "light" || value === "dark") root.dataset.theme = value; else delete root.dataset.theme; };
  const message = (text, retry) => {
    const box = make("div", {className: "warning"}, make("p", {textContent: text}));
    if (retry) box.append(make("button", {type: "button", className: "button", textContent: t("web.retry"), onclick: () => show()}));
    return box;
  };

  let screen = "";  // hozir ekranda turgan ro'yxat ("list uz"); shu bo'lsa, sahifa qayta tuzilmaydi
  const fill = (top, rest) => {
    lead.replaceChildren(...top);
    view.replaceChildren(...rest);
    if (jump) scrollTo(0, 0);
    jump = false;
    tip.hidden = true;
  };
  const say = (text) => { document.title = text; $("#status").textContent = text; };

  let turn = 0;  // kechikkan javob yangi sahifani bosib ketmasin
  const show = async () => {
    const mine = ++turn;
    paintFrame();
    const waiting = setTimeout(() => {
      if (mine !== turn) return;
      root.classList.add("busy");
      $("#status").textContent = t("web.loading");
    }, 150);
    try {
      if (embed || state.org) await showReport(mine); else await showList(mine);
    } catch (error) {
      if (mine !== turn) return;
      if (error.missing && state.org) {
        const wanted = state.org;
        go({org: null, period: null});
        await show();
        const {closed = {}} = await load(`home.${state.lang}`);
        lead.prepend(message(closed[wanted] || t("web.missing")));
      }
      else { console.error(error); screen = ""; fill([], [message(t("web.failed"), true)]); }
    } finally { clearTimeout(waiting); if (mine === turn) root.classList.remove("busy"); }
  };

  // --- Tashkilotlar ro'yxati ---
  const plain = (text) => text.toLowerCase().replace(/[‘’ʻʼ`´]/g, "'").replace(/["“”«»]/g, "");
  const showList = async (mine) => {
    const home = await load(`home.${state.lang}`);
    if (mine !== turn) return;
    say(t("app.title"));
    if (screen === `list ${state.lang}`) { view.paint(); return; }
    const from = pageOrg;

    const sectors = make("div", {className: "seg wrap"});
    sectors.setAttribute("role", "group");
    sectors.setAttribute("aria-label", t("pick.sector"));
    const input = make("input", {type: "search", className: "field search", placeholder: t("web.search"), autocomplete: "off"});
    input.setAttribute("aria-label", t("web.search"));
    const line = make("p", {className: "sector-line"}), map = make("div", {className: "map"});
    map.setAttribute("aria-hidden", "true");  // xuddi shu ma'lumot pastdagi jadvalda bor
    const legend = make("ul", {className: "legend"}), key = make("div", {className: "map-key"}, make("p", {textContent: t("web.map_note")}), legend);
    const table = make("div", {className: "list"}), empty = make("p", {className: "note", textContent: t("pick.nothing"), hidden: true});
    let rows = [], names = [], painted = "", total = 0;

    const filter = () => {
      state.search = input.value;
      const words = plain(input.value).split(/\s+/).filter(Boolean), fit = new Set();
      rows.forEach((row, i) => { const fits = words.every((word) => names[i].includes(word)); row.hidden = !fits; if (fits) fit.add($("a", row).dataset.org); });
      empty.hidden = fit.size > 0;
      // Litsenziyasi chaqirib olingan tashkilot qidirilsa, nega yo'qligi aytiladi.
      const gone = words.join("").length > 3 && Object.entries(home.closed || {}).find((item) => words.every((word) => plain(item.join(" ")).includes(word)));
      empty.textContent = gone ? gone[1] : t("pick.nothing");
      for (const tile of map.children) tile.classList.toggle("off", words.length > 0 && !fit.has(tile.dataset.org));
    };
    const paint = () => {
      segment(sectors, SECTORS.map((name) => [name, `${t("sector." + name)} (${home.counts[name]})`]), state.sector, (sector) => { go({sector, search: ""}); show(); });
      input.value = state.search;
      if (painted !== state.sector) {
        painted = state.sector;
        table.innerHTML = home.tables[painted];
        rows = $$("tbody tr", table);
        names = rows.map((row) => plain(row.cells[0].textContent));
        const data = (home.maps || {})[painted];
        map.hidden = key.hidden = line.hidden = !(data && data.cells.length);
        if (!map.hidden) {
          const sum = make("b", {textContent: data.line[1]}), used = new Set(data.cells.map((cell) => cell[5]));
          line.replaceChildren(data.line[0] + " ", sum);
          motion.roll(sum, total / data.total);
          total = data.total;
          legend.replaceChildren(...home.legend.filter(([heat]) => used.has(heat)).map(([heat, text]) => make("li", {className: "h" + heat}, make("i"), text)));
          drawMap(map, data.cells);
        }
      }
      $$("a[data-org]", view).concat($$("a[data-org]", map)).forEach((link) => { link.href = address({org: link.dataset.org, period: null, tab: "overview"}); });
      filter();
    };
    input.oninput = filter;
    await motion.swap(() => {
      pageOrg = null;
      screen = `list ${state.lang}`;
      view.paint = paint;
      delete view.dataset.years;
      fill([make("div", {className: "lead-row"}, sectors, input), line, map, key],
           [make("p", {className: "note", textContent: `${t("web.choose")} ${home.updated}`}), table, empty]);
      paint();
      if (from) anchor($$("a[data-org]", map).find((tile) => tile.dataset.org === from));
      if (sizes) { sizes.disconnect(); sizes.observe(map); }
    }, "page");
  };
  // Ekran o'lchami o'zgarsa (telefon burilsa), xarita harakatsiz qayta joylanadi.
  let wide = 0;
  const sizes = "ResizeObserver" in window && new ResizeObserver(async ([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (!wide || wide === width) { wide = width; return; }
    wide = width;
    const home = await load(`home.${state.lang}`);
    if (entry.target.isConnected && home.maps) drawMap(entry.target, home.maps[state.sector].cells, true);
  });
  // Shu elementdan sahifa sarlavhasi "ochiladi" (yoki unga qaytib yig'iladi).
  const anchor = (node) => {
    if (!node) return;
    node.style.viewTransitionName = "lead";
    setTimeout(() => { node.style.viewTransitionName = ""; }, 900);
  };
  let pageOrg = null;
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
    say(`${report.short}: ${page.label}`);
    const turned = pageOrg === report.key;  // shu tashkilotning boshqa davri yoki tili

    const controls = make("div", {className: "bar-row"});
    if (!embed) controls.append(make("a", {className: "button", href: address({org: null, period: null}), textContent: "← " + t("web.all"), onclick: (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault(); go({org: null, period: null, tab: "overview"}, {push: true}); show();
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

    const [all, rest] = page.html.split("<!--tabs-->"), [head, top = ""] = all.split("<!--lead-->");
    const tabs = make("div", {className: "tabs"});
    tabs.setAttribute("role", "tablist");
    const body = make("div", {innerHTML: rest});
    const openTab = (name) => {
      $$("button", tabs).forEach((b) => { const on = b.dataset.tab === name; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
      $$(".panel", body).forEach((p) => p.classList.toggle("on", p.id === "panel-" + name));
      motion.slide(tabs);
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
    const mount = () => {
      screen = "report"; pageOrg = report.key;
      fill([controls, make("div", {className: "lead-org", innerHTML: head})], [make("div", {innerHTML: top}), tabs, body, more]);
      $$(".seg", controls).forEach(motion.slide);
      $$(".switcher > .seg", body).forEach(motion.slide);
      motion.watch(lead); motion.watch(view);
      openTab(state.tab);
    };
    if (turned || embed) mount(); else await motion.swap(mount, "page");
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
      for (const button of $$("button", part.parentNode)) button.setAttribute("aria-pressed", String(button === part));
      for (const body of box.children) if (body.dataset.part) body.hidden = body.dataset.part !== part.dataset.show;
      motion.slide(part.parentNode);
      $$(".scroll", box).forEach((area) => { area.scrollLeft = area.scrollWidth; });
    } else if (sort) sortBy(sort);
    else if (link && !(event.ctrlKey || event.metaKey || event.shiftKey)) {
      event.preventDefault();
      if (link.classList.contains("tile")) anchor(link);
      go({org: link.dataset.org, period: null, tab: "overview"}, {push: true}); show();
    }
  });
  // Izohdagi guruh ustiga borilsa, grafikda faqat o'sha guruh to'liq rangda qoladi.
  const highlight = (event) => {
    const item = event.target.closest && event.target.closest(".panel .legend li");
    $$(".dim").forEach((chart) => { chart.classList.remove("dim"); $$(".lit", chart).forEach((part) => part.classList.remove("lit")); });
    if (!item) return;
    const box = item.parentNode, near = box.previousElementSibling, chart = near && near.matches(".stack") ? near : box.nextElementSibling;
    if (!chart) return;
    chart.classList.add("dim");
    $$("." + item.classList[0], chart).forEach((part) => part.classList.add("lit"));
  };
  document.addEventListener("pointerover", highlight);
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
