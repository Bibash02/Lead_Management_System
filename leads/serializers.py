from django.contrib.auth import get_user_model
from rest_framework import serializers
from accounts.roles import user_has_role_group
from .models import ActivityLog, Lead, LeadNote

User = get_user_model()
class LeadSerializer(serializers.ModelSerializer):
    assigned_to = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False,)

    class Meta:
        model = Lead
        fields = ['id', 'name', 'email', 'phone', 'company', 'source', 'status', 'assigned_to', 'created_at', 'updated_at']
        read_only_fields = ('id', 'created_at', 'updated_at')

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

# class SentEmailSerializer(serializers.ModelSerializer):
#     to_email = serializers.EmailField(required=False)
#
#     class Meta:
#         model = SentEmail
#         fields = ['id', 'lead', 'user', 'to_email', 'subject', 'body', 'status', 'error', 'sent_at', 'created_at']
#         read_only_fields = ['id', 'lead', 'user', 'status', 'error', 'sent_at', 'created_at']

class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = ('id', 'user', 'action', 'lead', 'timestamp')
        read_only_fields = fields
