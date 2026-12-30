from django.db import models


class ErosionData(models.Model):
    # This creates a column for the Year (e.g., 2018, 2019)
    # unique=True ensures we don't accidentally add the same year twice!
    year = models.IntegerField(unique=True)

    # hectares = erosion-only loss (0 if accretion year). raw_delta_ha preserves the signed YoY water-area change.
    # Source: Sentinel-2 dry-season (Jan-Mar) NDWI median composite via GEE, see scratch/test_historical_erosion_gee.py for methodology.
    hectares = models.FloatField()

    # New fields for Sentinel-2 NDWI historical metrics
    water_area_ha = models.FloatField(default=0.0)
    raw_delta_ha = models.FloatField(default=0.0)

    # This just makes the data look readable in the admin panel later
    def __str__(self):
        return f"{self.year} - {self.hectares} ha (Water: {self.water_area_ha} ha, Delta: {self.raw_delta_ha} ha)"


class FloodReport(models.Model):
    follow_up = models.CharField(max_length=12, blank=True, default="", choices=[("assigned","Assigned"),("closed","Closed")])
    responsible_team = models.CharField(max_length=100, blank=True)
    action_note = models.CharField(max_length=500, blank=True)
    action_updated = models.DateTimeField(null=True, blank=True)
    receipt = models.UUIDField(unique=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    accuracy_m = models.FloatField(null=True)
    location_method = models.CharField(max_length=12)
    observed_at = models.DateTimeField(db_index=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    depth_cm = models.PositiveIntegerField()
    place = models.CharField(max_length=120)
    notes = models.CharField(max_length=500, blank=True)
    photo = models.BinaryField()
    fingerprint = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=12,
        default="pending",
        choices=[
            ("pending", "Pending"),
            ("verified", "Verified"),
            ("rejected", "Rejected"),
        ],
    )
    reviewer = models.ForeignKey("auth.User", null=True, on_delete=models.PROTECT)
    reviewed_at = models.DateTimeField(null=True)
    review_note = models.CharField(max_length=400, blank=True)
    gauge_level = models.FloatField(null=True)
    gauge_time = models.DateTimeField(null=True)

    def __str__(self):
        return f"{self.place} · {self.depth_cm} cm · {self.receipt}"


class FieldModel(models.Model):
    updated_at = models.DateTimeField(auto_now=True)
    state = models.CharField(max_length=180)
    metrics = models.JSONField(default=dict)
    parameters = models.JSONField(default=dict)

    def __str__(self):
        return self.state


class FeedState(models.Model):
    source = models.CharField(max_length=64, primary_key=True)
    next_run = models.DateTimeField()
    attempted = models.DateTimeField(null=True)
    last_good = models.DateTimeField(null=True)
    failures = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=120, blank=True)


class ForecastSnapshot(models.Model):
    source = models.CharField(max_length=64)
    captured = models.DateTimeField()
    payload = models.JSONField()

    class Meta:
        indexes = [models.Index(fields=['source', '-captured'])]
