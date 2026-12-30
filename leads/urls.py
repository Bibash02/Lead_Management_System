from django.urls import path
from .views import *

urlpatterns = [
    path('', LeadListCreateView.as_view(), name='lead-list'),
    path('activity-logs/', ActivityLogListView.as_view(), name='activity-log-list'),
    path('<int:pk>/', LeadDetailView.as_view(), name='lead-detail'),
    path('<int:pk>/notes/', LeadNoteCreateView.as_view(), name='lead-note-create'),
    # path('<int:pk>/emails/', LeadEmailCreateView.as_view(), name='lead-email-create'),

    path('import/', LeadImportAPIView.as_view(), name='lead-import'),
    path('export/', LeadExportAPIView.as_view(), name='lead-export'),
]