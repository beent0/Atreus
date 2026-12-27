---
name: Atreus
description: Winter light. A northern night, snow for text, runic gold for what is live.
colors:
  ground: "#0a1118"
  surface: "#101c27"
  surface-hover: "#162736"
  rule: "#233644"
  rule-strong: "#3d5a6e"
  rule-field: "#56768c"
  snow: "#f4f1ea"
  frost: "#c4d6da"
  muted: "#93a9b6"
  runic-gold: "#e8b44a"
  gold-ink: "#1a1205"
  war-red: "#c8372d"
  war-text: "#ff7a6b"
typography:
  display:
    fontFamily: "Marcellus, Georgia, serif"
    fontSize: "44px"
    fontWeight: 400
    lineHeight: 1.15
  headline:
    fontFamily: "Marcellus, Georgia, serif"
    fontSize: "24px"
    fontWeight: 400
  title:
    fontFamily: "Figtree, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "Figtree, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
  label:
    fontFamily: "Figtree, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    letterSpacing: "0.14em"
  runes:
    fontFamily: "Noto Sans Runic, serif"
    fontSize: "17px"
    letterSpacing: "3px"
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
components:
  button-primary:
    backgroundColor: "{colors.runic-gold}"
    textColor: "{colors.gold-ink}"
    rounded: "{rounded.sm}"
    padding: "8px 16px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.snow}"
    rounded: "{rounded.sm}"
    padding: "8px 16px"
  fab-add:
    backgroundColor: "{colors.runic-gold}"
    textColor: "{colors.gold-ink}"
    size: "56px"
  task-row:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.snow}"
    typography: "{typography.title}"
    padding: "10px 6px"
---

# Design System: Atreus

## Overview

**Creative North Star: "Winter light"**

A northern night lit from one place. The ground is nearly black blue, text is snow, and gold appears only where something is alive: the ridge, the primary action, what is selected, and the runes that say how the day stands. It is a tool first: dense ruled rows, no decoration between the owner and the list.

**Key Characteristics:**
- One theme, dark.
- Ruled rows, flat surfaces, a gold ridge under every header.
- Runes always spell something true, with the English under them.

## Colors

Cold neutrals, one warm light, one alarm.

### Primary
- **Runic Gold** (#e8b44a): ridges (large on Today, thin under every header), primary button, floating Add, selected navigation, focus ring, completed checkbox.

### Secondary
- **War Red** (#c8372d): fills only (priority 1, the Q1 badge). Text in red uses **War Text** (#ff7a6b): overdue, deadlines, destructive menu entries.

### Neutral
- **Ground** (#0a1118), **Surface** (#101c27), **Surface Hover** (#162736).
- **Rule** (#233644) and **Strong Rule** (#3d5a6e).
- **Field Rule** (#56768c): the border of a field, 3:1 on every surface. Placeholders are Muted.
- **Snow** (#f4f1ea), **Frost** (#c4d6da), **Muted** (#93a9b6). All three pass 4.5:1 on every surface.

### Named Rules
**The Live Gold Rule.** Gold marks what is live or actionable. It is not used to decorate.

**The Red Text Rule.** War Red never sets text; War Text does.

## Typography

**Display Font:** Marcellus. **Body Font:** Figtree. **Runes:** Noto Sans Runic. All served from `frontend/fonts` under the OFL.

### Hierarchy
- **Display** (400, 44px): the Today title only.
- **Headline** (400, 24px): view titles; 17 to 22px for section, card and modal headings.
- **Title** (600, 16px): task titles.
- **Body** (400, 13px): task meta, tips, menus.
- **Label** (600, 12px, 0.14em, uppercase): the English under the runes.

### Named Rules
**The Twelve Pixel Floor.** No text is smaller than 12px.

**The One Weight Rule.** Marcellus is only ever 400.

## Layout

A 236px sidebar, a drawer at 992px and below, one phone breakpoint at 576px. Phone headers are 64px and others 56px; every one has the aurora gradient and ends in a thin gold ridge. The Today header is 236px, 172px on screens 700px high or less, and folds to the compact height when a long list scrolls. Rows are at least 60px on a phone, with 44px touch targets.

## Elevation & Depth

Flat. Depth comes from surface tone and 1px rules. Shadows belong only to things that float.

### Shadow Vocabulary
- **Floating panel** (`0 20px 40px -15px rgba(0,0,0,0.7)`): modals, menus, the drawer.
- **Gold lamp** (`0 6px 20px rgba(232,180,74,0.35)`): the phone's Add button, nothing else.

## Shapes

Gently curved (6, 8, 12px). The diamond is the signature: the checkbox. Circles are for floating buttons and today's date.

## Components

### Buttons
Flat gold with dark ink for the primary action; surface with a rule for the rest. Hover brightens. Focus is a 2px gold outline.

### Task rows
No box: a rule underneath, surface tint on hover. Meta is plain text with an icon, muted; lateness and deadlines are War Text and bold.

### Priority diamond
Priority 1 filled war red; 2 gold holding a smaller diamond; 3 snow crossed by a bar; none a muted outline. A completed one is filled gold. A 44px square takes the tap.

### Undo toast
A floating surface with a strong rule, the task named in snow and a gold Undo button 44px high. Centred at the bottom, above the Add button on a phone and below the drawer and modals.

### Battery
The slider at the top of Today is the battery: a 22px track with a field rule, filled gold up to the level, war red at 30% or less, and a rule-coloured fill until it is set. The percentage and a sentence always say the same. A snow bar is the handle, the touch area is 44px high, and the focus outline is on the track. Unlike a task row it sits on a surface, as it is a control and not part of the list.

### Signature header
Aurora gradient (#10263a to #1b4350 to ground), a gold mountain ridge (2.5px stroke), the date and "N of M done", and a rune band between two gold rules.

### Inputs and navigation
Fields sit on the ground with a field rule, gold border and soft gold ring on focus. The selected navigation entry has a gold tint and gold text.

### Chips
In the Year, a category's colour fills its spans under dark ink. The eight colours (`[data-color]` in `styles.css`) leave out gold and war red, which keep their meaning. A pencilled-in span is a dashed outline; the Great Deed and Raids have a snow edge and an icon.

Calendar chips and quadrant badges put dark ink on gold, snow and muted fills, and snow on war red.

## Do's and Don'ts

### Do:
- **Do** take colours from the `:root` tokens in `styles.css`.
- **Do** tell priority and state by shape or words as well as colour.
- **Do** keep every asset in the repository.
- **Do** let motion say what changed: where a row went, where a month came from. Keep it under 350ms, easing out (in, when something leaves); only a completed task, the gold fading from a new row, the ridge and the Year's spans take longer.

### Don't:
- **Don't** add a second theme.
- **Don't** box task rows or mark them with a coloured side bar.
- **Don't** show runes that do not spell something, or runes without the English.
- **Don't** use emoji as icons in the interface.
