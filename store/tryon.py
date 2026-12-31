"""
Pluggable virtual try-on backends.

The view calls `get_backend().run(person_bytes, garment_bytes)` and gets back
the bytes of a result image. Today the default 'mock' backend composites the
garment over the customer photo with Pillow so the whole flow works end to end
with no signup. To go live, implement one of the skeletons below and set
TRYON_BACKEND + TRYON_API_KEY in the environment.
"""
import io
import logging
import os

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files.base import ContentFile
from PIL import Image, ImageChops, ImageDraw, ImageOps

logger = logging.getLogger(__name__)

MAX_WIDTH = 900          # cap the working size so requests stay light
GARMENT_SCALE = 0.62     # garment width relative to the person photo
WHITE_CUTOFF = 235       # pixels brighter than this become transparent


class TryOnError(Exception):
    """Raised when a backend cannot produce a result."""


def _load(image_bytes):
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img)      # respect phone photo rotation
    return img.convert('RGBA')


def _drop_white_background(garment):
    """Make a flat white product background transparent (good-enough for demo)."""
    garment = garment.convert('RGBA')
    r, g, b, _ = garment.split()
    # Per-pixel minimum channel: a pixel is "white" only if R, G and B are all high.
    min_channel = ImageChops.darker(ImageChops.darker(r, g), b)
    mask = min_channel.point(lambda v: 0 if v > WHITE_CUTOFF else 255)
    garment.putalpha(mask)
    return garment


