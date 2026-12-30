"""Anonymous write-only intake. Review and photo access go through Django admin."""

import hashlib
import io

import uuid
from datetime import datetime
from PIL import Image, ImageOps
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    throttle_classes,
)
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from .models import FloodReport


class ReportThrottle(AnonRateThrottle):
    rate = "20/hour"


def clean_photo(upload):
    if not upload or upload.size > 8 * 1024 * 1024:
        raise ValueError
    with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > 25000000 or getattr(
            image, "is_animated", False
        ):
            raise ValueError
        image.draft("RGB", (1600, 1600))
        image.thumbnail((1600, 1600))
        # Encode fresh pixels only, with no embedded EXIF coordinates or identifiers.
        rgb = ImageOps.exif_transpose(image).convert("RGB")
        rgb.info.clear()
        output = io.BytesIO()
        rgb.save(output, format="JPEG", quality=85)
        return output.getvalue()


@api_view(["POST"])
@authentication_classes([])
@parser_classes([MultiPartParser])
@throttle_classes([ReportThrottle])
def submit(request):
    data = request.data
    try:
        receipt = uuid.UUID(data.get("receipt", ""))
        observed = datetime.fromisoformat(data.get("observed_at", ""))
        if timezone.is_naive(observed) or observed > timezone.now():
            return Response(
                {"error": "Choose an observation time in the past."}, status=400
            )
        lat, lon = float(data["latitude"]), float(data["longitude"])
        if not (26.65 <= lat <= 27.4 and 93.65 <= lon <= 94.9):
            return Response(
                {"error": "Check the coordinates. This form covers the Majuli region."},
                status=400,
            )
        method = data["location_method"]
        accuracy = float(data["accuracy_m"]) if method == "gps" else None
        if method not in ("gps", "manual") or (
            accuracy is not None and not 0 < accuracy < 100000
        ):
            raise ValueError
        place = data["place"].strip()
        notes = data.get("notes", "").strip()
        depth = int(data["depth_cm"])
        if (
            not 0 <= depth <= 5000
            or not 1 <= len(place) <= 120
            or len(notes) > 500
            or data.get("consent") != "yes"
        ):
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return Response(
            {"error": "Check location, time, depth, site and consent."}, status=400
        )
    try:
        photo = clean_photo(request.FILES.get("photo"))
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        return Response(
            {
                "error": "Use one valid JPG, PNG or WebP photo up to 8 MB and 25 megapixels."
            },
            status=400,
        )
    fingerprint = hashlib.sha256(photo).hexdigest()
    try:
        FloodReport.objects.get_or_create(
            receipt=receipt,
            latitude=lat,
            longitude=lon,
            accuracy_m=accuracy,
            location_method=method,
            observed_at=observed,
            place=place,
            notes=notes,
            depth_cm=depth,
            photo=photo,
            fingerprint=fingerprint,
        )
    except IntegrityError:
        if not FloodReport.objects.filter(
            receipt=receipt, fingerprint=fingerprint
        ).exists():
            return Response(
                {
                    "error": "Duplicate photo or submission. Use a new observation photo."
                },
                status=409,
            )
    return Response({"receipt": str(receipt)}, status=201)
