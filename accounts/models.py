from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models
from django.db.models.functions import Lower
from .validators import validate_phone

class UserManager(DjangoUserManager):
    def create_user(self, username, email=None, password=None, **extra_fields):
        if not email:
            raise ValueError('The email address must be set.')
        email = email.strip().lower()
        return super().create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        if not email:
            raise ValueError('The email address must be set.')
        extra_fields.setdefault('role', self.model.Role.ADMIN)
        email = email.strip().lower()
        return super().create_superuser(username, email, password, **extra_fields)

class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Admin'
        SALES_MANAGER = 'sales_manager', 'Sales Manager'
        SALES_EXECUTIVE = 'sales_executive', 'Sales Executive'

    email = models.EmailField('email address')
    role = models.CharField(max_length=32,choices=Role.choices,default=Role.SALES_EXECUTIVE,)
    phone = models.CharField(max_length=15, blank=True, validators=[validate_phone])
    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower('email'), name='accounts_user_email_ci_unique'),
        ]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)
