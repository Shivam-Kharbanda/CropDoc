---
name: CropDoc
colors:
  surface: '#faf8ff'
  surface-dim: '#d2d9f4'
  surface-bright: '#faf8ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f2f3ff'
  surface-container: '#eaedff'
  surface-container-high: '#e2e7ff'
  surface-container-highest: '#dae2fd'
  on-surface: '#131b2e'
  on-surface-variant: '#3f493f'
  inverse-surface: '#283044'
  inverse-on-surface: '#eef0ff'
  outline: '#6f7a6e'
  outline-variant: '#becabc'
  surface-tint: '#006d30'
  primary: '#00652c'
  on-primary: '#ffffff'
  primary-container: '#15803d'
  on-primary-container: '#d3ffd5'
  inverse-primary: '#79db8d'
  secondary: '#9a4614'
  on-secondary: '#ffffff'
  secondary-container: '#fd925b'
  on-secondary-container: '#712c00'
  tertiary: '#00625b'
  on-tertiary: '#ffffff'
  tertiary-container: '#1b7c74'
  on-tertiary-container: '#c5fff7'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#95f8a7'
  primary-fixed-dim: '#79db8d'
  on-primary-fixed: '#00210a'
  on-primary-fixed-variant: '#005323'
  secondary-fixed: '#ffdbcb'
  secondary-fixed-dim: '#ffb693'
  on-secondary-fixed: '#341000'
  on-secondary-fixed-variant: '#7a3000'
  tertiary-fixed: '#9cf2e8'
  tertiary-fixed-dim: '#80d5cb'
  on-tertiary-fixed: '#00201d'
  on-tertiary-fixed-variant: '#00504a'
  background: '#faf8ff'
  on-background: '#131b2e'
  surface-variant: '#dae2fd'
typography:
  display:
    fontFamily: Plus Jakarta Sans
    fontSize: 40px
    fontWeight: '800'
    lineHeight: 48px
    letterSpacing: -0.02em
  display-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 32px
    fontWeight: '800'
    lineHeight: 40px
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 28px
    fontWeight: '700'
    lineHeight: 36px
    letterSpacing: -0.015em
  headline-lg-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 32px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 20px
    fontWeight: '700'
    lineHeight: 28px
    letterSpacing: -0.01em
  headline-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
    letterSpacing: 0em
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
    letterSpacing: -0.005em
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
    letterSpacing: 0em
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0.005em
  metric-xl:
    fontFamily: Plus Jakarta Sans
    fontSize: 36px
    fontWeight: '800'
    lineHeight: 44px
    letterSpacing: -0.03em
  metric-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 32px
    letterSpacing: -0.02em
  label-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
    letterSpacing: 0.01em
  label-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.02em
  label-mono:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 18px
    letterSpacing: 0.03em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  gutter: 1rem
  gutter-tablet: 1.5rem
  gutter-desktop: 2rem
  margin: 1rem
  margin-tablet: 2rem
  margin-desktop: 3rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
  space-2xl: 3rem
---

## Brand & Style

This design system delivers a clinical, high-precision agronomic utility styled as a "health app for plants." It balances botanical vitality with scientific rigor, addressing field agronomists, crop consultants, and precision farmers operating in unpredictable outdoor environments. 

The aesthetic movement combines modern tactile utility with crisp Scandinavian clarity:
- **High-Sunlight Legibility:** Ultra-sharp contrast ratios (WCAG AAA wherever possible) targeting bright midday field conditions and glare.
- **Organic Precision:** A palette grounded in chlorophyll greens and rich earth tones, avoiding sterile clinical blues while retaining clinical diagnosis credibility.
- **Direct & Reassuring Tone:** Clear, diagnostic typography with zero ambiguity, paired with reassuring emerald and amber feedback states.
- **Physical Affordance:** Tactile, thumb-friendly touch surfaces (48px standard height) optimized for single-hand phone usage or glove-assisted operation on farm machinery mounts.

## Colors

The color system is engineered for unambiguous diagnostic clarity under direct natural sunlight. The chromatic hierarchy treats green not as a generic decorative accent, but as a direct indicator of biological vitality.

