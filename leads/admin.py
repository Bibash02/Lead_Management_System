from django.contrib import admin
from .models import Lead, LeadNote, ActivityLog, SentEmail

# Register your models here.
@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'email', 'phone', 'company', 'source', 'status', 'assigned_to', 'created_by', 'created_at', 'updated_at']
    search_fields = ['name', 'email', 'phone', 'company', 'source']
    list_filter = ['status', 'company', 'source', 'assigned_to', 'created_by', 'created_at']
    list_per_page = 10

@admin.register(LeadNote)
class LeadNoteAdmin(admin.ModelAdmin):
    list_display = ['id', 'lead', 'user', 'note', 'created_at']
    list_filter = ['user', 'created_at']
    search_fields = ['lead__name', 'user__username', 'note']
    list_per_page = 10

@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'action', 'lead', 'timestamp']
    list_filter = ['user', 'action', 'lead']
    search_fields = ['user__username', 'action', 'lead__name']
    list_per_page = 10

@admin.register(SentEmail)
class SentEmailAdmin(admin.ModelAdmin):
    list_display = ['id', 'lead', 'user', 'to_email', 'subject', 'body', 'status', 'error', 'sent_at', 'created_at']
    search_fields = ['lead__name', 'user__username', 'to_email', 'subject', 'body']
    list_filter = ['status', 'sent_at', 'created_at']
    list_per_page = 10
