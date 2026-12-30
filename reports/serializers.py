from rest_framework import serializers

class ReportSummarySerializer(serializers.Serializer):
    total_leads = serializers.IntegerField()
    new_leads = serializers.IntegerField()
    in_progress = serializers.IntegerField()
    converted = serializers.IntegerField()
    lost = serializers.IntegerField()
    conversion_rate = serializers.FloatField()

