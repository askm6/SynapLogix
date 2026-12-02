/**
 * Official SynapLogix logo (RNF-08): the full lockup with the brain-and-gear mark, "SynapLogix" and the
 * tagline "Intelligent routes. Smarter Logistics.". It appears once, small, in the navigation bar.
 *
 * The images in public/brand are exported from the official files SynapLogixLogoAndTagline*.png without
 * changing the artwork or its colours (#000000, #FFFFFF, #3AA7FF): framed on the exact outline of the artwork,
 * given a transparent background and scaled to 3x the size shown, so they stay sharp on high-density screens.
 * There is a version for light grounds (black ink) and one for dark grounds (white ink); the theme picks one.
 */
const LIGHT = '/brand/synaplogix-logo-light.png';
const DARK = '/brand/synaplogix-logo-dark.png';
const RATIO = 652 / 132;
const ALT = 'SynapLogix. Intelligent routes. Smarter Logistics.';

export function Logo({ className }: { className?: string }) {
  // The height comes from CSS (className); width and height attributes keep the proportions while loading.
  const size = { width: Math.round(44 * RATIO), height: 44 };
  const img = 'h-full w-auto max-w-none select-none';
  return (
    <span className={className}>
      <img src={LIGHT} alt={ALT} {...size} draggable={false} className={`${img} block dark:hidden`} />
      <img src={DARK} alt={ALT} {...size} draggable={false} className={`${img} hidden dark:block`} />
    </span>
  );
}
