# Project memory

## Product intent & audience

- Port cargo cost-estimation web app ("PortCargo"); index page should make the product's purpose self-evident at a glance.
- Has login and dashboard pages; landing is the public entry point.

## Brand personality & voice

- Minimal, modern, professional; hero tagline: "Every lift, every hour, one clear cost."
- Costs displayed in Bangladeshi Taka (৳) — Bangladeshi market context.

## Visual design & UX direction

- Index page redesign (recent one rejected as unattractive): minimalistic, standard web layout with motion.
- Soft off-white background, deep green-teal accent; explicitly avoid purple.
- Modern typeface; free Pexels port photography with photo credits.
- Patterns to prefer: scroll-reveal fade-ins, header shrink + frosted glass on scroll, nav underline sweep, button lift with soft shadow, animated count-up stat cards, floating status chips, animated workflow indicator, fading photo gallery slideshow.
- Workflow shown as 3 steps; dark rounded "what PortCargo does" panel; section header uses "how it works, platform, gallery" nav.
- Responsive: mobile hamburger with animated icon, stacked layouts, full-width buttons; respect `prefers-reduced-motion`.

## Decisions, constraints & rationale

- UI/UX changes are scoped to the index page only — login and dashboard must remain untouched.
- No route, form, or backend logic changes for design-only updates.
- User expects landing page to be instantly understandable and visually attractive with motion.

## Open questions & assumptions

- Assumed dark/light minimal theme is acceptable; user hasn't confirmed the new design yet.
- Whether accent color and photography style should carry over to other pages later is undecided.