from django.contrib.auth import get_user_model
from rest_framework.permissions import SAFE_METHODS, BasePermission

User = get_user_model()

class LeadRolePermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated:
            return False

        if user.is_superuser or user.role in (
            User.Role.ADMIN,
            User.Role.SALES_MANAGER,
        ):
            return True

        if user.role == User.Role.SALES_EXECUTIVE:
            return (
                request.method in SAFE_METHODS
                or request.method in ('PUT', 'PATCH')
                or (
                    request.method == 'POST'
                    and getattr(view, 'allow_assigned_executive_note', False)
                )
            )

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_superuser or user.role in (
            User.Role.ADMIN,
            User.Role.SALES_MANAGER,
        ):
            return True

        return (
            user.role == User.Role.SALES_EXECUTIVE
            and obj.assigned_to_id == user.pk
        )
