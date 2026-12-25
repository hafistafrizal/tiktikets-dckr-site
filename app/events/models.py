from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Event(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="events"
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=200)
    event_date = models.DateTimeField()
    price = models.DecimalField(
        max_digits=12, decimal_places=0, validators=[MinValueValidator(0)]
    )
    capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)], help_text="Total tiket yang disediakan"
    )
    quota = models.PositiveIntegerField(
        default=0, editable=False, help_text="Sisa tiket (diatur otomatis)"
    )
    poster = models.ImageField(upload_to="posters/", blank=True)
    poster_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event_date"]

    @property
    def poster_src(self):
        if self.poster:
            return self.poster.url
        return self.poster_url or ""

    def clean(self):
        # Kapasitas tidak boleh lebih kecil dari tiket yang sudah terpesan
        if self.pk and self.capacity is not None:
            old = (
                Event.objects.filter(pk=self.pk)
                .values_list("capacity", flat=True)
                .first()
            )
            if old is not None and self.capacity < old - self.quota:
                raise ValidationError(
                    {"capacity": "Kapasitas lebih kecil dari jumlah tiket yang sudah dipesan."}
                )

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title) or "event"
            slug, n = base, 2
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{n}"
                n += 1
            self.slug = slug

        if self.pk is None:
            self.quota = self.capacity
        else:
            old = (
                Event.objects.filter(pk=self.pk)
                .values_list("capacity", flat=True)
                .first()
            )
            if old is not None and old != self.capacity:
                self.quota += self.capacity - old
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title