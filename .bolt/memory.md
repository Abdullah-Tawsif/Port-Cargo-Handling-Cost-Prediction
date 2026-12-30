# Project memory

## Product intent & audience

- Port cargo cost-estimation web app ("PortCargo"); landing page makes the product's purpose self-evident at a glance.
- Has public landing, login, user dashboard, and an admin panel (overview, estimate reviews, estimate record, employee accounts) — Bangladeshi port/officer workflow context.

## Brand personality & voice

- Minimal, modern, professional; hero tagline: "Every lift, every hour, one clear cost."
- Costs displayed in Bangladeshi Taka (৳).

## Visual design & UX direction

- Green-teal palette on soft off-white base; deep green-teal accent; explicitly avoid purple; gradients derived only from existing palette colors; flat white backgrounds disliked — fill space with soft radial teal/mint glows.
- Admin panel uses a "dark-green premium" style: rich dark-green hero banners with aqua accent glows on every admin page (overview, estimate reviews, estimate record, employee accounts) for a cohesive workspace feel.
- User dashboard panels use clean gradient looks (no photos — images in admin/user dashboards were removed at user request; background imagery "didn't suit" the interfaces).
- Landing: gradient accents throughout (logo mark, headline accent, primary button with light-sweep hover, stat labels, step numbers, nav pill); photos only in gradient-bordered frames with soft teal padding; free Pexels port photography with credits.
- Patterns: scroll-reveal fade-ins, header shrink + frosted glass on scroll, nav underline sweep, button lift with soft shadow, animated count-up stats, floating status chips, animated workflow indicator, fading photo gallery slideshow, gradient top bars on panels (used on review decision card).
- Responsive: mobile hamburger with animated icon, stacked layouts, full-width buttons, tablet breakpoints; respect `prefers-reduced-motion`.

## Decisions, constraints & rationale

- UI/UX changes were originally scoped to the index page only; scope has since expanded to the admin panel and dashboards (login untouched so far).
- No route, form, or backend logic changes for design-only updates.
- Root cause of "broken" admin pages: base layout styles lived in the officer/user stylesheet that admin sessions never loaded — fix is to load base styles for everyone and layer admin styling on top. Keep this pattern for future shared pages.

## Open questions & assumptions

- User feedback on the admin redesign (dark-green heroes, photo removal) is pending confirmation.
- Whether accent color, gradients, and photography style should carry to login or other pages is undecided.
- Assumes admin and user roles share the same visual language going forward; not explicitly confirmed.