from django.contrib.auth import get_user_model
from rest_framework.permissions import SAFE_METHODS, BasePermission
from accounts.roles import user_has_role_group

User = get_user_model()

class LeadRolePermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated:
            return False

        if user.is_superuser or user_has_role_group(user, User.Role.ADMIN):
            return True

        if user_has_role_group(user, User.Role.SALES_MANAGER):
            return True

        if user_has_role_group(user, User.Role.SALES_EXECUTIVE):
            return (
                request.method in SAFE_METHODS
                or request.method in ('PUT', 'PATCH')
                or (
                    request.method == 'POST'
                    and (
                        getattr(view, 'allow_assigned_executive_note', False)
                    )
                )
            )

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_superuser or user_has_role_group(user, User.Role.ADMIN):
            return True

        if user_has_role_group(user, User.Role.SALES_MANAGER):
            return True

        return (
            user_has_role_group(user, User.Role.SALES_EXECUTIVE)
            and obj.assigned_to_id == user.pk
        )

class IsLeadImportRole(BasePermission):
    message = "You do not have permission to import leads."

    def has_permission(self, request, view):
        user = request.user

        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True

        return user.role in [
            User.Role.ADMIN,
            User.Role.SALES_MANAGER,    
        ]

class IsLeadExportRole(BasePermission):
    message = "You do not have permission to export leads."

    def has_permission(self, request, view):
        user = request.user

        if not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        return user.role in [
            User.Role.ADMIN,
            User.Role.SALES_MANAGER,
        ]
