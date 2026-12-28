from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .forms import EmailAdminAuthenticationForm
from .models import User


admin.site.login_form = EmailAdminAuthenticationForm


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        ('Lead Management', {'fields': ('role', 'phone')}),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('username', 'email', 'password1', 'password2'),
            },
        ),
        ('Lead Management', {'fields': ('role', 'phone')}),
    )
    list_display = (*DjangoUserAdmin.list_display, 'role')
