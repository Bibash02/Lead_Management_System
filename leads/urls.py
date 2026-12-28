from django.urls import path

from .views import LeadDetailView, LeadListCreateView, LeadNoteCreateView

urlpatterns = [
    path('', LeadListCreateView.as_view(), name='lead-list'),
    path('<int:pk>/', LeadDetailView.as_view(), name='lead-detail'),
    path('<int:pk>/notes/', LeadNoteCreateView.as_view(), name='lead-note-create'),
]