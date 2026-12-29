from rest_framework.generics import ListAPIView, UpdateAPIView
from rest_framework.permissions import IsAuthenticated
from .models import Notification
from .serializers import NotificationReadSerializer, NotificationSerializer

class NotificationListView(ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.select_related('recipient', 'lead',).filter(recipient=self.request.user)

class NotificationReadView(UpdateAPIView):
    serializer_class = NotificationReadSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ('patch', 'options')

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)

    def perform_update(self, serializer):
        serializer.save(is_read=True)
