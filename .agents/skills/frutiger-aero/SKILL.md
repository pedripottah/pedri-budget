---
name: frutiger-aero
description: Art-directed Modern Frutiger Aero + Glassmorphism design system with Daylight Aqua (light) and Midnight Aero (dark) themes for the pedri money manager web UI and its translucent Kitty TUI counterpart. Use whenever creating, styling, or refining any visual component, layout, chart, or theme token.
---

# Frutiger Aero & Glassmorphism Craft Guide (`pedri`)

Combine the luminous optimism and tactile glass depth of **Frutiger Aero** with disciplined **minimalist financial clarity**. Think liquid optics, crisp atmospheric light, and high-contrast precision—never generic dark-mode SaaS templates, never purple-neon AI gradients, and never nostalgic 2007 clipart clutter.

## 1. Dual Theme Token System (Mandatory Toggle)

Every surface, border, shadow, and text color must derive from CSS custom properties under `[data-theme="light"]` (**Daylight Aqua**) and `[data-theme="dark"]` (**Midnight Aero**). Persist preference in `localStorage` and respect `prefers-color-scheme` on first load.

### Daylight Aqua (`[data-theme="light"]`)
- **Atmospheric Backdrop:** Soft sunlit sky-to-aqua radial mesh (`#E6F7FF` → `#C8F1EC` → `#F2FAFF`) with 2–3 slow, subtle blurred light orbs (`cyan #38BDF8` at 18%, `mint #34D399` at 14%).
- **Primary Glass Card:** `rgba(255, 255, 255, 0.56)` with `backdrop-filter: blur(20px) saturate(165%)`.
- **Elevated Glass / Modal:** `rgba(255, 255, 255, 0.74)` with `backdrop-filter: blur(28px) saturate(180%)`.
- **Luminous Edge Border:** `1px solid rgba(255, 255, 255, 0.78)` + outer hairline `0 0 0 1px rgba(14, 116, 144, 0.08)`.
- **Specular Top Sheen:** `inset 0 1px 1px rgba(255, 255, 255, 0.92), inset 0 -1px 2px rgba(14, 165, 233, 0.08)`.
- **Ambient Shadow:** `0 12px 32px -8px rgba(12, 74, 110, 0.12), 0 2px 6px rgba(12, 74, 110, 0.05)`.
- **Typography:** Primary `#0B2538` (deep oceanic slate), Secondary `#3B5B72`, Muted `#648296`.

### Midnight Aero (`[data-theme="dark"]`)
- **Atmospheric Backdrop:** Deep oceanic cobalt-to-abyssal teal mesh (`#041322` → `#072136` → `#03101C`) with subtle refracted aqua/emerald caustic glows (`#0EA5E9` at 14%, `#10B981` at 10%).
- **Primary Glass Card:** `rgba(12, 36, 58, 0.54)` with `backdrop-filter: blur(22px) saturate(170%)`.
- **Elevated Glass / Modal:** `rgba(16, 48, 76, 0.72)` with `backdrop-filter: blur(30px) saturate(185%)`.
- **Luminous Edge Border:** `1px solid rgba(186, 230, 253, 0.18)`.
- **Specular Top Sheen:** `inset 0 1px 1px rgba(224, 242, 254, 0.28), inset 0 -1px 2px rgba(0, 0, 0, 0.35)`.
- **Ambient Shadow:** `0 16px 40px -10px rgba(0, 8, 18, 0.65), 0 0 24px -8px rgba(56, 189, 248, 0.12)`.
- **Typography:** Primary `#F0F9FF`, Secondary `#BAE6FD`, Muted `#7DA4BD`.

## 2. Semantic Money Colors (Green vs. Red Only Where It Matters)
Keep charts and monetary signals immediately scannable at a glance:
- **Income / Inflow / Saved (Emerald):**
  - Light mode: `#059669` (fill `#10B981` with glossy top highlight `#6EE7B7`).
  - Dark mode: `#34D399` (fill `#10B981` with subtle emerald glow `rgba(16, 185, 129, 0.28)`).
