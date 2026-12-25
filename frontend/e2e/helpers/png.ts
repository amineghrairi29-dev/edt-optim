import { crc32, deflateSync } from "node:zlib";

function chunk(type: string, data: Buffer): Buffer {
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length);
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body));
  return Buffer.concat([length, body, crc]);
}

/**
 * A synthetic logo: coloured squares side by side, no text, no real brand. RGB PNG of
 * `size * colours.length` by `size` pixels.
 */
export function tilesPng(colours: [number, number, number][], size = 32): Buffer {
  const width = size * colours.length;
  const row = Buffer.alloc(1 + width * 3); // filter byte 0, then RGB
  colours.forEach(([r, g, b], i) => {
    for (let x = i * size; x < (i + 1) * size; x++) row.set([r, g, b], 1 + x * 3);
  });
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 2, 0, 0, 0], 8); // 8 bits, truecolour
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(Buffer.concat(Array.from({ length: size }, () => row)))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}
