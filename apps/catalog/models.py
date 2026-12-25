from django.db import models


class CarModel(models.Model):
    car_key = models.CharField(max_length=32, primary_key=True)
    brand = models.CharField(max_length=4)
    chassis = models.CharField(max_length=16)
    name = models.CharField(max_length=255)
    year_from = models.PositiveSmallIntegerField()
    year_to = models.PositiveSmallIntegerField()

    class Meta:
        db_table = "car_models"
        ordering = ["brand", "chassis"]

    def __str__(self):
        return f"{self.name} ({self.car_key})"


class Category(models.Model):
    category_key = models.CharField(max_length=32, primary_key=True)
    name = models.CharField(max_length=255)

    class Meta:
        db_table = "categories"

    def __str__(self):
        return self.name


class Feature(models.Model):
    feature_key = models.CharField(max_length=128, primary_key=True)
    category = models.ForeignKey(Category, models.PROTECT, db_column="category_key")
    name = models.CharField(max_length=255)
    description = models.TextField()
    implementation_type = models.CharField(max_length=16)
    price_min = models.PositiveIntegerField(null=True, blank=True)
    price_max = models.PositiveIntegerField(null=True, blank=True)
    complexity = models.CharField(max_length=8)
    source_url = models.URLField(max_length=2048)

    class Meta:
        db_table = "features"

    def __str__(self):
        return self.name


class CompatibilityRule(models.Model):
    rule_key = models.CharField(max_length=160, primary_key=True)
    car = models.ForeignKey(CarModel, models.PROTECT, db_column="car_key")
    feature = models.ForeignKey(Feature, models.PROTECT, db_column="feature_key")
    year_from = models.PositiveSmallIntegerField(null=True, blank=True)
    year_to = models.PositiveSmallIntegerField(null=True, blank=True)
    requirements_json = models.JSONField()
    outcome = models.CharField(max_length=20)
    source_url = models.URLField(max_length=2048)
    verification_status = models.CharField(max_length=16)
    retrofit_note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "compatibility"
        indexes = [models.Index(fields=["car", "feature"], name="compat_car_feature")]

    def __str__(self):
        return self.rule_key
