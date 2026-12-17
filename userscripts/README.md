# Rodzynki — userscript

Marks offers on Amazon pages **you open yourself** (amazon.pl, amazon.de): a price that looks like an EUR amount entered as PLN (red frame, `€→zł? ×4.2`), deep discounts (≥ 67%), multi-buy titles (`2 za 1`) and German titles on amazon.pl (`tytuł DE`, listings copied from amazon.de). Without a struck reference price (most amazon.pl result cards), it compares each card with similar cards on the same page — same brand (first word) and a shared model word — and marks a PLN price about 4× below their median (`€→zł? vs podobne`). Best used after sorting a model search by price. Each marked card gets a link to the same ASIN on the other marketplace. The floating counter toggles "only marked".

The script reads only the page already in your browser: no network requests, no scrolling, clicking or navigation, no storage (`@grant none`; enforced by `test-rodzynki.cjs`). A mark is a lead to check, not proof of a pricing error.

## Install
1. Firefox for Android (Opera for Android does not run extensions) or a desktop browser: add the **Violentmonkey** or **Tampermonkey** extension.
2. Open https://raw.githubusercontent.com/miixtom/feed-sync-core/main/userscripts/rodzynki.user.js and confirm *Install*. Updates arrive from the same address.

## Test
`node --test userscripts/test-rodzynki.cjs`