- **Expense / Outflow / Over-Budget (Coral Red):**
  - Light mode: `#E11D48` (fill `#F43F5E` with glossy top highlight `#FDA4AF`).
  - Dark mode: `#FB7185` (fill `#F43F5E` with subtle coral glow `rgba(244, 63, 94, 0.28)`).
- **Primary Aero Action Accent (Aqua Glass):** Linear gradient from `#38BDF8` to `#0284C7` with a crisp inner specular highlight (`inset 0 1px 1px rgba(255,255,255,0.65)`) and gentle top-half glass sheen (`::before` white gradient 35% → 0%).

## 3. Tactile Frutiger Aero Physics
1. **Glossy Pill Controls:** Primary buttons, active tab pills, and the Quick Log `+` FAB use `border-radius: 9999px` with a subtle upper-half specular reflection (`linear-gradient(180deg, rgba(255,255,255,0.42) 0%, rgba(255,255,255,0.0) 52%)`).
2. **Translucent Depth Hierarchy:** Never stack more than 2 glass layers. Background mesh → Glass panel → Crisp solid/semi-opaque interactive control.
3. **Liquid Progress Bars:** Budget category bars are rounded capsules (`border-radius: 9999px`) inside recessed translucent tracks (`inset 0 1px 3px rgba(0,0,0,0.12)`) with a subtle horizontal gloss highlight along the top 35% of the filled bar.
4. **Motion:** Fluid, water-like easing (`cubic-bezier(0.22, 1, 0.36, 1)`), 180–260ms transitions. Subtle scale (`0.98`) on press, gentle lift (`-1px`) on hover. Zero bouncy/cartoonish springs.

## 4. Typography & Low-Text Minimalism
- **UI Font:** `Plus Jakarta Sans` or `Outfit` (geometric, clean, slightly rounded humanist feel that fits Aero).
- **Monetary Figures:** Always `font-variant-numeric: tabular-nums;` with tight tracking (`-0.02em`) on hero balances.
- **Less Text Rule:** Replace explanatory sentences with visual hierarchy. Let an icon + category name + clean bar + `320k / 500k` speak for itself. No helper paragraphs, no empty-state essays, no redundant subtitles.

## 5. Home Page Visual Hierarchy
Keep the entire primary workspace breathable and uncluttered (max 3 visual zones):
1. **Top Hero Strip:** Current period selector (Week Mon–Sun / Month), total remaining budget, `Saved` pill badge, theme toggle, Excel export button, and a luminous `+ Log` button.
2. **Primary Visual Stage (The Core Graphs):**
   - **Income vs. Expenses:** Clean paired green/red glossy bar comparison with net cashflow figure.
   - **Cashflow Timeline:** Smooth area/bar trend showing green inflow vs. red outflow over the active period.
3. **Lower Split:**
   - **Category Budget Bars** (only active categories + `Saved`, interactive slider/edit view to tweak % splits).
   - **Recent Transactions** (compact, scannable rows with category icon, amount in green/red, date, quick edit/delete).

## 6. Translating Aero to the Kitty Terminal (Textual TUI)
Terminals cannot render per-card CSS blur, so honor Kitty's native transparency:
- Set Textual's root screen background to `transparent` so Kitty's KDE blur and wallpaper shine through.
- Use clean rounded box borders (`border: round`) in translucent cyan (`#38BDF8` / `#0EA5E9`), emerald (`#34D399`) for income/saved, and coral (`#FB7185`) for expenses.
- Pair with crisp Nerd Font icons for categories and clean green/red ASCII/Braille bar charts (`textual-plotext`).

## 7. Zero AI Slop Checklist (Verify Before Finishing Any UI Task)
- [ ] Zero generic indigo/purple/violet AI gradients.
- [ ] Zero cramped 4-column "KPI stat card" dashboards filled with fake `+12.4% vs last month` badges.
- [ ] Zero low-contrast gray-on-glass text (all readable text passes WCAG AA >= 4.5:1).
- [ ] Zero giant sidebars for a 3-view personal app—use a clean floating glass top dock or minimal pill navigation.
- [ ] Every currency value aligns vertically with `tabular-nums` and formats VND cleanly (`45,000 ₫`).