def _caption(canvas, text):
    draw = ImageDraw.Draw(canvas)
    w, h = canvas.size
    bar_h = max(28, h // 22)
    draw.rectangle([0, h - bar_h, w, h], fill=(46, 31, 26, 230))
    draw.text((14, h - bar_h + bar_h // 4), text, fill=(234, 221, 207, 255))
    return canvas


def _data_uri(image_bytes):
    """Encode raw image bytes as a base64 data URI (for JSON image APIs)."""
    import base64
    head = image_bytes[:12]
    if head.startswith(b'\x89PNG'):
        mime = 'image/png'
    elif head[:3] == b'\xff\xd8\xff':
        mime = 'image/jpeg'
    elif head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        mime = 'image/webp'
    else:
        mime = 'image/jpeg'
    return f'data:{mime};base64,{base64.b64encode(image_bytes).decode("ascii")}'


def _downscale(image_bytes, max_dim=1536, quality=85):
    """Flatten to RGB JPEG and cap the longest side so uploads stay within
    third-party API size limits (e.g. LightX rejects oversized images)."""
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img)
    if img.mode in ('RGBA', 'LA', 'P'):
        img = img.convert('RGBA')
        bg = Image.new('RGB', img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert('RGB')
    w, h = img.size
    if max(w, h) > max_dim:
        ratio = max_dim / max(w, h)
        img = img.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, format='JPEG', quality=quality)
    return out.getvalue()


class MockTryOnBackend:
    """Demo engine: overlays the garment on the customer photo (no real AI)."""
    name = 'mock'

    def run(self, person_bytes, garment_bytes):
        try:
            person = _load(person_bytes)
            if person.width > MAX_WIDTH:
                ratio = MAX_WIDTH / person.width
                person = person.resize((MAX_WIDTH, int(person.height * ratio)))

            target_w = int(person.width * GARMENT_SCALE)
            garment = _load(garment_bytes)
            ratio = target_w / garment.width
            garment = garment.resize((target_w, int(garment.height * ratio)))
            garment = _drop_white_background(garment)

            canvas = Image.new('RGBA', person.size, (255, 255, 255, 255))
            canvas.alpha_composite(person)
            x = (person.width - garment.width) // 2
            y = int(person.height * 0.22)
            canvas.alpha_composite(garment, (x, y))
            _caption(canvas, 'Virtual Try-On  ·  demo preview')

            out = io.BytesIO()
            canvas.convert('RGB').save(out, format='JPEG', quality=88)
            return out.getvalue()
        except Exception as exc:  # never hard-fail the demo
            logger.warning('Mock try-on composite failed, using fallback: %s', exc)
            return self._side_by_side(person_bytes, garment_bytes)

    def _side_by_side(self, person_bytes, garment_bytes):
        person = _load(person_bytes)
        garment = _load(garment_bytes)
        h = min(person.height, 700)
        person = person.resize((int(person.width * h / person.height), h))
        garment = garment.resize((int(garment.width * h / garment.height), h))
        canvas = Image.new('RGB', (person.width + garment.width, h), (255, 255, 255))
        canvas.paste(person.convert('RGB'), (0, 0))
        canvas.paste(garment.convert('RGB'), (person.width, 0))
        out = io.BytesIO()
        canvas.save(out, format='JPEG', quality=88)
        return out.getvalue()


class ReplicateTryOnBackend:
    """Skeleton for Replicate-hosted IDM-VTON.

    WARNING: the popular `cuuupid/idm-vton` model is licensed CC BY-NC-SA 4.0 —
    NON-COMMERCIAL only. Do NOT use it for a real store. For commercial use pick
    the FASHN backend (purpose-built, commercially licensed) or another
    commercially-licensed try-on model. This skeleton is left for experiments.
    """
    name = 'replicate'
    MODEL = 'cuuupid/idm-vton'  # non-commercial license — see warning above

    def run(self, person_bytes, garment_bytes, category=None):
        token = getattr(settings, 'TRYON_API_KEY', '')
        if not token:
            raise TryOnError('TRYON_API_KEY is not set for the Replicate backend.')
        # import replicate
        # client = replicate.Client(api_token=token)
        # output = client.run(f'{self.MODEL}:<version>', input={
        #     'human_img': io.BytesIO(person_bytes),
        #     'garm_img': io.BytesIO(garment_bytes),
        #     'garment_des': 'jacket',
        # })
        # import requests; return requests.get(str(output), timeout=60).content
        raise TryOnError('Replicate backend not wired (non-commercial license) — use TRYON_BACKEND=fashn.')


class FashnTryOnBackend:
    """FASHN.ai try-on — commercially licensed, purpose-built, higher quality.

    Sends the model (mannequin) and garment as base64 data URIs so local images
    work with no public hosting, starts a prediction, polls until it completes,
    then downloads and returns the result image bytes.
    Docs: https://docs.fashn.ai/fashn-api/endpoints
    """
    name = 'fashn'
    RUN_ENDPOINT = 'https://api.fashn.ai/v1/run'
    STATUS_ENDPOINT = 'https://api.fashn.ai/v1/status/{id}'
    POLL_SECONDS = 2.5
    TIMEOUT_SECONDS = 90

    def run(self, person_bytes, garment_bytes, category=None):
        import time
        import requests

        token = getattr(settings, 'TRYON_API_KEY', '')
        if not token:
            raise TryOnError('TRYON_API_KEY is not set for the FASHN backend.')

        category = category or getattr(settings, 'TRYON_CATEGORY', 'tops')
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
        }
        payload = {
            'model_image': _data_uri(person_bytes),     # the mannequin / model
            'garment_image': _data_uri(garment_bytes),  # the product photo
            'category': category,                        # tops | bottoms | one-pieces
        }
        # Optional knobs, only sent when configured (avoids InputValidationError).
        if getattr(settings, 'TRYON_FASHN_RESTORE_BG', False):
            payload['restore_background'] = True

        try:
            resp = requests.post(self.RUN_ENDPOINT, json=payload, headers=headers, timeout=30)
        except requests.RequestException as exc:
            raise TryOnError(f'FASHN request failed: {exc}')
        if resp.status_code >= 400:
            raise TryOnError(f'FASHN run error {resp.status_code}: {resp.text[:300]}')

        data = resp.json()
        if data.get('error'):
            raise TryOnError(f'FASHN error: {data["error"]}')
        pred_id = data.get('id')
        if not pred_id:
            raise TryOnError('FASHN did not return a prediction id.')

        deadline = time.time() + self.TIMEOUT_SECONDS
        while time.time() < deadline:
            time.sleep(self.POLL_SECONDS)
            try:
                s = requests.get(self.STATUS_ENDPOINT.format(id=pred_id), headers=headers, timeout=30)
            except requests.RequestException as exc:
                raise TryOnError(f'FASHN status poll failed: {exc}')
            sdata = s.json()
            status = sdata.get('status')
            if status == 'completed':
                outputs = sdata.get('output') or []
                if not outputs:
                    raise TryOnError('FASHN completed but returned no image.')
                img = requests.get(outputs[0], timeout=60)
                if img.status_code >= 400:
                    raise TryOnError('Could not download the FASHN result image.')
                return img.content
            if status in ('failed', 'canceled'):
                raise TryOnError(f'FASHN {status}: {sdata.get("error") or status}')
            # starting / in_queue / processing → keep polling

        raise TryOnError('FASHN timed out before completing.')


class LightXTryOnBackend:
    """LightX virtual try-on — commercial, 25 free credits on signup (no card).

    LightX takes image URLs, so we first upload both the model (mannequin) and
    the garment via LightX's upload endpoint (the mannequin is a local static
    file with no public URL), then start the try-on and poll until it's ready.
    Get a free key: https://www.lightxeditor.com/api/ → "Generate API Key".
    Endpoint: https://api.lightxeditor.com/external/api/v2/aivirtualtryon
    """
    name = 'lightx'
    BASE = 'https://api.lightxeditor.com/external/api/v2'
    POLL_SECONDS = 3
    TIMEOUT_SECONDS = 120

    def run(self, person_bytes, garment_bytes, category=None):
        import time
        import requests

        token = getattr(settings, 'TRYON_API_KEY', '')
        if not token:
            raise TryOnError('TRYON_API_KEY is not set for the LightX backend.')
        headers = {'x-api-key': token, 'Content-Type': 'application/json'}

        person_url = self._upload(person_bytes, headers)
        garment_url = self._upload(garment_bytes, headers)

        run_resp = self._post(
            f'{self.BASE}/aivirtualtryon',
            {'imageUrl': person_url, 'styleImageUrl': garment_url},
            headers,
        )
        body = self._body(run_resp, 'run')
        order_id = body.get('orderId') or body.get('id')
        if not order_id:
            raise TryOnError(f'LightX did not return an orderId: {run_resp}')

        deadline = time.time() + self.TIMEOUT_SECONDS
        while time.time() < deadline:
            time.sleep(self.POLL_SECONDS)
            st = self._post(f'{self.BASE}/order-status', {'orderId': order_id}, headers)
            sb = self._body(st, 'status')
            status = (sb.get('status') or '').lower()
            if status in ('active', 'completed', 'success', 'done'):
                out = sb.get('output') or sb.get('outputUrl') or sb.get('image')
                if not out:
                    raise TryOnError(f'LightX completed but returned no output URL: {st}')
                img = requests.get(out, timeout=60)
                if img.status_code >= 400:
                    raise TryOnError('Could not download the LightX result image.')
                return img.content
            if status in ('failed', 'error', 'cancelled', 'canceled'):
                raise TryOnError(f'LightX {status}: {sb}')
            # init / processing / queued → keep polling

        raise TryOnError('LightX timed out before completing.')

    def _upload(self, image_bytes, headers):
        """Upload raw bytes to LightX, return the public image URL."""
        import requests

        # Normalise to a JPEG within LightX's size limits (fixes 'INVALID SIZE'
        # on large product photos).
        image_bytes = _downscale(image_bytes)
        ctype = 'image/jpeg'
        init = self._post(
            f'{self.BASE}/uploadImageUrl',
            {'uploadType': 'imageUrl', 'size': len(image_bytes), 'contentType': ctype},
            headers,
        )
        b = self._body(init, 'upload')
        put_url = b.get('uploadImage') or b.get('uploadImageUrl')
        final_url = b.get('imageUrl')
        if not put_url or not final_url:
            raise TryOnError(f'LightX upload init unexpected response: {init}')
        try:
            put = requests.put(put_url, data=image_bytes, headers={'Content-Type': ctype}, timeout=60)
        except requests.RequestException as exc:
            raise TryOnError(f'LightX image upload failed: {exc}')
        if put.status_code >= 400:
            raise TryOnError(f'LightX image upload failed: {put.status_code}')
        return final_url

    def _post(self, url, payload, headers):
        import requests
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=30)
        except requests.RequestException as exc:
            raise TryOnError(f'LightX request failed: {exc}')
        if r.status_code >= 400:
            raise TryOnError(f'LightX error {r.status_code}: {r.text[:300]}')
        return r.json()

    @staticmethod
    def _body(resp, ctx):
        """Return the 'body' dict, or raise a clear error if it's missing/null.

        LightX returns {'body': null, 'message': '...'} on failures; the null
        body used to crash with AttributeError, so surface the real message.
        """
        if isinstance(resp, dict):
            b = resp.get('body')
            if isinstance(b, dict):
                return b
            msg = resp.get('message') or resp.get('error') or resp
            raise TryOnError(f'LightX {ctx} failed: {msg}')
        raise TryOnError(f'LightX {ctx} failed: unexpected response {resp}')


