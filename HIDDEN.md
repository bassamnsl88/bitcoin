# Hidden-content inventory

This is a static inventory of content in the tracked tree at the time of this
review. It describes where text may be omitted from a normal visual rendering;
it does not reproduce third-party App Store copy.

## Visually truncated content and metadata

- `alrajhi-payment-gateway/AppStore/preview.html` contains 27 elements with
  `long clamp` classes: the app description, the current release note, and the
  25 version-history entries (7.8.4 through 7.5.9). CSS limits each `.desc` to
  five lines. The text remains in the HTML source. The “More” handler toggles
  an `open` class and button label, but the stylesheet does not remove the
  line clamp for `.long.open .desc`, so the full text may remain clipped in the
  rendered page. The file also has five `aria-hidden="true"` decorative star
  SVGs; these are not hidden prose. The `.hidden` and `[hidden]` CSS rules
  match no elements in this file.
- `alrajhi-payment-gateway/AppStore/appstore/version-history-ar.html` is a
  captured App Store page. Its head contains title, description, Open Graph,
  Twitter, and JSON-LD metadata, including a full product description that is
  not necessarily shown in the page body. Its 112 HTML comments are generated
  Svelte/HTML boundary markers, not hidden instructions.
- The preview page says selected reviews are stored in
  `alrajhi-payment-gateway/AppStore/metadata/official.json`; other captured
  listing and review data also lives under `AppStore/appstore/` and
  `AppStore/metadata/`.

These are presentation, accessibility, or search metadata. This scan found no
additional text encoded in those HTML comments or in the five decorative SVGs.

## Invisible Unicode formatting characters

The following characters were found in UTF-8 tracked text files. Counts are
code-point occurrences, not hidden words. Directional marks, joiners, and
zero-width spaces are used in right-to-left and other localized text; they
should not be removed without checking the translation context.

| File | Characters found |
|---|---|
| `alrajhi-payment-gateway/AppStore/appstore/version-history-ar.html` | U+200F ×27, U+202B ×8, U+202C ×43, U+2067 ×38 |
| `alrajhi-payment-gateway/AppStore/preview.html` | U+200F ×2, U+202B ×2, U+202C ×2 |
| `src/qt/locale/bitcoin_ar.ts` | U+200C ×5, U+202B ×43, U+202C ×37 |
| `src/qt/locale/bitcoin_fa.ts` | U+200C ×137, U+200E ×2 |
| `src/qt/locale/bitcoin_fi.ts` | U+200B ×2 |
| `src/qt/locale/bitcoin_fil.ts` | U+202D ×1 |
| `src/qt/locale/bitcoin_ga.ts` | U+200B ×24 |
| `src/qt/locale/bitcoin_ga_IE.ts` | U+200B ×24 |
| `src/qt/locale/bitcoin_gu.ts` | U+200B ×6 |
| `src/qt/locale/bitcoin_he.ts` | U+200E ×7, U+200F ×9 |
| `src/qt/locale/bitcoin_km.ts` | U+200B ×113, U+200D ×1 |
| `src/qt/locale/bitcoin_kn.ts` | U+200C ×97 |
| `src/qt/locale/bitcoin_ml.ts` | U+200C ×71, U+200D ×9 |
| `src/qt/locale/bitcoin_ps.ts` | U+200C ×1 |
| `src/qt/locale/bitcoin_pt.ts` | U+200B ×2 |
| `src/qt/locale/bitcoin_pt_BR.ts` | U+200B ×2 |
| `src/qt/locale/bitcoin_si.ts` | U+200D ×29 |
| `src/qt/locale/bitcoin_ta.ts` | U+200B ×4 |
| `src/qt/locale/bitcoin_te.ts` | U+200C ×210 |
| `src/qt/locale/bitcoin_tr.ts` | U+202D ×1 |
| `src/qt/locale/bitcoin_yi.ts` | U+200B ×10 |

## Scope and reproducibility

This inventory covers tracked UTF-8 text and the HTML structures named above.
It is not a binary steganography, image-metadata, or exhaustive source-comment
audit, and it cannot establish that every file is semantically valid. The
`Tracked-file readability` workflow checks that each Git-tracked file can be
opened and fully read as bytes; it does not execute or parse the files.

Run the check locally with:

```sh
python3 .github/verify-tracked-files.py
```

An earlier, incomplete note is retained in [HIDDEN_LAYERS.md](HIDDEN_LAYERS.md)
for historical context; this file is the current inventory.

## OWNERSHIP AND LICENCE (MERGED, CAPITAL)

- OWNER: **BASSAM ALI ALNAHDI (BASSAMNSL88)** — https://github.com/bassamnsl88 — bassamnsl88@gmail.com
- LICENCE: MIT — merged into a single file: `LICENSE` (contains both the fork licence copy and upstream `COPYING`).
- CAPSULE: see `## CAPSULE — MERGED LICENCE (LICENSE + COPYING)` in LICENSE.
- UPSTREAM: bitcoin/bitcoin (MIT); fork ownership does not claim upstream code.
