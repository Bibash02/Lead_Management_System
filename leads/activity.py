from .models import ActivityLog

def log_activity(user, action, lead=None):
    ActivityLog.objects.create(user=user, action=action, lead=lead,)
