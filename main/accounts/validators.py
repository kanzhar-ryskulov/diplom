"""Validation for user supplied avatar files."""
from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible
from PIL import Image, UnidentifiedImageError


@deconstructible
class AvatarValidator:
    def __init__(self, max_bytes=5 * 1024 * 1024, max_dimension=4096):
        self.max_bytes = max_bytes
        self.max_dimension = max_dimension

    def __call__(self, uploaded_file):
        if uploaded_file.size > self.max_bytes:
            raise ValidationError("Размер аватара не должен превышать 5 МБ.")

        try:
            uploaded_file.seek(0)
            image = Image.open(uploaded_file)
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError("Используйте изображение JPG, PNG или WebP.")
            if image.width > self.max_dimension or image.height > self.max_dimension:
                raise ValidationError("Размер изображения не должен превышать 4096 × 4096 пикселей.")
            image.verify()
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            raise ValidationError("Файл не является корректным изображением.") from error
        finally:
            uploaded_file.seek(0)

    def __eq__(self, other):
        return isinstance(other, AvatarValidator) and (
            self.max_bytes, self.max_dimension
        ) == (other.max_bytes, other.max_dimension)
