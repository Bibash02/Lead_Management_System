from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework.generics import CreateAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from .models import Lead
from .permissions import LeadRolePermission
from .serializers import ExecutiveLeadSerializer, LeadNoteCreateSerializer, LeadSerializer

User = get_user_model()

class LeadListCreateView(ListCreateAPIView):
    queryset = Lead.objects.select_related('assigned_to')
    serializer_class = LeadSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request.user, 'role', None) == User.Role.SALES_EXECUTIVE:
            return queryset.filter(assigned_to=self.request.user)
        return queryset

    def get_serializer_class(self):
        if getattr(self.request.user, 'role', None) == User.Role.SALES_EXECUTIVE:
            return ExecutiveLeadSerializer
        return super().get_serializer_class()

class LeadDetailView(RetrieveUpdateDestroyAPIView):
    queryset = Lead.objects.select_related('assigned_to')
    serializer_class = LeadSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request.user, 'role', None) == User.Role.SALES_EXECUTIVE:
            return queryset.filter(assigned_to=self.request.user)
        return queryset

    def get_serializer_class(self):
        if getattr(self.request.user, 'role', None) == User.Role.SALES_EXECUTIVE:
            return ExecutiveLeadSerializer
        return super().get_serializer_class()

class LeadNoteCreateView(CreateAPIView):
    serializer_class = LeadNoteCreateSerializer
    permission_classes = [LeadRolePermission]
    allow_assigned_executive_note = True

    def perform_create(self, serializer):
        queryset = Lead.objects.select_related('assigned_to')
        if getattr(self.request.user, 'role', None) == User.Role.SALES_EXECUTIVE:
            queryset = queryset.filter(assigned_to=self.request.user)
        lead = get_object_or_404(queryset, pk=self.kwargs['pk'])
        self.check_object_permissions(self.request, lead)
        serializer.save(lead=lead, user=self.request.user)