### Primary Spectrum (Botanical Health)
- **Primary 700 / Brand Anchor:** `#15803d` — Primary interactive controls, top bars, critical affirmations.
- **Primary 600 / Action Core:** `#16a34a` — Standard button fills, active toggles, healthy risk status.
- **Primary 500 / Vibrant Accent:** `#22c55e` — Live telemetry dots, progress rings, photo-analysis bounding boxes.
- **Primary Light / Container Tint:** `#f0fdf4` — Card backgrounds, healthy status containers.
- **Primary Border / Soft Surface:** `#dcfce7` — Subtle borders on success states and container separators.

### Secondary Spectrum (Earth & Soil Accents)
- **Soil 900 / Deep Earth:** `#78350f` — Text accents for soil-metric cards, secondary branding tokens.
- **Soil 800 / Secondary Core:** `#92400e` — Secondary buttons, moisture metrics, agricultural asset tags.
- **Soil 700 / Amber Accent:** `#b45309` — Warnings requiring agronomist review, nutrient deficiency tags.
- **Soil 100 / Surface Accent:** `#fef3c7` — Soil sampling backgrounds, mild risk pill fills.

### Standardized Field Diagnostics (Semantic Scale)
Diagnostic states maintain strict color consistency across satellite maps, leaf scans, and field reports:
- **Optimal / Low Risk:** `#16a34a` (Fill: `#dcfce7`, Border: `#86efac`, Text: `#14532d`)
- **Mild Risk / Monitor:** `#d97706` (Fill: `#fef3c7`, Border: `#fde68a`, Text: `#78350f`)
- **Elevated / Moderate Threat:** `#ea580c` (Fill: `#ffedd5`, Border: `#fed7aa`, Text: `#7c2d12`)
- **Severe / Critical Outbreak:** `#dc2626` (Fill: `#fee2e2`, Border: `#fca5a5`, Text: `#7f1d1d`)

### Neutrals (Field Daylight & Glare Resilience)
- **Slate 900 (Canvas Dark Text):** `#0f172a` — Primary titles and diagnostic readouts (minimum 12:1 contrast against `#ffffff`).
- **Slate 700 (Body Secondary):** `#334155` — Metadata, unit labels, secondary notes.
- **Slate 500 (Muted / Placeholder):** `#64748b` — Disabled states, chart gridlines, timestamp legends.
- **Slate 200 (Divider & Border):** `#e2e8f0` — Structural borders, card boundaries.
- **Slate 50 (Field Canvas):** `#f8fafc` — Root application surface.
- **Pure Canvas:** `#ffffff` — Elevated inspection cards and bottom sheets.

## Typography

The typographic system combines the friendly structural punch of **Plus Jakarta Sans** for headlines and telemetry metrics with the neutral, hyper-legible execution of **Inter** for descriptions, prescriptive instructions, and data rows.

### Key Rules
- **Tabular Figures Enabled:** All metric displays, percentage bars, GPS coordinates, and canopy density readings must activate OpenType tabular numbers (`tnum`) to eliminate layout jitter during live scanning.
- **Generous Line Spacing:** Body copy uses a 1.5x minimum line-height ratio to prevent visual crowding when users read agronomic chemical application guidelines under harsh glare.
- **Sentence-Case Priority:** Labels, warnings, and calls-to-action avoid all-caps lock to preserve rapid shape recognition across non-native English speaking field workers.

## Layout & Spacing

Field efficiency dictates an architecture based on touch-safe vertical density and strict rhythm.

### Grid Framework
- **Mobile (Base to 639px):** Single-column fluid view with `1rem` (16px) margins. Critical scan elements span 100% width. Action anchors pin to the screen base within the thumb sweep area.
- **Tablet (640px to 1023px):** 6-column grid with `1.5rem` (24px) gutters. Splits inspection photos on the left half with pathogen diagnoses on the right half.
- **Desktop / Vehicle Rig (1024px+):** 12-column structured grid centered to a maximum width of `1280px`. Left rail (280px fixed) for field/zone switching, primary workspace spanning remaining columns.

### Spatial Rhythm
- Compact internal card spacing leverages `space-sm` (8px) and `space-md` (16px).
- Structural distance between standalone clinical diagnostic units uses `space-lg` (24px).
- Outer margins automatically collapse or expand across breakpoints, maintaining a constant 48px minimal vertical tap zone for all primary trigger areas.

## Elevation & Depth

This system intentionally departs from heavy, muddy drop shadows that render poorly on matte anti-reflective screen protectors and dusty field displays. Depth is expressed through crisp **tonal layering** and **tinted low-opacity ambient occlusion**.

