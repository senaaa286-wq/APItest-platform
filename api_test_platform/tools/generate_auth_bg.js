const fs = require("fs");
const path = require("path");
const zlib = require("zlib");

const width = 1920;
const height = 1080;
const output = path.resolve(__dirname, "../app/static/auth-bg.png");

function clamp(value) {
  return Math.max(0, Math.min(255, Math.round(value)));
}

function mix(a, b, t) {
  return a + (b - a) * t;
}

function colorAt(x, y) {
  const nx = x / width;
  const ny = y / height;
  const r1 = Math.hypot(nx - 0.18, ny - 0.28);
  const r2 = Math.hypot(nx - 0.78, ny - 0.66);
  const r3 = Math.hypot(nx - 0.5, ny - 0.05);
  const glowA = Math.max(0, 1 - r1 * 2.2);
  const glowB = Math.max(0, 1 - r2 * 2.5);
  const glowC = Math.max(0, 1 - r3 * 2.8);
  let r = mix(6, 14, ny) + 20 * glowA + 8 * glowB + 20 * glowC;
  let g = mix(14, 22, nx) + 76 * glowA + 48 * glowB + 42 * glowC;
  let b = mix(28, 48, ny) + 110 * glowA + 90 * glowB + 120 * glowC;

  const gridX = x % 96;
  const gridY = y % 96;
  const fineX = x % 24;
  const fineY = y % 24;
  const majorLine = gridX < 2 || gridY < 2;
  const fineLine = fineX === 0 || fineY === 0;
  if (majorLine) {
    r += 10;
    g += 36;
    b += 54;
  } else if (fineLine) {
    r += 4;
    g += 13;
    b += 20;
  }

  const diagonal = Math.abs((x - y * 1.55) - 330);
  if (diagonal < 5) {
    r += 14;
    g += 80;
    b += 92;
  }
  const diagonal2 = Math.abs((x + y * 1.1) - 1660);
  if (diagonal2 < 4) {
    r += 54;
    g += 30;
    b += 110;
  }

  return [clamp(r), clamp(g), clamp(b), 255];
}

function drawGlow(pixels, cx, cy, radius, color, strength) {
  const minX = Math.max(0, Math.floor(cx - radius));
  const maxX = Math.min(width - 1, Math.ceil(cx + radius));
  const minY = Math.max(0, Math.floor(cy - radius));
  const maxY = Math.min(height - 1, Math.ceil(cy + radius));
  for (let y = minY; y <= maxY; y += 1) {
    for (let x = minX; x <= maxX; x += 1) {
      const distance = Math.hypot(x - cx, y - cy);
      if (distance > radius) continue;
      const t = (1 - distance / radius) * strength;
      const offset = (y * width + x) * 4;
      pixels[offset] = clamp(mix(pixels[offset], color[0], t));
      pixels[offset + 1] = clamp(mix(pixels[offset + 1], color[1], t));
      pixels[offset + 2] = clamp(mix(pixels[offset + 2], color[2], t));
    }
  }
}

function crc32(buffer) {
  let crc = -1;
  for (let i = 0; i < buffer.length; i += 1) {
    crc ^= buffer[i];
    for (let j = 0; j < 8; j += 1) {
      crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
  }
  return (crc ^ -1) >>> 0;
}

function chunk(type, data) {
  const typeBuffer = Buffer.from(type);
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length, 0);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([typeBuffer, data])), 0);
  return Buffer.concat([length, typeBuffer, data, crc]);
}

const pixels = Buffer.alloc(width * height * 4);
for (let y = 0; y < height; y += 1) {
  for (let x = 0; x < width; x += 1) {
    const [r, g, b, a] = colorAt(x, y);
    const offset = (y * width + x) * 4;
    pixels[offset] = r;
    pixels[offset + 1] = g;
    pixels[offset + 2] = b;
    pixels[offset + 3] = a;
  }
}

const nodes = [
  [340, 260, 120, [34, 211, 238], 0.46],
  [780, 410, 96, [56, 217, 158], 0.34],
  [1270, 320, 130, [110, 86, 255], 0.42],
  [1510, 735, 180, [34, 211, 238], 0.32],
  [570, 780, 150, [56, 217, 158], 0.28],
];
for (const node of nodes) {
  drawGlow(pixels, node[0], node[1], node[2], node[3], node[4]);
  drawGlow(pixels, node[0], node[1], 9, [235, 255, 255], 0.92);
}

const raw = Buffer.alloc((width * 4 + 1) * height);
for (let y = 0; y < height; y += 1) {
  const rowStart = y * (width * 4 + 1);
  raw[rowStart] = 0;
  pixels.copy(raw, rowStart + 1, y * width * 4, (y + 1) * width * 4);
}

const ihdr = Buffer.alloc(13);
ihdr.writeUInt32BE(width, 0);
ihdr.writeUInt32BE(height, 4);
ihdr[8] = 8;
ihdr[9] = 6;
ihdr[10] = 0;
ihdr[11] = 0;
ihdr[12] = 0;

const png = Buffer.concat([
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
  chunk("IHDR", ihdr),
  chunk("IDAT", zlib.deflateSync(raw, { level: 9 })),
  chunk("IEND", Buffer.alloc(0)),
]);

fs.writeFileSync(output, png);
console.log(output);
