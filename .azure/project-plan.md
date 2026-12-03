# Petal Picker — Project Plan (Draft)

**Status: Approved by user.**

## Goal

Create a relaxing, educational flower-picking game that runs locally in a web
browser from this workspace. Players select a flower, click or tap its petals
one at a time to collect them, and learn a little about each flower.

## MVP experience

- Show one hand-drawn-style flower close-up at a time.
- Include several flower varieties, combining real species with imaginative
  flowers. Each entry has a name and a short educational or world-building fact.
- Let players select petals individually by mouse or touch. Visually update the
  flower as petals are collected and show the collected petals in a collection
  journal.
- Provide clear progress, a way to choose another flower, and a gentle,
  non-timed experience.
- Keep the layout usable on desktop and mobile-sized browser screens.

## Technical direction

- Build a static, client-side browser game using HTML, CSS, and JavaScript.
- No backend, accounts, cloud services, or package installation.
- Save the collection in browser local storage so progress survives a refresh.
- Use original CSS/SVG illustrations rather than external assets.
- Include simple local run instructions in the project README.

## Acceptance criteria

1. The game opens locally in a browser and supports mouse and touch selection.
2. Players can switch among multiple flower types and collect petals one at a
   time.
3. The journal reflects collected petals and remains available after refresh.
4. Flower descriptions and facts are readable, and the experience has no timer
   or penalty for taking time.
5. The interface adapts to desktop and mobile-sized screens.

## Out of scope

Online multiplayer, user accounts, cloud saves, monetization, and deployment.
