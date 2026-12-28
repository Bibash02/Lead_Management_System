from rest_framework.permissions import BasePermission

from .models import User
from .roles import user_has_role_group

class IsSystemAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and (
            user.is_superuser or user_has_role_group(user, User.Role.ADMIN)
        )
