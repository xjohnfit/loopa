# Design files

Image and design source files that aren't app code. Nothing here is served or bundled:
the images the app uses live in `mobile/assets/`.

| File | What it is |
|---|---|
| `brand/mark.svg` | The logo master: one stroke that reads as both a cursive "L" and a loop. Edit this one. |
| `brand/mark-1024-transparent.png` | Transparent export for READMEs and portfolios. Generated, don't edit by hand. |

After changing `mark.svg`, run `python3 scripts/generate-assets.py` from `mobile/` to
regenerate the PNG above and every icon in `mobile/assets/`.
