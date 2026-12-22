---
name: ucl-kick-of-light
description: Dedicated UEFA Champions League 2024–27 "Kick of Light" theme specification ([data-theme="ucl"]) for pedri. Strictly isolated from Daylight Aqua ([data-theme="light"]) and Midnight Aero ([data-theme="dark"]). Use whenever building, styling, or refining UCL mode, the Starball logo, prismatic crystal glass surfaces, or UCL ambient lighting.
---

# UEFA Champions League — "Kick of Light" (2024–27) Theme Spec

## 1. Strict Isolation Rule
- ALL UCL visual tokens, backdrop layers, prism borders, and Starball styles MUST be scoped strictly under `[data-theme="ucl"]`.
- **DO NOT** alter any color, blur, border, gradient, or typography token belonging to `[data-theme="light"]` (Daylight Aqua) or `[data-theme="dark"]` (Midnight Aero).

## 2. Core Visual Philosophy ("White Light In, Spectrum Out")
Authentic *Kick of Light* is **architectural crystal glass in a European stadium night**, never a gaudy rainbow UI:
- Keep 90% of the viewport majestic deep UCL night indigo and pure starlight white.
- Prismatic spectral colors (Electric Cyan, Royal Cobalt, Vivid Magenta, Violet, subtle Solar Amber) appear **strictly as thin optical refractions** along glass bevels, card corners, active focus rims, and subtle distant atmospheric floodlight beams.

## 3. `[data-theme="ucl"]` Token Palette
- **Stadium Night Backdrop:** Deep layered midnight indigo canvas (`#02051A` → `#07134A` → `#030824`) with:
  - Two soft diagonal stadium floodlight shafts (`rgba(224, 242, 254, 0.06)` to transparent).
  - Restrained distant prism halos at low opacity (`#00E5FF` at 11%, `#2563EB` at 14%, `#FF1F8F` at 8%, `#7C3AED` at 9%).
- **Faceted Crystal Glass Card:** `rgba(8, 17, 56, 0.56)` with `backdrop-filter: blur(24px) saturate(185%)`.
- **Elevated Crystal Modal / Drawer:** `rgba(10, 22, 70, 0.76)` with `backdrop-filter: blur(32px) saturate(195%)`.
- **Prismatic Rim & Specular Top Bevel:**
  - Base hairline border: `1px solid rgba(219, 234, 254, 0.18)`.
  - Upper specular refraction: `inset 0 1px 1px rgba(255, 255, 255, 0.34), inset 0 -1px 2px rgba(2, 5, 26, 0.5)`.
  - Signature Kick of Light edge glint (via subtle `::before` masked 1px border gradient or corner sheen): `linear-gradient(125deg, rgba(255,255,255,0.55) 0%, rgba(0,229,255,0.42) 28%, rgba(37,99,235,0.22) 55%, rgba(255,31,143,0.38) 85%, rgba(255,255,255,0.25) 100%)` kept refined and low-glare.
- **Ambient Shadow:** `0 20px 48px -12px rgba(1, 3, 16, 0.78), 0 0 28px -10px rgba(0, 229, 255, 0.16)`.
- **Typography:** Primary `#FFFFFF`, Secondary `#C7D6FA`, Muted `#7B92C9`. Maintain `font-variant-numeric: tabular-nums` on every VND value.

## 4. Interactive Controls & Primary Action
- **Primary CTA (`+ Log`, `Save`):** Luminous crystal royal-blue-to-cyan glass pill (`linear-gradient(135deg, #2563EB 0%, #0EA5E9 55%, #00E5FF 100%)`) with crisp white specular top sheen (`inset 0 1px 1px rgba(255,255,255,0.75)`) and a subtle cobalt-cyan glow (`0 6px 20px -4px rgba(0, 229, 255, 0.45)`).
- **Segmented Active Pill:** Frosted white-tinted crystal capsule with thin cyan-to-magenta prism rim.
- **Hover Optics:** Cursor-tracked radial border glint shifts from aqua (Aero modes) to a delicate **white → cyan → magenta crystal refraction** in UCL mode.

## 5. Semantic Financial Clarity (Non-Negotiable)
Money signals must remain effortless to read at a glance:
- **Income / Inflow / Saved:** Crystal Emerald (`#34D399` text, `#10B981` glossy fill with `#A7F3D0` specular top edge and `rgba(16, 185, 129, 0.30)` glow).
- **Expenses / Outflow / Over-Budget:** Crystal Coral-Crimson (`#FB7185` text, `#F43F5E` glossy fill with `#FECDD3` specular top edge and `rgba(244, 63, 94, 0.30)` glow).

## 6. UCL Starball Brand Logo (`TopDock`)
- When `data-theme="ucl"` is active, smoothly swap the top-left `pedri` droplet icon into a custom, razor-sharp geometric **UCL Starball SVG** (`viewBox="0 0 36 36"`):
  - Translucent dark-cobalt crystal sphere with delicate interlocking 5-point stars arranged symmetrically in a classic Starball constellation (central star + curved perimeter stars clipped cleanly to the sphere).
  - Crisp white glass strokes + a subtle cyan-magenta prismatic rim reflection and gentle ambient starlight halo.
- Also render a miniature crisp Starball icon inside the single theme-cycling button when UCL mode is active (or as the icon representing UCL mode).

## 7. Anti-Slop Guardrails for UCL Mode
- [ ] Zero heavy neon rainbow backgrounds or club-poster clutter.
- [ ] Zero garish text-gradient fills on monetary numbers (VND figures stay crisp solid white, emerald, or coral).
- [ ] Zero changes to Daylight Aqua or Midnight Aero visuals.
- [ ] Passes WCAG AA contrast (>= 4.5:1) across all labels, tooltips, and axis ticks.
