from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.generics import CreateAPIView, ListAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from accounts.roles import user_has_role_group
from accounts.models import User
from notification.services import create_lead_assignment_notification
from .activity import log_activity
from .models import ActivityLog, Lead
from .permissions import LeadRolePermission
from .serializers import ActivityLogSerializer, ExecutiveLeadSerializer, LeadNoteCreateSerializer, LeadSerializer

class LeadListCreateView(ListCreateAPIView):
    queryset = Lead.objects.select_related('assigned_to')
    serializer_class = LeadSerializer
    permission_classes = [LeadRolePermission]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='status',
                type=str,
                enum=['new', 'in_progress', 'converted', 'lost'],
                description='Filter leads by status.',
                required=False,
            ),
        ],
    )
    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        if (
            request.query_params.get('status') is not None
            and response.data == []
        ):
            response.data = {
                'message': 'No leads found for this status.',
                'results': [],
            }
        return response

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            queryset = queryset.filter(assigned_to=self.request.user)

        status_value = self.request.query_params.get('status')
        if status_value is not None:
            valid_statuses = {
                choice[0] for choice in Lead.STATUS_CHOICES
            }
            if status_value not in valid_statuses:
                raise ValidationError({
                    'status': 'Enter a valid lead status.',
                })
            queryset = queryset.filter(status=status_value)
        return queryset

    def get_serializer_class(self):
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return ExecutiveLeadSerializer
        return super().get_serializer_class()

    @transaction.atomic
    def perform_create(self, serializer):
        lead = serializer.save()
        log_activity(self.request.user, f'Lead created (id={lead.pk})', lead)
        create_lead_assignment_notification(lead)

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
        previous_assigned_to_id = serializer.instance.assigned_to_id
        lead = serializer.save()
        log_activity(
            self.request.user,
            f'Lead updated (id={lead.pk}, fields={changed_fields})',
            lead,
        )
        if (
            lead.assigned_to_id is not None
            and lead.assigned_to_id != previous_assigned_to_id
        ):
            create_lead_assignment_notification(lead)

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

# class LeadEmailCreateView(CreateAPIView):
#     serializer_class = SentEmailSerializer
#     permission_classes = [LeadRolePermission]
#     allow_assigned_executive_email = True
#
#     def create(self, request, *args, **kwargs):
#         serializer = self.get_serializer(data=request.data)
#         serializer.is_valid(raise_exception=True)
#         queryset = Lead.objects.select_related('assigned_to')
#         if user_has_role_group(request.user, User.Role.SALES_EXECUTIVE):
#             queryset = queryset.filter(assigned_to=request.user)
#         lead = get_object_or_404(queryset, pk=self.kwargs['pk'])
#         self.check_object_permissions(request, lead)
#         to_email = serializer.validated_data.get('to_email') or lead.email
#         email_record = serializer.save(
#             lead=lead, user=request.user, to_email=to_email,
#             status=SentEmail.Status.PENDING,
#         )
#         try:
#             sent_count = send_mail(
#                 subject=email_record.subject,
#                 message=email_record.body,
#                 from_email=None,
#                 recipient_list=[email_record.to_email],
#                 fail_silently=False,
#             )
#             if sent_count != 1:
#                 raise SMTPException('SMTP backend accepted no recipients.')
#         except (SMTPException, OSError, BadHeaderError) as exc:
#             email_record.status = SentEmail.Status.FAILED
#             email_record.error = str(exc)
#             email_record.save(update_fields=['status', 'error'])
#             log_activity(
#                 request.user,
#                 f'Lead email failed (lead_id={lead.pk}, email_id={email_record.pk})',
#                 lead,
#             )
#             return Response(
#                 {'detail': 'Email could not be sent.', 'email_id': email_record.pk},
#                 status=status.HTTP_502_BAD_GATEWAY,
#             )
#         email_record.status = SentEmail.Status.SENT
#         email_record.sent_at = timezone.now()
#         email_record.save(update_fields=['status', 'sent_at'])
#         log_activity(
#             request.user,
#             f'Lead email sent (lead_id={lead.pk}, email_id={email_record.pk})',
#             lead,
#         )
#         serializer = self.get_serializer(email_record)
#         return Response(serializer.data, status=status.HTTP_201_CREATED)

class ActivityLogListView(ListAPIView):
    queryset = ActivityLog.objects.select_related('user', 'lead').order_by('-timestamp')
    serializer_class = ActivityLogSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return queryset.filter(lead__assigned_to=self.request.user)
        return queryset
