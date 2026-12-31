# Virtual Try-On — switching to the real AI engine (FASHN)

> Jackets and hats already have hand-made pictures in the fitting room (`/fitting-room/`).
> This engine is only offered for jackets that have none, and only once a real
> `TRYON_BACKEND` is set.

The "on-model" preview is **cached per (product, mannequin)** — generated once,
then served to every visitor. So a paid engine costs ~one generation per product,
not per view. The engine is pluggable via `TRYON_BACKEND`.

## 1. Replace the placeholder mannequin (REQUIRED for good results)
The shipped `store/static/store/tryon/mannequins/mannequin_studio.png` is a flat
placeholder silhouette. FASHN dresses a **real model photo**, so the output is
only as good as this image. Replace the file (keep the same name) with a real,
front-facing, full/upper-body model photo on a plain background.
- A real neutral face, or cropped at the upper chest/neck. Avoid the black mask.
- Different photo sizes are FINE — FASHN auto-detects the body/pose.

To offer several skin tones, add entries to `MANNEQUINS` in `store/tryon.py`
(e.g. `{'key': 'fair', ...}, {'key': 'olive', ...}, {'key': 'deep', ...}`) and
drop a matching `mannequin_<key>.png` beside the studio one — same pose /
framing / lighting across all of them, only skin tone differs. No other code
changes are needed.

## 2. Get an API key
- **FASHN** (recommended, commercial license): https://fashn.ai → API → key.
  Has trial credits; then ~$0.075/image (cheaper at volume). Cached = one-time per product.
- (Do **not** use the Replicate `cuuupid/idm-vton` model in production — it is
  CC BY-NC-SA, non-commercial only.)

## 3. Configure environment
No new dependency — `requests` is already in requirements.txt.
```
TRYON_BACKEND=fashn
TRYON_API_KEY=fa-xxxxxxxx          # your FASHN key
TRYON_CATEGORY=tops                # tops | bottoms | one-pieces (jackets = tops)
# TRYON_FASHN_RESTORE_BG=1         # optional: keep the model's background
```
(`settings.py` already reads `TRYON_BACKEND` and `TRYON_API_KEY`.)

## 4. Generate the catalog
- Visiting a product page auto-generates + caches its previews on first load, OR
- Admin → **Mannequin Try-Ons** → select rows → action **"Regenerate selected
  on-model previews"** (use this after you swap the mannequin photos or product image).

## Notes
- Try-on only makes sense for wearable garments. For accessories (belts, bags,
  hats) consider hiding the widget — FASHN categories are tops/bottoms/one-pieces.
## Free test with LightX (no card)
`LightXTryOnBackend` is implemented (`TRYON_BACKEND=lightx`). LightX gives 25 free
credits on signup with no credit card — good for trying the real AI before paying.
1. Get a key: https://www.lightxeditor.com/api/ → "Generate API Key Now".
2. In `.env`: paste it into `TRYON_API_KEY`, set `TRYON_BACKEND=lightx`.
3. Restart runserver, open a product (first run ~15–40s), then regenerate cached
   rows via the admin action if a `mock` preview was already stored.
LightX uploads both images itself (no public URL needed) and the result is cached
on our side, so its 24h auto-delete of outputs doesn't affect the stored preview.
