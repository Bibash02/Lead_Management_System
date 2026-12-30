from rest_framework.permissions import BasePermission
from accounts.models import User

ALL_REPORT_ROLES = (
    User.Role.ADMIN,
    User.Role.SALES_MANAGER,
    User.Role.SALES_EXECUTIVE,
)
MANAGEMENT_REPORT_ROLES = (
    User.Role.ADMIN,
    User.Role.SALES_MANAGER,
)

class IsReportRole(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        return user.role in self.allowed_roles

class LeadSummaryReportPermission(IsReportRole):
    allowed_roles = ALL_REPORT_ROLES

class ConversionReportPermission(IsReportRole):
    allowed_roles = ALL_REPORT_ROLES

class LeadActivityReportPermission(IsReportRole):
    allowed_roles = ALL_REPORT_ROLES

class ExecutivePerformanceReportPermission(IsReportRole):
    allowed_roles = MANAGEMENT_REPORT_ROLES

class LeadSourceReportPermission(IsReportRole):
    allowed_roles = MANAGEMENT_REPORT_ROLES