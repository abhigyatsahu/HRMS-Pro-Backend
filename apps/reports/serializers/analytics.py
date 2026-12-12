from rest_framework import serializers


class AnalyticsFilterSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    reference_date = serializers.DateField(required=False)
