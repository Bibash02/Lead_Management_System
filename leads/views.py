from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.generics import CreateAPIView, GenericAPIView, ListAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from accounts.roles import user_has_role_group
from accounts.models import User
from notification.services import create_lead_assignment_notification
from .activity import log_activity
from .models import ActivityLog, Lead
from .permissions import *
from .serializers import *
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
import csv
import io
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import status
from django.http import HttpResponse
from .utils import send_lead_assignment_email

class LeadListCreateView(ListCreateAPIView):
    queryset = Lead.objects.select_related('assigned_to')
    serializer_class = LeadSerializer
    permission_classes = [LeadRolePermission]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='status',
                type=str,
                enum=Lead.Status.values,
                description='Filter leads by status.',
                required=False,
            ),
        ],
    )
    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        if (
            request.query_params.get('status') is not None
            and (
                response.data.get('results', []) == []
                if isinstance(response.data, dict)
                else response.data == []
            )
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
            valid_statuses = set(Lead.Status.values)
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
        lead = serializer.save(created_by=self.request.user)
        log_activity(self.request.user, f'Lead created (id={lead.pk})', lead)
        create_lead_assignment_notification(lead)

        if lead.assigned_to:
            transaction.on_commit(lambda: send_lead_assignment_email(lead))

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

class ActivityLogListView(ListAPIView):
    queryset = ActivityLog.objects.select_related('user', 'lead').order_by('-timestamp')
    serializer_class = ActivityLogSerializer
    permission_classes = [LeadRolePermission]

    def get_queryset(self):
        queryset = super().get_queryset()
        if user_has_role_group(self.request.user, User.Role.SALES_EXECUTIVE):
            return queryset.filter(lead__assigned_to=self.request.user)
        return queryset

class LeadImportAPIView(GenericAPIView):
    serializer_class = LeadFileUploadSerializer
    permission_classes = [IsLeadImportRole]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, *args, **kwargs):

        file_serializer = self.get_serializer(
            data=request.data
        )

        file_serializer.is_valid(raise_exception=True)

        uploaded_file = file_serializer.validated_data['file']

        try:
            decoded_file = uploaded_file.read().decode('utf-8-sig')
        except UnicodeDecodeError:
            return Response(
                {"error": "Invalid CSV encoding. Use UTF-8."},
                status=status.HTTP_400_BAD_REQUEST
            )

        csv_file = io.StringIO(decoded_file)

        try:
            reader = csv.DictReader(csv_file, strict=True)

            required_columns = {'name', 'email'}
            allowed_columns = {
                'name',
                'email',
                'phone',
                'company',
                'source',
                'status',
                'assigned_to',
            }

            if not reader.fieldnames:
                return Response(
                    {"error": "CSV file is empty."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            fieldnames = [
                name.strip() if name else name
                for name in reader.fieldnames
            ]
            reader.fieldnames = fieldnames

            if len(fieldnames) != len(set(fieldnames)):
                return Response(
                    {"error": "CSV contains duplicate column headers."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            missing_columns = required_columns - set(fieldnames)
            if missing_columns:
                return Response(
                    {
                        "error": "CSV is missing required columns.",
                        "missing_columns": sorted(missing_columns),
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            unexpected_columns = set(fieldnames) - allowed_columns
            if unexpected_columns:
                return Response(
                    {
                        "error": "CSV contains unexpected columns.",
                        "unexpected_columns": sorted(unexpected_columns),
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            total = 0
            imported = 0
            skipped = 0
            failed = 0
            errors = []
            seen_emails = set()
            prepared_leads = []

            for row_number, row in enumerate(reader, start=2):

                if not any(
                    value and str(value).strip()
                    for value in row.values()
                ):
                    continue

                total += 1

                if None in row:
                    failed += 1
                    errors.append({
                        "row": row_number,
                        "error": "Malformed CSV row: too many fields.",
                    })
                    continue

                lead_data = {
                    'name': row.get('name', ''),
                    'email': row.get('email', ''),
                    'phone': row.get('phone') or None,
                    'company': row.get('company') or None,
                    'source': row.get('source') or None,
                    'status': row.get('status') or Lead.Status.NEW,
                    'assigned_to': row.get('assigned_to') or None,
                }

                email = str(
                    lead_data['email'] or ''
                ).strip().lower()

                if email in seen_emails:
                    skipped += 1
                    errors.append({
                        "row": row_number,
                        "error": "Duplicate email in CSV file."
                    })
                    continue

                serializer = LeadImportSerializer(
                    data=lead_data,
                    context={'request': request},
                )

                if not serializer.is_valid():

                    if (
                        'email' in serializer.errors
                        and Lead.objects.filter(
                            email__iexact=email
                        ).exists()
                    ):
                        skipped += 1
                    else:
                        failed += 1

                    errors.append({
                        "row": row_number,
                        "errors": serializer.errors
                    })
                    continue

                prepared_leads.append(lead_data)
                seen_emails.add(email)

        except csv.Error:
            return Response(
                {"error": "Malformed CSV file."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if failed:
            return Response(
                {
                    "message": "Lead import was not performed because the CSV contains invalid rows.",
                    "total": total,
                    "imported": 0,
                    "skipped": skipped,
                    "failed": failed,
                    "errors": errors,
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                for lead_data in prepared_leads:
                    serializer = LeadImportSerializer(
                        data=lead_data,
                        context={'request': request},
                    )
                    serializer.is_valid(raise_exception=True)
                    serializer.save(created_by=request.user)
                    imported += 1
        except (IntegrityError, ValidationError):
            return Response(
                {
                    "message": "Lead import was rolled back because a database conflict occurred.",
                    "total": total,
                    "imported": 0,
                    "skipped": skipped,
                    "failed": total - skipped,
                    "errors": [{
                        "error": "A database conflict occurred during import.",
                    }],
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "message": "Lead import completed.",
                "total": total,
                "imported": imported,
                "skipped": skipped,
                "failed": failed,
                "errors": errors
            },
            status=status.HTTP_200_OK
        )

class LeadExportAPIView(GenericAPIView):
    permission_classes = [IsLeadExportRole]
    queryset = Lead.objects.all()

    def get(self, request, *args, **kwargs):
        leads = self.get_queryset().order_by('-created_at')
        lead_status = request.query_params.get('status')

        if lead_status:
            if lead_status not in Lead.Status.values:
                return Response({
                    'error': 'Invalid status filter.'
                }, status = status.HTTP_400_BAD_REQUEST)
            leads = leads.filter(status=lead_status)

        response = HttpResponse(
            content_type = 'text/csv; charset=utf-8'
        )
        response['Content-Disposition'] = 'attachment; filename="leads_export.csv" '
        response.write('\ufeff')
        writer = csv.writer(response)
        writer.writerow([
            'name', 'email', 'phone', 'company', 'source', 'status', 'assigned_to'
        ])

        def safe_csv(value):
            text = str(value) if value is not None else ''

            if text.lstrip().startswith(('=', '+', '-', '@', '\t', '\n', '\r')):
                return "'" + text
            return text

        for lead in leads:
            writer.writerow([
                safe_csv(lead.name),
                safe_csv(lead.email),
                safe_csv(lead.phone),
                safe_csv(lead.company),
                safe_csv(lead.source),
                lead.status,
                lead.assigned_to_id or '',
            ])
        return response