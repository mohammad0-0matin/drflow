---
name: tailwind-best-practices
description: Tailwind CSS class ordering conventions and mobile-first styling rules.
---
# Tailwind CSS Best Practices & Clean Code Rules

## 1. Strict Class Ordering
You MUST order Tailwind classes logically to ensure readability. Always follow this exact order (similar to the Prettier Tailwind plugin):
1. **Layout/Positioning:** `absolute`, `relative`, `flex`, `grid`, `block`, `hidden`
2. **Box Alignment:** `items-center`, `justify-center`, `gap-4`
3. **Spacing:** `p-4`, `m-2`, `px-6`
4. **Sizing:** `w-full`, `h-10`, `max-w-md`
5. **Typography:** `text-sm`, `font-bold`, `text-center`, `leading-tight`
6. **Colors & Backgrounds:** `bg-background`, `text-foreground`, `opacity-90`
7. **Borders & Shadows:** `rounded-md`, `border`, `shadow-sm`
8. **Effects & Transitions:** `transition-colors`, `duration-200`, `ease-in-out`
9. **States (Hover/Focus):** `hover:bg-muted`, `focus:ring-2`
10. **Responsive:** `sm:flex-row`, `md:w-1/2`

## 2. Mobile-First Approach
- **ALWAYS write mobile-first.** Define the base styles for mobile screens first (without any prefixes).
- Use responsive prefixes (`sm:`, `md:`, `lg:`) ONLY for overriding styles on larger screens.
- *Example:* `
