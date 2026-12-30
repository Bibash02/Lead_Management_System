from django.db.models import Count, Q
from accounts.models import User
from leads.models import Lead, LeadNote

def get_lead_queryset(user):
    if (
        user.is_superuser
        or user.role in (User.Role.ADMIN, User.Role.SALES_MANAGER)
    ):
        return Lead.objects.all()
    if user.role == User.Role.SALES_EXECUTIVE:
        return Lead.objects.filter(assigned_to=user)
    return Lead.objects.none()

def get_activity_queryset(user):
    if user.is_superuser or user.role in (
        User.Role.ADMIN,
        User.Role.SALES_MANAGER,
    ):
        return LeadNote.objects.all()
    if user.role == User.Role.SALES_EXECUTIVE:
        return LeadNote.objects.filter(user=user)
    return LeadNote.objects.none()

def lead_summary(queryset):
    return queryset.aggregate(
        total_leads=Count('id'),
        new_leads=Count('id', filter=Q(status=Lead.Status.NEW)),
        in_progress=Count('id', filter=Q(status=Lead.Status.IN_PROGRESS)),
        converted=Count('id', filter=Q(status=Lead.Status.CONVERTED)),
        lost=Count('id', filter=Q(status=Lead.Status.LOST)),
    )

def conversion_analytics(queryset):
    summary = lead_summary(queryset)
    total = summary['total_leads']
    converted = summary['converted']
    return {
        'total_leads': total,
        'converted': converted,
        'conversion_rate': round((converted / total) * 100, 2) if total else 0.0,
    }

def executive_performance():
    return (
        User.objects.filter(role=User.Role.SALES_EXECUTIVE)
        .annotate(
            total_leads=Count('lead', distinct=True),
            converted=Count(
                'lead',
                filter=Q(lead__status=Lead.Status.CONVERTED),
                distinct=True,
            ),
        )
        .order_by('username')
    )

def source_analytics(queryset):
    return (
        queryset.values('source')
        .annotate(total_leads=Count('id'))
        .order_by('source')
    )

def activity_report(queryset):
    by_lead = (
        queryset.values('lead_id', 'lead__name')
        .annotate(total_activities=Count('id'))
        .order_by('lead__name')
    )
    by_user = (
        queryset.values('user_id', 'user__username')
        .annotate(total_activities=Count('id'))
        .order_by('user__username')
    )
    recent = queryset.select_related('lead', 'user').order_by('-created_at')[:50]
    return {
        'total_activities': queryset.count(),
        'activities_by_lead': list(by_lead),
        'activities_by_user': list(by_user),
        'recent_activities': [
            {
                'id': note.pk,
                'lead_id': note.lead_id,
                'lead_name': note.lead.name,
                'user_id': note.user_id,
                'username': note.user.username,
                'note': note.note,
                'created_at': note.created_at,
            }
            for note in recent
        ],
    }
