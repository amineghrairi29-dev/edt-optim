/** Logo: four tiles 2x2 (cobalt, saffron, terracotta, turquoise). Decorative. */
export function Logo({ size = 28 }: { size?: number }) {
  const tile = (size - 2) / 2;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
      <rect width={tile} height={tile} rx={2} fill="var(--color-tile-cobalt)" />
      <rect x={tile + 2} width={tile} height={tile} rx={2} fill="var(--color-tile-saffron)" />
      <rect y={tile + 2} width={tile} height={tile} rx={2} fill="var(--color-tile-terracotta)" />
      <rect
        x={tile + 2}
        y={tile + 2}
        width={tile}
        height={tile}
        rx={2}
        fill="var(--color-tile-turquoise)"
      />
    </svg>
  );
}
