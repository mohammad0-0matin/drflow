---
name: motion-principles
description: Design motion principles, transitions, skeleton loaders, and micro-interactions for UI components.
---
# Design Motion Principles (Micro-interactions)

## 1. Natural Transitions
- **Hover States:** ALL clickable elements (buttons, links, cards) MUST have a hover state with a smooth transition.
- **Duration & Easing:** Use `transition-all duration-200 ease-in-out` as the default for hover effects. Avoid abrupt color or size changes.

## 2. Entrance Animations
- **Staggered Loading:** When loading a list of items (e.g., cards or table rows), animate them entering the screen slightly staggered (e.g., fading in and sliding up by 10px).
- **Skeleton Loaders:** Always use pulsating skeleton loaders (`animate-pulse` in Tailwind) while fetching data, rather than showing a blank screen or a simple spinner.

## 3. Feedback & State Changes
- **Active/Click State:** Buttons should slightly scale down when clicked (e.g., `active:scale-95`).
- **Smooth Expansion:** Accordions, dropdowns, and modals must fade in and scale slightly (from 95% to 100%) rather than instantly appearing.
