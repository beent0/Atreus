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
  aurora-top: "#10263a"
  aurora: "#1b4350"
  rune-gloss: "#d9cba6"
  scrim: "rgba(3, 6, 10, 0.7)"
  well: "rgba(0, 0, 0, 0.15)"
  raised: "rgba(255, 255, 255, 0.08)"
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
  display-phone:
    fontFamily: "Marcellus, Georgia, serif"
    fontSize: "30px"
    fontWeight: 400
  heading-lg:
    fontFamily: "Marcellus, Georgia, serif"
    fontSize: "22px"
    fontWeight: 400
  heading-md:
    fontFamily: "Marcellus, Georgia, serif"
    fontSize: "20px"
    fontWeight: 400
  heading-sm:
    fontFamily: "Marcellus, Georgia, serif"
    fontSize: "18px"
    fontWeight: 400
  figure:
    fontFamily: "Figtree, system-ui, sans-serif"
    fontSize: "48px"
    fontWeight: 700
  control:
    fontFamily: "Figtree, system-ui, sans-serif"
    fontSize: "14px"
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
  xs: "4px"
  pill: "999px"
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

### Over a surface
`--scrim` behind a dialog, `--well` for what is sunk into a surface, `--raised` for what stands on it. The aurora's two blues and the words under the runes have tokens too.

### Named Rules
**The Live Gold Rule.** Gold marks what is live or actionable. It is not used to decorate.

**The Red Text Rule.** War Red never sets text; War Text does.

## Typography

**Display Font:** Marcellus. **Body Font:** Figtree. **Runes:** Noto Sans Runic. All served from `frontend/fonts` under the OFL.

### Hierarchy
- **Display** (400, 44px): the Today title only.
- **Headline** (400, 24px): view titles; 17 to 22px for section, card and modal headings.
- **Title** (600, 16px): task titles.
- **Control** (14px): what is typed or chosen in a field, tables, and figures beside a control.
- **Body** (400, 13px): task meta, tips, menus.
- **Figure** (48px): the one number of a card, and the icon of an empty view.
- **Label** (600, 12px, 0.14em, uppercase): the English under the runes.

### Named Rules
**The Twelve Pixel Floor.** No text is smaller than 12px.

**The One Weight Rule.** Marcellus is only ever 400.

## Layout

A 236px sidebar, a drawer of up to 300px at 992px and below, one phone breakpoint at 576px. Phone headers are 64px and others 56px; every one has the aurora gradient and ends in a thin gold ridge. The Today header is 236px, 172px on screens 700px high or less, and folds to the compact height when a long list scrolls, in a window 500px high or less, and on a phone while the focus timer runs. The Today header's two heights are minimums, as is the height of a calendar day: text may be twice as large on Android. Rows are at least 60px on a phone, with 44px touch targets.

## Elevation & Depth

Flat. Depth comes from surface tone and 1px rules. Shadows belong only to things that float.

### Shadow Vocabulary
- **Floating panel** (`0 20px 40px -15px rgba(0,0,0,0.7)`): modals, menus, the drawer.
- **Gold lamp** (`0 6px 20px rgba(232,180,74,0.35)`): the phone's Add button, nothing else.

## Shapes

Gently curved (6, 8, 12px); 4px for bars and scrollbars, and full pills for counts and tags. The diamond is the signature: the checkbox. Circles are for floating buttons and today's date.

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
The slider at the top of Today is the battery: a 22px track with a field rule, filled gold up to the level, war red at 30% or less, and a rule-coloured fill until it is set. On a phone it is one line, its name and the slider, until it is set. A battery that is set folds to one 44px line with its level and what is left; a press opens the slider. The percentage and a sentence always say the same. A snow bar is the handle, the touch area is 44px high, and the focus outline is on the track. Unlike a task row it sits on a surface, as it is a control and not part of the list.

### Signature header
Aurora gradient (#10263a to #1b4350 to ground), a gold mountain ridge (2.5px stroke), the date and "N of M done", and a rune band between two gold rules.

### Assistant
A floating panel on a wide screen, and the whole screen of a phone.

### Inputs and navigation
Fields sit on the ground with a field rule, gold border and soft gold ring on focus. The selected navigation entry has a gold tint and gold text.

### Chips
In the Year, a category's colour fills its spans under dark ink. The eight colours (`[data-color]` in `styles.css`) leave out gold and war red, which keep their meaning. A pencilled-in span is a dashed outline; the Great Deed and Raids have a snow edge and an icon. A day with a logbook entry has a short snow line under its number; a deadline is a red corner, so shape tells them apart as well as colour.

The words quick add reads have a colour for each kind, as a 1px outline, a 24% tint behind the word in the title, and the text of its chip (`[data-kind]` in `styles.css`): date and time pine, repeat ice, estimate copper, project and section fjord, label heather, deadline and priority 1 War Text, the other priorities their own colour. The word itself stays snow.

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
