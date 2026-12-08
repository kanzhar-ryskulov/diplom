"""Пользовательская учётная запись EduPage."""
from django.contrib.auth.models import AbstractUser
from django.core.validators import FileExtensionValidator
from django.db import models
from .validators import AvatarValidator


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Администратор"
        TEACHER = "teacher", "Учитель"
        STUDENT = "student", "Ученик"

    role = models.CharField("роль", max_length=10, choices=Role.choices, default=Role.STUDENT)
    avatar = models.ImageField(
        "аватар",
        upload_to="avatars/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), AvatarValidator()],
    )

    def __str__(self):
        return self.get_full_name() or self.username


class LoginAttempt(models.Model):
    """Short-lived, pseudonymous counter used to throttle repeated login failures."""
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField()
    blocked_until = models.DateTimeField(blank=True, null=True)

    class Meta:
        indexes = [models.Index(fields=["window_started_at"], name="login_attempt_window_idx")]
