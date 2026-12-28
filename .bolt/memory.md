# Project memory

## Product intent & audience

- Port cargo cost-estimation web app ("PortCargo"); index page should make the product's purpose self-evident at a glance.
- Has login and dashboard pages; landing is the public entry point.

## Brand personality & voice

- Minimal, modern, professional; hero tagline: "Every lift, every hour, one clear cost."
- Costs displayed in Bangladeshi Taka (৳) — Bangladeshi market context.

## Visual design & UX direction

- Index page redesigned with a layered gradient system over the green-teal palette; flat white backgrounds are explicitly disliked — fill space with soft radial teal/mint glows.
- Soft off-white base, deep green-teal accent; explicitly avoid purple. Gradients derived only from existing palette colors.
- Modern typeface; free Pexels port photography with photo credits.
- Hero no longer shows a boxy cost counter (removed); replaced with lighter floating info cards ("Model ready", "Live estimate" note).
- Gradient accents throughout: logo mark, headline accent text, primary button (light-sweep hover), stat labels, step numbers, nav pill, gallery arrows, slideshow dots.
- "How it works": mint-to-white gradient band, 3 step cards with white-to-mint gradients, teal glow on hover, gradient top bar on hover.
- Dark "what PortCargo does" panel is a rich green gradient with aqua corner glows; footer matches with gradient top edge.
- Hero and gallery photos in gradient-bordered frames with soft teal padding to avoid floating on white.
- Patterns to prefer: scroll-reveal fade-ins, header shrink + frosted glass on scroll, nav underline sweep, button lift with soft shadow, animated count-up stat cards, floating status chips, animated workflow indicator, fading photo gallery slideshow.
- Responsive: mobile hamburger with animated icon, stacked layouts, full-width buttons; respect `prefers-reduced-motion`.

## Decisions, constraints & rationale

- UI/UX changes are scoped to the index page only — login and dashboard must remain untouched.
- No route, form, or backend logic changes for design-only updates.
- User wants landing page instantly understandable, visually attractive with motion, and free of blank/empty white space.

## Open questions & assumptions

- User hasn't confirmed the gradient-heavy redesign yet.
- Whether accent color, gradients, and photography style should carry over to other pages later is undecided.