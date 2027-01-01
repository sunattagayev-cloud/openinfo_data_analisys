// Eski brauzerlar uchun gzip ochuvchi (yangi brauzerlarda o'rnatilgan DecompressionStream ishlatiladi). RFC 1951, 1952.
function gunzipOld(bytes) {
  let at = 10;
  const flags = bytes[3];
  if (flags & 4) at += 2 + bytes[at] + (bytes[at + 1] << 8);
  for (const flag of [8, 16]) if (flags & flag) { while (bytes[at++]); }
  if (flags & 2) at += 2;
  const end = bytes.length, size = (bytes[end - 4] | bytes[end - 3] << 8 | bytes[end - 2] << 16 | bytes[end - 1] << 24) >>> 0;
  const out = new Uint8Array(size);
  let to = 0, hold = 0, held = 0;
  const bits = (count) => {
    while (held < count) { hold |= bytes[at++] << held; held += 8; }
    const value = hold & ((1 << count) - 1);
    hold >>>= count; held -= count;
    return value;
  };
  const tree = (lengths) => {
    const counts = new Uint16Array(16), offsets = new Uint16Array(16), symbols = new Uint16Array(lengths.length);
    for (const length of lengths) counts[length]++;
    counts[0] = 0;
    for (let i = 1; i < 16; i++) offsets[i] = offsets[i - 1] + counts[i - 1];
    lengths.forEach((length, symbol) => { if (length) symbols[offsets[length]++] = symbol; });
    return {counts, symbols};
  };
  const read = ({counts, symbols}) => {
    let code = 0, first = 0, index = 0;
    for (let length = 1; length < 16; length++) {
      code |= bits(1);
      const count = counts[length];
      if (code - count < first) return symbols[index + code - first];
      index += count; first = (first + count) << 1; code <<= 1;
    }
    throw new Error("gzip");
  };
  const lengthBase = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
  const lengthBits = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
  const distBase = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577];
  for (let last = 0; !last;) {
    last = bits(1);
    const type = bits(2);
    if (type === 0) {
      hold = held = 0;
      const length = bytes[at] | bytes[at + 1] << 8;
      at += 4;
      out.set(bytes.subarray(at, at + length), to);
      at += length; to += length;
      continue;
    }
    let codes, dists;
    if (type === 1) {
      codes = tree(Array.from({length: 288}, (_, i) => i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8));
      dists = tree(new Array(30).fill(5));
    } else {
      const codeCount = bits(5) + 257, distCount = bits(5) + 1, lengthCount = bits(4) + 4, order = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];
      const first = new Array(19).fill(0);
      for (let i = 0; i < lengthCount; i++) first[order[i]] = bits(3);
      const helper = tree(first), lengths = [];
      while (lengths.length < codeCount + distCount) {
        const symbol = read(helper);
        if (symbol < 16) lengths.push(symbol);
        else {
          const value = symbol === 16 ? lengths[lengths.length - 1] : 0;
          let repeat = symbol === 16 ? 3 + bits(2) : symbol === 17 ? 3 + bits(3) : 11 + bits(7);
          while (repeat--) lengths.push(value);
        }
      }
      codes = tree(lengths.slice(0, codeCount));
      dists = tree(lengths.slice(codeCount));
    }
    for (;;) {
      const symbol = read(codes);
      if (symbol < 256) { out[to++] = symbol; continue; }
      if (symbol === 256) break;
      let length = lengthBase[symbol - 257] + bits(lengthBits[symbol - 257]);
      const code = read(dists), back = distBase[code] + bits(Math.max(0, (code >> 1) - 1));
      while (length--) { out[to] = out[to - back]; to++; }
    }
  }
  return out;
}
