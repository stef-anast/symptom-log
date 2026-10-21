from django.conf import settings
from django.core.validators import (
    MaxLengthValidator,
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models
from django.utils import timezone


class SymptomEntry(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="symptom_entries",
    )
    symptom_name = models.CharField(
        max_length=100,
        validators=[
            RegexValidator(
                regex=r"\S",
                message="Enter a symptom name containing more than whitespace.",
            ),
        ],
    )
    severity = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        help_text="1 (lowest) to 10 (highest).",
    )
    recorded_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(
        blank=True, max_length=2000, validators=[MaxLengthValidator(2000)]
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]
        indexes = [
            models.Index(
                fields=["owner", "-recorded_at", "-id"],
                name="entry_owner_recorded_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(severity__gte=1, severity__lte=10),
                name="entry_severity_1_to_10",
            ),
        ]

    def __str__(self):
        return f"{self.symptom_name} ({self.severity}/10)"
