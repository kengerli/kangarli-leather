from django.db import migrations
from django.utils.text import slugify


# In-house masters that already exist — matched by exact name and refreshed
# with the unified luxury copy. display_order tells the atelier story as a
# journey: material -> cut -> build -> art -> finish -> exotic mastery.
MASTERS_UPDATE = {
    "Samir Ismayilov": {
        "title": "Quiet Luxury, Precisely Drawn",
        "description": (
            "Samir pursues a single conviction: that true luxury reveals itself through "
            "restraint. Working in ethically sourced Italian leather, he removes every "
            "unnecessary seam and fitting until only the essential line remains. What he "
            "leaves behind is feather-light, quietly elegant, and shaped with near-total "
            "respect for the hide — nothing excessive, nothing wasted."
        ),
        "display_order": 10,
    },
    "Ali Mammadov": {
        "title": "Forged to Outlast Generations",
        "description": (
            "From his workshop within the ancient walls of Icherisheher, Ali builds for "
            "permanence rather than fashion. He works exclusively in heavy English bridle "
            "leather and solid brass, joined by hardware meant to be inherited rather than "
            "replaced. His bags and belts carry the quiet confidence of objects made to "
            "endure a lifetime — and the one that follows."
        ),
        "display_order": 30,
    },
    "Leyla Aliyeva": {
        "title": "Where Leather Becomes Art",
        "description": (
            "In Sheki, a city of artisans, Leyla treats bare leather as a canvas awaiting "
            "its story. Through patient hand-tooling and custom dyeing, she carves botanical "
            "and geometric motifs drawn from the region's heritage. Each piece leaves her "
            "hands as a singular work — bespoke, deliberate, and impossible to repeat."
        ),
        "display_order": 40,
    },
    "Ibrahim Ibrahimli": {
        "title": "The Jeweller of Exotic Skins",
        "description": (
            "Ibrahim devotes himself to the rarest materials — genuine crocodile and "
            "alligator, which he reads like fine stone. Each hide is hand-cut with a "
            "jeweller's patience, so that every scale falls into deliberate, flawless "
            "symmetry. What he creates is not merely leather, but exotic skin composed with "
            "the precision of haute joaillerie."
        ),
        "display_order": 60,
    },
}

# Two new masters introduced with the brief (cutter; finisher/hardware).
NEW_MASTERS = [
    {
        "name": "Rashad Safarov",
        "region": "Baku Atelier",
        "title": "The Discipline of the Cut",
        "description": (
            "Rashad is a cutter before all else — the hand that decides where a silhouette "
            "begins and ends. He shapes the softest calfskin and suede into timeless forms, "
            "trusting proportion far above ornament. Under his blade a flat pattern becomes "
            "form, and the finished piece falls as though it had always belonged to the one "
            "who wears it."
        ),
        "display_order": 20,
    },
    {
        "name": "Elnur Qasimov",
        "region": "Lahij Workshop",
        "title": "The Final Hand",
        "description": (
            "Elnur was raised in Lahij, the mountain village whose coppersmiths have shaped "
            "metal by hand for centuries. That inheritance lives in his smallest details: "
            "every stitch pulled by hand, every buckle and clasp forged in-house, every cut "
            "edge painted and burnished until it vanishes. It is the work the eye never "
            "notices — and the precise reason a finished piece feels complete in the hand."
        ),
        "display_order": 50,
    },
]

# External partner brands shown under 'Curated Partners'.
PARTNERS_UPDATE = {
    "Hettabretz": {
        "title": "A Curated Italian Maison",
        "region": "Italy, Emilia Romagna",
        "description": (
            "Some houses we do not train — we simply honour. Founded in Bologna in 1960 and "
            "now in its third generation, Hettabretz has dressed royalty, aristocracy and "
            "the world's most exacting designer houses in entirely hand-made exotic leather. "
            "We present them not as a supplier, but as a Curated Partner — a rare Italian "
            "maison whose standards mirror our own, sharing these pages alongside the masters "
            "of Kangarli Leather."
        ),
        "is_partner": True,
        "display_order": 100,
    },
}


def _unique_slug(Artisan, name, taken):
    base = slugify(name) or "artisan"
    slug = base
    n = 2
    while slug in taken or Artisan.objects.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    taken.add(slug)
    return slug


def seed(apps, schema_editor):
    Artisan = apps.get_model('store', 'Artisan')
    taken = set()

    # Refresh existing in-house masters (matched by exact name).
    for name, data in MASTERS_UPDATE.items():
        obj = Artisan.objects.filter(name=name).first()
        if obj:
            obj.title = data["title"]
            obj.description = data["description"]
            obj.display_order = data["display_order"]
            obj.is_partner = False
            obj.save()

    # Refresh curated partners (tolerant of spelling/casing, e.g. "HettaBretz").
    for name, data in PARTNERS_UPDATE.items():
        obj = (Artisan.objects.filter(name__iexact=name).first()
               or Artisan.objects.filter(name__icontains=name).first())
        if obj:
            obj.title = data["title"]
            obj.region = data["region"]
            obj.description = data["description"]
            obj.is_partner = data["is_partner"]
            obj.display_order = data["display_order"]
            obj.save()

    # Create the two new masters (idempotent on name).
    for data in NEW_MASTERS:
        obj, created = Artisan.objects.get_or_create(
            name=data["name"],
            defaults={
                "region": data["region"],
                "title": data["title"],
                "description": data["description"],
                "display_order": data["display_order"],
                "is_partner": False,
            },
        )
        if not created:
            obj.region = data["region"]
            obj.title = data["title"]
            obj.description = data["description"]
            obj.display_order = data["display_order"]
            obj.save()

    # Backfill a unique slug for every artisan that still lacks one
    # (the historical model does not run the model's custom save()).
    for obj in Artisan.objects.all().order_by('display_order', 'name'):
        if obj.slug:
            taken.add(obj.slug)
        else:
            obj.slug = _unique_slug(Artisan, obj.name, taken)
            obj.save()


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0015_artisan_storytelling_fields'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
