from django.contrib.auth import get_user_model
from rest_framework import serializers
from accounts.roles import user_has_role_group
from .models import ActivityLog, Lead, LeadNote

User = get_user_model()
class LeadSerializer(serializers.ModelSerializer):
    assigned_to = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False,)

    class Meta:
        model = Lead
        fields = ['id', 'name', 'email', 'phone', 'company', 'source', 'status', 'assigned_to', 'created_by', 'created_at', 'updated_at']
        read_only_fields = ('id', 'created_by', 'created_at', 'updated_at')

    def validate_email(self, value):
        email = value.strip().lower()
        queryset = Lead.objects.filter(email__iexact=email)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError(
                "Lead with this email already exists."
            )
        return email

    def validate_assigned_to(self, user):
        request = self.context.get('request')
        if (
            user is not None
            and request is not None
            and user_has_role_group(request.user, User.Role.SALES_MANAGER)
            and (
                user.role != User.Role.SALES_EXECUTIVE
                or not user.is_active
            )
        ):
            raise serializers.ValidationError(
                'Sales managers can assign leads only to active sales executives.'
            )
        return user

class ExecutiveLeadSerializer(LeadSerializer):
    assigned_to = serializers.PrimaryKeyRelatedField(read_only=True)

    def to_internal_value(self, data):
        if 'assigned_to' in data:
            raise serializers.ValidationError({
                'assigned_to': 'This field is read-only for sales executives.',
            })
        return super().to_internal_value(data)

class LeadNoteCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeadNote
        fields = ('id', 'lead', 'user', 'note', 'created_at')
        read_only_fields = ('id', 'lead', 'user', 'created_at')

class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = ('id', 'user', 'action', 'lead', 'timestamp')
        read_only_fields = fields

class LeadImportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lead
        fields = ['name', 'email', 'phone', 'company', 'source', 'status', 'assigned_to']

    def validate_email(self, value):
        email = value.strip().lower()

        if Lead.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "Lead with this email already exists."
            )
        return email

    def validate_assigned_to(self, user):
        if user is None:
            return user

        if user.role != User.Role.SALES_EXECUTIVE:
            raise serializers.ValidationError(
                'Assigned user must be a sales executive.'
            )

        request = self.context.get('request')
        if request is None:
            raise serializers.ValidationError(
                'Request context is required to validate assignment permission.'
            )

        importer = request.user
        if importer.is_superuser or importer.role == User.Role.ADMIN:
            return user

        if importer.role == User.Role.SALES_MANAGER:
            if not user.is_active:
                raise serializers.ValidationError(
                    'Sales managers can assign leads only to active sales executives.'
                )
            return user

        raise serializers.ValidationError(
            'You do not have permission to assign leads.'
        )

class LeadFileUploadSerializer(serializers.Serializer):
    file = serializers.FileField()

    def validate_file(self, value):
        if not value.name.lower().endswith('.csv'):
            raise serializers.ValidationError(
                "Only CSV files are allowed for lead import."
            )

        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "File size exceeds the maximum limit of 5MB."
            )

        return value