### Depth Layers
1. **Level 0 (Field Ground):** Flat `#f8fafc`. Root canvas for tab navigation, backdrops, and satellite map containers.
2. **Level 1 (Card Surface):** Pure `#ffffff` framed with a subtle 1px border (`#e2e8f0`). Layered directly on ground surfaces.
3. **Level 2 (Active Inspection Stack):** `#ffffff` with a warm-tinted shadow (`box-shadow: 0 4px 16px -2px rgba(15, 23, 42, 0.08)`). Used for active disease identification cards, live camera HUD overlays, and soil moisture popovers.
4. **Level 3 (Modal / Diagnostic Tray):** Bottom sheets and prescription modals resting on a 30% tinted slate backdrop blur (`rgba(15, 23, 42, 0.40)`). Elevated with `box-shadow: 0 12px 32px -4px rgba(15, 23, 42, 0.16)`.

## Shapes

The interface adopts a cohesive **Rounded (`roundedness: 2`)** geometry. 

- **Primary Cards & Modals:** Standardized `16px` border-radius (`rounded-lg`). This softens harsh clinical perceptions while creating distinct containment cells that protect touch targets from overlapping mis-taps.
- **Interactive Controls (Buttons, Inputs, Selectors):** Standardized `12px` border-radius (`rounded-md`).
- **Pills, Badges & Micro Status Indicators:** Full pill geometry (`rounded-full` / 9999px) to visually distinguish immutable diagnostic labels (e.g., "94% Confidence", "Northern Corn Leaf Blight") from actionable rectangular buttons.
- **Image & Scan Viewports:** Strict `16px` corners, maintaining optical harmony with the surrounding container cards.

## Components

### 1. Primary Action Buttons
- **Height & Sizing:** Minimum 48px height across touch views; 16px horizontal internal padding.
- **Visuals:** Solid `#15803d` background, `#ffffff` bold text (16px / label-md), radius 12px.
- **Interactions:** Active state deepens to `#14532d` with a slight 0.98 scale transform. Focus rings feature a 3px outer ring in `#86efac` with 2px offset.
- **Secondary Actions:** Background `#f0fdf4`, border 1px solid `#bbf7d0`, text `#15803d`.

### 2. Diagnostic Pills & Confidence Badges
- **Form:** Fully rounded (9999px) capsules, height 28px, 10px horizontal padding.
- **Anatomy:** Left-aligned 6px status dot + concise category text + numeric certainty percentage.
- **Style Rules:**
  - *Healthy:* Background `#dcfce7`, text `#14532d`, dot `#16a34a`.
  - *Mild:* Background `#fef3c7`, text `#78350f`, dot `#d97706`.
  - *Moderate:* Background `#ffedd5`, text `#7c2d12`, dot `#ea580c`.
  - *Severe:* Background `#fee2e2`, text `#7f1d1d`, dot `#dc2626`.

### 3. Inspection & Telemetry Cards
- **Construction:** 16px radius, pure white `#ffffff` fill, 1px perimeter border `#e2e8f0`, 16px internal padding.
- **Stat Cards:** Prominent metric value (metric-xl / 36px), paired with an invariant muted descriptor label (Inter 13px / label-mono) anchored to the upper edge. Trend deltas show an arrow indicator paired with semantic green/crimson pills.

### 4. Warning & Prescriptive Callouts
- **Structure:** Non-dismissible callouts with a thick 4px left-edge accent stroke matching the diagnostic status color.
- **Surface:** Soft background tint corresponding to severity level (e.g., `#fee2e2` for Severe).
- **Content Flow:** Bold title, concise single-paragraph remediation instruction, followed by direct action links (e.g., "View Approved Fungicide Spray Schedule").

### 5. Input Fields & Form Controls
- **Height:** 48px container.
- **Resting State:** White background, 1.5px border `#cbd5e1`, 12px border radius.
- **Focus State:** 2px solid `#15803d` ring, `#f0fdf4` subtle internal tint.
- **Checkboxes & Radios:** 22px by 22px frame for comfortable gloved-hand selection; filled with `#15803d` when checked with a crisp 2px white tick.

### 6. Crop Scan Reticle (Specialized Domain Component)
- High-contrast square viewfinder frame overlaying camera input with 24px corner-bracket strokes in `#22c55e`.
- Center-locked focus target with live AI bounding boxes labeling detected leaf lesions, color-coded by the four diagnostic severity tiers.