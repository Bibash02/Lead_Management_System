from django.db import models
from django.conf import settings
from leads.models import Lead

class Notification(models.Model):
    class NotificationType(models.TextChoices):
        LEAD_ASSIGNED = 'lead_assigned', 'Lead Assigned'

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications',)
    lead = models.ForeignKey(Lead, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications',)
    notification_type = models.CharField(max_length=32, choices=NotificationType.choices, default=NotificationType.LEAD_ASSIGNED,)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'{self.recipient} - {self.notification_type}'
