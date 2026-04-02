# DESIGN

## Product surface

`job_hunting` is an AI coach web app, not a dashboard tracker.
Design priority is clarity of next action, not visual novelty.

## Visual principles

1. Action-first hierarchy: show "what to do now" before metrics.
2. Calm, high-trust surfaces: minimal decoration, strong contrast, readable spacing.
3. Functional components only: cards exist for actions/feedback, never decoration.
4. Concise language: utility copy beats marketing copy.

## Typography

- Primary UI font: system sans fallback stack with consistent rendering.
- Code/technical snippets: monospace stack.
- Type scale: 32 / 24 / 18 / 16 / 14.
- One headline and one support sentence per section max.

## Spacing and layout

- Base spacing unit: 8px.
- Section spacing: 24-32px vertical rhythm.
- Component internal spacing: 12-16px.
- Content width: avoid overly wide text blocks; prioritize scanability.

## Color and emphasis

- Neutral-first palette, one accent color for actionable UI.
- Avoid decorative gradients in app workflow screens.
- Error/warning/success states use semantic colors with text labels, not color alone.

## Component patterns

- Top app bar + tab/segment switch between `Today Coach Session` and `Session Review`.
- Dual-lane summary strip with concise OA/SA markers.
- Two action-item cards in review (`OA`, `Scenario`) with explicit done criteria.
- Gap card for focused weakness context only.

## Anti-slop guardrails

- No generic 3-column feature grid in core workflow.
- No emoji in core labels.
- No center-align-everything layout.
- No purple/indigo marketing gradients for app surfaces.

## Responsive behavior

- Mobile keeps same IA priority as desktop.
- Avoid hidden navigation for primary two-screen flow.
- Minimum touch target: 44px.

## Accessibility baseline

- Keyboard navigable primary controls and tab order.
- Visible focus states on interactive elements.
- Sufficient text/background contrast.
- Error messages include clear recovery action.
