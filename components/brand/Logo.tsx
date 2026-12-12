// Carpula logo: "Horizon", a road running to the horizon under a setting sun.
// Colours come from CSS variables so the logo follows light/dark mode:
//   --logo-tile (plum in light, fog in dark) and --logo-sun (coral in light, frost in dark).
// The road is cut out of the tile, so the page shows through it.

const TILE =
  "M19 4H45A15 15 0 0 1 60 19V45A15 15 0 0 1 45 60H19A15 15 0 0 1 4 45V19A15 15 0 0 1 19 4ZM30.5 37H33.5L49 56H15Z";

type MarkProps = { size?: number; title?: string; className?: string };

export function LogoMark({ size = 32, title, className }: MarkProps) {
  const small = size < 24;
  return (
    <svg
      width={size}
      height={size}
      viewBox="4 4 56 56"
      className={className}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      <path fillRule="evenodd" d={TILE} fill="var(--logo-tile, #2B1B3D)" />
      <path d="M19 37A13 13 0 0 1 45 37Z" fill="var(--logo-sun, #E8643C)" />
      {!small && <path d="M32 40.5V53" fill="none" stroke="var(--logo-tile, #2B1B3D)" strokeWidth={1.8} strokeDasharray="3 2.6" />}
    </svg>
  );
}

type LogoProps = { size?: number; className?: string };

/** Mark + wordmark. `size` is the mark's height; the wordmark scales with it. */
export function Logo({ size = 32, className }: LogoProps) {
  return (
    <span
      className={className}
      style={{ display: "inline-flex", alignItems: "center", gap: size * 0.3, lineHeight: 1 }}
    >
      <LogoMark size={size} />
      <span
        style={{
          fontFamily: "var(--font-display, var(--f-sora, inherit))",
          fontWeight: 700,
          fontSize: size * 0.72,
          letterSpacing: "-0.045em",
          color: "var(--logo-ink, var(--logo-tile, #2B1B3D))",
          paddingBottom: size * 0.06,
        }}
      >
        carpula
      </span>
    </span>
  );
}
