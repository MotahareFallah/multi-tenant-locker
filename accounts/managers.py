from django.contrib.auth.base_user import BaseUserManager
from django.core.exceptions import ValidationError

from .phone import normalize_phone_number


class UserManager(BaseUserManager):
    use_in_migrations = True

    def get_by_natural_key(self, username):
        # People type a number as they know it (09123456789); the database keeps
        # E.164. An invalid number cannot belong to anyone.
        try:
            username = normalize_phone_number(username)
        except ValidationError:
            raise self.model.DoesNotExist from None
        return super().get_by_natural_key(username)

    def _create_user(self, phone_number, password, **extra_fields):
        if not phone_number:
            raise ValueError("The phone number must be set.")
        user = self.model(
            phone_number=normalize_phone_number(phone_number), **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, phone_number, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(phone_number, password, **extra_fields)

    def create_superuser(self, phone_number, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not password:
            raise ValueError("Superuser must have a password.")
        if extra_fields["is_staff"] is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields["is_superuser"] is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(phone_number, password, **extra_fields)
