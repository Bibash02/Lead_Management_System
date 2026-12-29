from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.generics import CreateAPIView, ListAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from accounts.roles import user_has_role_group
from accounts.models import User
from .activity import log_activity
from .models import ActivityLog, Lead
from .permissions import LeadRolePermission
from .serializers import ActivityLogSerializer, ExecutiveLeadSerializer, LeadNoteCreateSerializer, LeadSerializer

class LeadListCreateView(ListCreateAPIView):
    queryset = Lead.objects.select_related('assigned_to')
    serializer_class = LeadSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return queryset.filter(assigned_to=self.request.user)
        return queryset

    def get_serializer_class(self):
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return ExecutiveLeadSerializer
        return super().get_serializer_class()

    @transaction.atomic
    def perform_create(self, serializer):
        lead = serializer.save()
        log_activity(self.request.user, f'Lead created (id={lead.pk})', lead)

class LeadDetailView(RetrieveUpdateDestroyAPIView):
    queryset = Lead.objects.select_related('assigned_to')
    serializer_class = LeadSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return queryset.filter(assigned_to=self.request.user)
        return queryset

    def get_serializer_class(self):
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return ExecutiveLeadSerializer
        return super().get_serializer_class()

    @transaction.atomic
    def perform_update(self, serializer):
        changed_fields = ','.join(sorted(serializer.validated_data))
        lead = serializer.save()
        log_activity(
            self.request.user,
            f'Lead updated (id={lead.pk}, fields={changed_fields})',
            lead,
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        lead_id = instance.pk
        lead_name = instance.name
        action_prefix = f'Lead deleted (id={lead_id}, name='
        action = action_prefix + lead_name[:200 - len(action_prefix) - 1] + ')'
        log_activity(
            self.request.user,
            action,
        )
        instance.delete()

class LeadNoteCreateView(CreateAPIView):
    serializer_class = LeadNoteCreateSerializer
    permission_classes = [LeadRolePermission]
    allow_assigned_executive_note = True

    @transaction.atomic
    def perform_create(self, serializer):
        queryset = Lead.objects.select_related('assigned_to')
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            queryset = queryset.filter(assigned_to=self.request.user)
        lead = get_object_or_404(queryset, pk=self.kwargs['pk'])
        self.check_object_permissions(self.request, lead)
        note = serializer.save(lead=lead, user=self.request.user)
        log_activity(
            self.request.user,
            f'Lead note created (lead_id={lead.pk}, note_id={note.pk})',
            lead,
        )

class ActivityLogListView(ListAPIView):
    queryset = ActivityLog.objects.select_related('user', 'lead').order_by('-timestamp')
    serializer_class = ActivityLogSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return queryset.filter(lead__assigned_to=self.request.user)
        return queryset
