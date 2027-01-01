// Harakat: grafiklar chizilishi, raqamlar sanog'i, tugma belgisining sirpanishi va sahifa almashishi.
// Kompyuterda "harakatni kamaytirish" yoqilgan bo'lsa, hammasi birdan oxirgi holatida ko'rinadi.
const motion = (() => {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const root = document.documentElement;
  const BLOCKS = ".kpis, .hb, .stack, .cols, .plot, .meter";

  // --- Ko'rinishga kirgan blok bir marta jonlanadi: .wait (hali chizilmagan) -> .play -> oddiy holat ---
  const finish = (node) => { node.classList.remove("wait", "play"); };
  const start = (node) => {
    node.classList.replace("wait", "play");
    for (const value of node.querySelectorAll("[data-was]")) roll(value);
    setTimeout(() => finish(node), 3000);
  };
  const eye = "IntersectionObserver" in window && new IntersectionObserver((entries) => {
    for (const entry of entries) if (entry.isIntersecting) { eye.unobserve(entry.target); start(entry.target); }
  }, {rootMargin: "0px 0px -50px 0px"});
  const watch = (parent) => {
    if (calm.matches || !eye) return;
    for (const node of parent.querySelectorAll(BLOCKS)) { node.classList.add("wait"); eye.observe(node); }
  };

  // --- Sanoq: o'tgan yilgi qiymatdan hozirgisigacha. Oxirida tayyor matnning o'zi qaytariladi ---
  const rolling = new Map();
  const roll = (node, was = Number(node.dataset.was), time = 1100) => {
    if (rolling.has(node)) rolling.get(node)();
    const text = node.textContent, found = text.match(/^(−?)((?:\d[\d\u00a0.,]*)?\d)([^]*)$/);
    if (calm.matches || !found || !Number.isFinite(was)) return;
    const english = root.lang === "en", plain = english ? found[2].replace(/,/g, "") : found[2].replace(/\u00a0/g, "").replace(",", ".");
    const end = Number(found[1] ? "-" + plain : plain), digits = (plain.split(".")[1] || "").length;
    const begin = Math.abs(was) > 20 ? 0 : end * was;
    if (!Number.isFinite(end) || begin === end) return;
    const write = (value) => {
      const [whole, part] = Math.abs(value).toFixed(digits).split(".");
      const grouped = whole.replace(/\B(?=(\d{3})+$)/g, english ? "," : "\u00a0");
      node.textContent = (value < 0 ? "−" : "") + grouped + (part ? (english ? "." : ",") + part : "") + found[3];
    };
    let frame = 0, first = 0;
    const stop = () => { cancelAnimationFrame(frame); rolling.delete(node); node.textContent = text; };
    const step = (now) => {
      first = first || now;
      const part = (now - first) / time;
      if (part >= 1 || !node.isConnected) return stop();
      write(begin + (end - begin) * (1 - (1 - part) ** 4));
      frame = requestAnimationFrame(step);
    };
    rolling.set(node, stop);
    write(begin);
    frame = requestAnimationFrame(step);
  };

  // --- Tanlangan tugma ostidagi belgi yangi joyga sirpanadi ---
  const place = (box, still) => {
    const on = box.querySelector('[aria-pressed="true"], [aria-selected="true"]'), mark = box.querySelector(":scope > .mark");
    if (!on || !mark || !on.offsetWidth) return;
    if (still) mark.classList.add("still");
    Object.assign(mark.style, {left: on.offsetLeft + "px", top: on.offsetTop + "px", width: on.offsetWidth + "px", height: on.offsetHeight + "px"});
    if (still) { void mark.offsetWidth; mark.classList.remove("still"); }
  };
  const sizes = "ResizeObserver" in window && new ResizeObserver((entries) => { for (const entry of entries) place(entry.target, true); });
  const slide = (box) => {
    if (!sizes) return;
    if (!box.querySelector(":scope > .mark")) {
      const mark = document.createElement("i");
      mark.className = "mark";
      mark.setAttribute("aria-hidden", "true");
      box.prepend(mark);
      box.classList.add("live");
      sizes.observe(box);
      place(box, true);
    } else place(box, false);
  };

  // --- Sahifa almashishi: bosilgan katak yangi sahifa sarlavhasiga aylanadi, qo'llamaydigan brauzerda darhol ---
  let current = null;
  const swap = async (update, kind) => {
    if (calm.matches || document.hidden || !document.startViewTransition) { update(); return; }
    root.dataset.move = kind;
    const move = current = document.startViewTransition(update);
    move.ready.catch(() => {});
    move.finished.catch(() => {}).finally(() => { if (current === move) delete root.dataset.move; });
    await move.updateCallbackDone;
  };

  // Chop etishda hamma narsa to'liq chizilgan bo'lsin.
  addEventListener("beforeprint", () => {
    for (const stop of [...rolling.values()]) stop();
    for (const node of document.querySelectorAll(".wait, .play")) { if (eye) eye.unobserve(node); finish(node); }
  });
  return {calm, watch, roll, slide, swap};
})();
