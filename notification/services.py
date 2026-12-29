from .models import Notification

def create_lead_assignment_notification(lead):
    if lead.assigned_to_id is None:
        return None

    return Notification.objects.create(
        recipient=lead.assigned_to,
        lead=lead,
        notification_type=Notification.NotificationType.LEAD_ASSIGNED,
        message=f'Lead "{lead.name}" has been assigned to you.',
    )
