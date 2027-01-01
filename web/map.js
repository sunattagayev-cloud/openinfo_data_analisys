// Bozor xaritasi: har bir katak - tashkilot, maydoni - jami aktivlari. Soha almashsa, kataklar yangi joyiga ko'chadi.
const drawMap = (() => {
  "use strict";
  // Kataklar iloji boricha kvadratga yaqin bo'lsin (squarified treemap). Qiymatlar kamayish tartibida.
  const layout = (values, width, height) => {
    const scale = width * height / values.reduce((a, b) => a + b, 0), areas = values.map((v) => v * scale), cells = [];
    let x = 0, y = 0, w = width, h = height, from = 0;
    const worst = (sum, big, small, side) => Math.max(side * side * big / (sum * sum), sum * sum / (side * side * small));
    while (from < areas.length) {
      const side = Math.min(w, h);
      let to = from + 1, sum = areas[from];
      while (to < areas.length) {
        const more = sum + areas[to], top = Math.max(areas[from], areas[to]);
        if (worst(more, top, Math.min(areas[to], areas[from]), side) > worst(sum, areas[from], areas[to - 1], side)) break;
        sum = more; to += 1;
      }
      const thick = sum / side;
      let along = 0;
      for (let i = from; i < to; i += 1) {
        const long = areas[i] / thick;
        cells.push(w >= h ? [x, y + along, thick, long] : [x + along, y, long, thick]);
        along += long;
      }
      if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
      from = to;
    }
    return cells;
  };

  return (box, items, still = false) => {
    const {width, height} = box.getBoundingClientRect(), first = !box.children.length;
    if (!width || !items.length) { box.replaceChildren(); return; }
    box.classList.toggle("still", still);
    const order = items.map((item, i) => [item, i]).sort((a, b) => b[0][2] - a[0][2]);  // "qolganlar" katagi katta bo'lishi mumkin
    layout(order.map(([item]) => item[2]), width, height).forEach(([x, y, w, h], i) => {
      const [key, name, , amount, tip, heat] = order[i][0];
      let tile = box.children[i];
      if (!tile) {
        tile = document.createElement("a");
        tile.tabIndex = -1;
        tile.append(document.createElement("b"), document.createElement("span"));
        box.append(tile);
      }
      const longest = Math.max(...name.split(/[\s-]+/).map((word) => word.length));  // so'z o'rtasidan bo'linmasin
      const fits = (w - 12) / (longest * 0.53), size = Math.max(11, Math.min(w / 8, h / 3.4, 26, fits));
      const line = size * 1.12, amountLine = Math.max(size * 0.66, 11.2) * 1.15, free = h - size * 0.6 - 2;
      const room = w < 52 || h < 24 ? " tiny" : free < line + amountLine ? " low cut" : free < 2 * line + amountLine || fits < 10.6 ? " cut" : "";
      tile.className = `tile h${heat}${first ? " in" : ""}${room}`;
      tile.style.cssText = `left:${x}px;top:${y}px;width:${w}px;height:${h}px;font-size:${size}px;--i:${i}`;
      tile.dataset.tip = tip;
      if (key) { tile.dataset.org = key; } else { delete tile.dataset.org; tile.removeAttribute("href"); }
      tile.children[0].textContent = name;
      tile.children[1].textContent = amount;
    });
    while (box.children.length > items.length) box.lastChild.remove();
    void box.offsetWidth;
    box.classList.remove("still");
  };
})();