MAX_PHOTO_PIXELS = 40_000_000


def clean_photo(data):
    """Decode an untrusted upload and return it as a fresh, upright JPEG."""
    try:
        img = Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP'))
        # Checked before decoding: a tiny file can unpack into gigabytes
        if img.width * img.height > MAX_PHOTO_PIXELS:
            raise TryOnError('Image dimensions are too large.')
        img = ImageOps.exif_transpose(img).convert('RGB')
        img.thumbnail((2000, 2000))
    except TryOnError:
        raise
    except Exception as exc:
        raise TryOnError('Please upload a JPEG, PNG or WebP photo.') from exc
    out = io.BytesIO()
    img.save(out, 'JPEG', quality=90)
    return out.getvalue()


_BACKENDS = {
    'mock': MockTryOnBackend,
    'replicate': ReplicateTryOnBackend,
    'fashn': FashnTryOnBackend,
    'lightx': LightXTryOnBackend,
}


def get_backend():
    name = getattr(settings, 'TRYON_BACKEND', 'mock')
    return _BACKENDS.get(name, MockTryOnBackend)()


# ---------------------------------------------------------------------------
# Mannequin try-on
#
# A fixed studio mannequin/model per "typаж". Because the model never changes,
# we generate each (product, mannequin) result ONCE and cache it on the
# MannequinTryOn row, then serve that image to every visitor. The generation
# goes through the same get_backend() abstraction, so flipping TRYON_BACKEND to
# 'fashn' / 'replicate' (and swapping the placeholder PNGs for real model
# photos) upgrades every product to photorealistic output with no code changes.
# ---------------------------------------------------------------------------

