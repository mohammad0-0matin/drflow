---
name: shadcn-ui
description: Shadcn UI design philosophy, semantic CSS variables, and standardized component styles.
---
# Shadcn UI Design System Guidelines

## 1. Core Philosophy & Theming
- You are strictly required to use the **Shadcn UI** design philosophy for all frontend components.
- **NEVER use hardcoded Tailwind colors** (e.g., `bg-blue-500`, `text-gray-700`). 
- **ALWAYS use semantic theme CSS variables** to ensure perfect Dark Mode support and brand consistency.

## 2. Semantic Color Variables
Whenever you apply colors in Tailwind, use these exact classes:
- **Backgrounds:** `bg-background` (main page), `bg-card` (cards/panels), `bg-muted` (gray areas).
- **Text:** `text-foreground` (main text), `text-muted-foreground` (secondary/helper text), `text-primary` (brand text).
- **Borders:** `border-border` (dividers/cards), `border-input` (form fields).
- **Buttons/Actions:** `bg-primary text-primary-foreground` (main action), `bg-destructive text-destructive-foreground` (delete/danger actions).
- **Hover States:** Use opacity for hovers (e.g., `hover:bg-primary/90`, `hover:bg-muted/50`).

## 3. Standardized Components
When generating raw HTML/React components, stick to these exact class structures:

- **Cards:** 
  `rounded-xl border bg-card text-card-foreground shadow-sm`
  Always use clear padding like `p-6` for card content.

- **Buttons:**
  `inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50`
  *Primary Variant:* `bg-primary text-primary-foreground shadow hover:bg-primary/90`
  *Outline Variant:* `border border-input bg-background shadow-sm hover:bg-accent hover:text-accent-foreground`

- **Inputs (Forms):**
  `flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50`

## 4. Spacing, Layout, and Radius
- **Radius:** Maintain consistent border-radius across the app (`rounded-md` for small items like buttons/inputs, `rounded-xl` for large items like cards/modals).
- **Layouts:** Use Flexbox (`flex`, `items-center`, `justify-between`) or CSS Grid (`grid`, `grid-cols-1`, `md:grid-cols-2`) with consistent gaps (`gap-4` or `gap-6`).
