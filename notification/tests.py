from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from leads.models import Lead
from .models import Notification

class NotificationAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='notification-user',
            email='notification@example.com',
            password='SecureNotification42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        self.other_user = get_user_model().objects.create_user(
            username='other-notification-user',
            email='other-notification@example.com',
            password='SecureNotification42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        self.lead = Lead.objects.create(
            name='Notification lead',
            email='notification-lead@example.com',
            assigned_to=self.user,
        )
        self.own_notification = Notification.objects.create(
            recipient=self.user,
            lead=self.lead,
            notification_type=Notification.NotificationType.LEAD_ASSIGNED,
            message='Lead assigned to you.',
        )
        self.other_notification = Notification.objects.create(
            recipient=self.other_user,
            lead=self.lead,
            notification_type=Notification.NotificationType.LEAD_ASSIGNED,
            message='Other user notification.',
        )
        self.client.force_authenticate(user=self.user)

    def test_list_returns_only_own_notifications(self):
        response = self.client.get(reverse('notification-list'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item['id'] for item in response.data['results']],
            [self.own_notification.pk],
        )

    def test_patch_read_marks_own_notification_read(self):
        response = self.client.patch(
            reverse('notification-read', kwargs={'pk': self.own_notification.pk}),
            {},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.own_notification.refresh_from_db()
        self.assertTrue(self.own_notification.is_read)
        self.assertTrue(response.data['is_read'])

    def test_cannot_mark_other_users_notification_read(self):
        response = self.client.patch(
            reverse('notification-read', kwargs={'pk': self.other_notification.pk}),
            {},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.other_notification.refresh_from_db()
        self.assertFalse(self.other_notification.is_read)

    def test_notification_list_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(reverse('notification-list'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
