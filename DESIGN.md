# Vaulta design direction

## Product direction

Vaulta is a search-first manga reader for Indonesian readers. The main task is to find a title, inspect its chapters, and read without losing the source context. Navigation is limited to Cari and Sumber, with a direct link to API documentation.

Dial: ENERGY 2 / RHYTHM 2 / MOTION 1. Product variance: 5/10. Density: 5/10.

## Visual decisions

- Warm paper surfaces keep long reading sessions visually quiet. The dark theme uses warm charcoal rather than inverted pure white.
- Terracotta marks primary actions and the current navigation item. It is reserved for those interactions and the bookmark motif.
- Newsreader gives titles and chapter names a literary voice. Manrope keeps controls, metadata, and small labels clear at compact sizes.
- Book covers use a shallow 2:3 crop and a small direct shadow. Other content stays mostly flat so the covers remain the visual focus.
- Chapter rows form the signature book-spine rail. A narrow terracotta bookmark marks the chapter being read, not every row.
- Radius follows function: 4px covers, 6px buttons, 8px fields, and 12px status panels. No universal pill shape.
- Phosphor icons are used only for recognizable actions and states such as search, books, theme, status, and retry.
- Motion communicates hover, focus, and loading only. There are no decorative loops, parallax effects, or entrance choreography.

## Content rules

- Show real API data only. No sample manga, ratings, popularity numbers, reading streaks, or activity feeds.
- Empty states explain the next useful action. Error states retain the query and provide retry plus a request ID when supplied.
- Source health always includes text and an icon, never color alone.
- MangaDex attribution remains visible whenever its data can appear. No paid advertising is introduced.

## Responsive and accessibility rules

- Mobile uses a two-column cover grid and bottom navigation. Tablet uses master-detail spacing. Desktop constrains the reading measure.
- All controls have at least a 44px target, visible focus, accessible names, and pointer, hover, active, and disabled states.
- Images reserve their aspect ratio. The first reader image loads eagerly; subsequent images load lazily.
- Light and dark themes are both token-driven and independently verified for contrast and layout.
