from django.urls import path
from .views import (
    ConversionAnalyticsView,
    ExecutivePerformanceView,
    LeadActivityView,
    LeadSourceAnalyticsView,
    ReportSummaryView,
)

urlpatterns = [
    path('lead-summary/', ReportSummaryView.as_view(), name='report-lead-summary'),
    path('conversion/', ConversionAnalyticsView.as_view(), name='report-conversion'),
    path('executive-performance/', ExecutivePerformanceView.as_view(), name='report-executive-performance'),
    path('lead-sources/', LeadSourceAnalyticsView.as_view(), name='report-lead-sources'),
    path('activities/', LeadActivityView.as_view(), name='report-activities'),
]