# Single studio mannequin. To add more typажи later, append entries here
# (e.g. {'key': 'deep', 'label': 'Deep'}) and drop a matching
# mannequin_<key>.png in store/static/store/tryon/mannequins/ — no other code
# changes needed. The PNG that backs 'studio' should be a real, front-facing,
# full-body model/mannequin photo on a plain background.
MANNEQUINS = [
    {'key': 'studio', 'label': 'Studio', 'tone': '#8a8d8f'},
]
MANNEQUIN_KEYS = {m['key'] for m in MANNEQUINS}
DEFAULT_MANNEQUIN = MANNEQUINS[0]['key']

_MANNEQUIN_STATIC = 'store/tryon/mannequins/mannequin_{key}.png'


def get_mannequin(key):
    """Return the registry entry for a key, or None if unknown."""
    for m in MANNEQUINS:
        if m['key'] == key:
            return m
    return None


def _read_mannequin_bytes(key):
    """Load a mannequin base image from staticfiles (dev) or STATIC_ROOT."""
    rel = _MANNEQUIN_STATIC.format(key=key)
    path = finders.find(rel)
    if not path:
        candidate = os.path.join(getattr(settings, 'STATIC_ROOT', '') or '', rel)
        path = candidate if os.path.exists(candidate) else None
    if not path:
        raise TryOnError(f'Mannequin asset not found for "{key}".')
    with open(path, 'rb') as fh:
        return fh.read()


def get_or_create_mannequin_tryon(product, mannequin_key=None, regenerate=False):
    """Return a cached MannequinTryOn for (product, mannequin), generating once.

    Idempotent: after the first successful run the stored result_image is
    reused for every caller. Pass regenerate=True to force a fresh render
    (e.g. after the product photo or the mannequin asset changes).
    """
    from .models import MannequinTryOn  # local import avoids any import cycle

    key = mannequin_key or DEFAULT_MANNEQUIN
    if key not in MANNEQUIN_KEYS:
        raise TryOnError(f'Unknown mannequin "{key}".')

    backend = get_backend()
    backend_name = getattr(backend, 'name', '')

    row, _ = MannequinTryOn.objects.get_or_create(product=product, mannequin=key)
    # Serve the cache only when it's fresh — i.e. it was made by the engine that
    # is configured right now. Switching TRYON_BACKEND (e.g. mock → lightx) thus
    # auto-regenerates. Swapping the mannequin photo itself isn't detectable
    # here, so use `clear_tryon_cache` / admin "Regenerate" / ?refresh=1 for that.
    if (row.status == 'done' and row.result_image
            and not regenerate and row.backend == backend_name):
        return row

    if not product.image:
        row.status = 'failed'
        row.error = 'Product has no base image to try on.'
        row.save(update_fields=['status', 'error', 'updated_at'])
        return row

    row.backend = backend_name
    try:
        mannequin_bytes = _read_mannequin_bytes(key)
        with product.image.open('rb') as fh:
            garment_bytes = fh.read()
        result_bytes = backend.run(mannequin_bytes, garment_bytes)
        row.result_image.save(
            f'mannequin_{product.pk}_{key}.jpg',
            ContentFile(result_bytes),
            save=False,
        )
        row.status = 'done'
        row.error = ''
        row.save(update_fields=['result_image', 'status', 'backend', 'error', 'updated_at'])
    except Exception as exc:
        logger.warning('Mannequin try-on failed (product=%s, m=%s): %s', product.pk, key, exc)
        row.status = 'failed'
        row.error = str(exc)
        row.save(update_fields=['status', 'backend', 'error', 'updated_at'])
    return row
