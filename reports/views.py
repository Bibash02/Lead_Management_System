from rest_framework.views import APIView
from rest_framework.response import Response
from .permissions import *
from .reporting import activity_report,conversion_analytics,executive_performance,get_activity_queryset,get_lead_queryset,lead_summary,source_analytics
from .serializers import ReportSummarySerializer

class ReportSummaryView(APIView):
    serializer_class = ReportSummarySerializer
    permission_classes = [LeadSummaryReportPermission]

    def get(self, request, *args, **kwargs):
        report = lead_summary(get_lead_queryset(request.user))
        report['conversion_rate'] = (
            round((report['converted'] / report['total_leads']) * 100, 2)
            if report['total_leads']
            else 0.0
        )
        return Response(report)

class ConversionAnalyticsView(APIView):
    permission_classes = [ConversionReportPermission]

    def get(self, request, *args, **kwargs):
        report = conversion_analytics(get_lead_queryset(request.user))
        return Response(report)

class ExecutivePerformanceView(APIView):
    permission_classes = [ExecutivePerformanceReportPermission]

    def get(self, request, *args, **kwargs):
        rows = []
        for executive in executive_performance():
            total = executive.total_leads
            rows.append({
                'executive_id': executive.pk,
                'username': executive.username,
                'total_leads': total,
                'converted': executive.converted,
                'conversion_rate': round((executive.converted / total) * 100, 2) if total else 0.0,
            })
        return Response({'executives': rows})

class LeadSourceAnalyticsView(APIView):
    permission_classes = [LeadSourceReportPermission]

    def get(self, request, *args, **kwargs):
        rows = [{
            'source': row['source'] or 'Unspecified',
            'total_leads': row['total_leads'],
        } for row in source_analytics(get_lead_queryset(request.user))]
        return Response({'sources': rows})

class LeadActivityView(APIView):
    permission_classes = [LeadActivityReportPermission]

    def get(self, request, *args, **kwargs):
        report = activity_report(get_activity_queryset(request.user))
        return Response(report)

