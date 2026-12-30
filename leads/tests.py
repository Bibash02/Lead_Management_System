from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from notification.models import Notification

from .models import ActivityLog, Lead, LeadNote


class LeadCRUDAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='lead-api-user',
            email='lead-api@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_MANAGER,
        )
        self.client.force_authenticate(user=self.user)
        self.list_url = reverse('lead-list')

    def test_list_and_create_leads(self):
        existing_lead = Lead.objects.create(
            name='Existing lead',
            email='existing@example.com',
        )

        list_response = self.client.get(self.list_url)

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item['id'] for item in list_response.data['results']],
            [existing_lead.pk],
        )

        create_response = self.client.post(
            self.list_url,
            {
                'name': 'New lead',
                'email': 'new@example.com',
                'company': 'Example Inc',
            },
            format='json',
        )

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        created_lead = Lead.objects.get(pk=create_response.data['id'])
        self.assertEqual(created_lead.status, 'new')
        self.assertEqual(created_lead.company, 'Example Inc')
        self.assertEqual(created_lead.created_by, self.user)
        self.assertTrue(
            ActivityLog.objects.filter(
                user=self.user,
                lead=created_lead,
                action=f'Lead created (id={created_lead.pk})',
            ).exists()
        )

    def test_list_filters_leads_by_status(self):
        Lead.objects.create(
            name='New lead',
            email='new-status@example.com',
            status='new',
        )
        Lead.objects.create(
            name='Converted lead',
            email='converted-status@example.com',
            status='converted',
        )

        response = self.client.get(self.list_url, {'status': 'converted'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item['name'] for item in response.data['results']],
            ['Converted lead'],
        )

    def test_list_rejects_invalid_status_filter(self):
        response = self.client.get(self.list_url, {'status': 'invalid'})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('status', response.data)

    def test_list_status_filter_returns_message_when_no_leads_match(self):
        response = self.client.get(self.list_url, {'status': 'converted'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {
                'message': 'No leads found for this status.',
                'results': [],
            },
        )

    def test_retrieve_and_update_lead(self):
        lead = Lead.objects.create(
            name='Original lead',
            email='original@example.com',
        )
        detail_url = reverse('lead-detail', kwargs={'pk': lead.pk})

        detail_response = self.client.get(detail_url)

        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_response.data['name'], 'Original lead')

        update_response = self.client.patch(
            detail_url,
            {'status': 'in_progress', 'name': 'Updated lead'},
            format='json',
        )

        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        lead.refresh_from_db()
        self.assertEqual(lead.status, 'in_progress')
        self.assertEqual(lead.name, 'Updated lead')
        self.assertTrue(
            ActivityLog.objects.filter(
                user=self.user,
                lead=lead,
                action__startswith='Lead updated',
            ).exists()
        )

    def test_lead_rejects_invalid_phone(self):
        response = self.client.post(
            self.list_url,
            {
                'name': 'Invalid phone lead',
                'email': 'invalid-phone@example.com',
                'phone': 'abc1234567',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Lead.objects.filter(email='invalid-phone@example.com').exists())

    def test_delete_lead(self):
        lead = Lead.objects.create(
            name='X' * 200,
            email='delete@example.com',
        )

        response = self.client.delete(
            reverse('lead-detail', kwargs={'pk': lead.pk}),
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Lead.objects.filter(pk=lead.pk).exists())
        deleted_log = ActivityLog.objects.get(
            user=self.user,
            action__startswith='Lead deleted',
        )
        self.assertIsNone(deleted_log.lead)
        self.assertEqual(len(deleted_log.action), 200)

    def test_lead_endpoints_require_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_manager_can_assign_leads_only_to_active_executives(self):
        executive = get_user_model().objects.create_user(
            username='assigned-executive',
            email='assigned-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )

        response = self.client.post(
            self.list_url,
            {
                'name': 'Assigned lead',
                'email': 'assigned-lead@example.com',
                'assigned_to': executive.pk,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['assigned_to'], executive.pk)
        created_lead = Lead.objects.get(pk=response.data['id'])
        self.assertEqual(created_lead.created_by, self.user)
        notification = Notification.objects.get(
            recipient=executive,
            lead_id=response.data['id'],
        )
        self.assertEqual(
            notification.notification_type,
            Notification.NotificationType.LEAD_ASSIGNED,
        )
        self.assertFalse(notification.is_read)

        invalid_response = self.client.post(
            self.list_url,
            {
                'name': 'Invalidly assigned lead',
                'email': 'invalid-assignment@example.com',
                'assigned_to': self.user.pk,
            },
            format='json',
        )

        self.assertEqual(invalid_response.status_code, status.HTTP_400_BAD_REQUEST)

        inactive_executive = get_user_model().objects.create_user(
            username='inactive-executive',
            email='inactive-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
            is_active=False,
        )
        inactive_response = self.client.post(
            self.list_url,
            {
                'name': 'Inactive assignment',
                'email': 'inactive-assignment@example.com',
                'assigned_to': inactive_executive.pk,
            },
            format='json',
        )

        self.assertEqual(inactive_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_manager_reassignment_creates_notification_for_new_executive(self):
        first_executive = get_user_model().objects.create_user(
            username='first-assigned-executive',
            email='first-assigned@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        second_executive = get_user_model().objects.create_user(
            username='second-assigned-executive',
            email='second-assigned@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        lead = Lead.objects.create(
            name='Reassigned lead',
            email='reassigned@example.com',
            assigned_to=first_executive,
        )

        response = self.client.patch(
            reverse('lead-detail', kwargs={'pk': lead.pk}),
            {'assigned_to': second_executive.pk},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            Notification.objects.filter(
                recipient=second_executive,
                lead=lead,
                notification_type=Notification.NotificationType.LEAD_ASSIGNED,
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                recipient=first_executive,
                lead=lead,
            ).exists()
        )

    def test_lead_view_access_requires_the_manager_group(self):
        self.user.groups.remove(Group.objects.get(name='manager'))

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

class SalesExecutiveLeadPermissionTests(APITestCase):
    def setUp(self):
        self.executive = get_user_model().objects.create_user(
            username='executive-user',
            email='executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        self.other_executive = get_user_model().objects.create_user(
            username='other-executive',
            email='other-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        self.assigned_lead = Lead.objects.create(
            name='Assigned lead',
            email='assigned@example.com',
            assigned_to=self.executive,
        )
        self.other_lead = Lead.objects.create(
            name='Other lead',
            email='other@example.com',
            assigned_to=self.other_executive,
        )
        self.client.force_authenticate(user=self.executive)

    def test_executive_sees_only_assigned_leads_and_can_update_them(self):
        response = self.client.get(reverse('lead-list'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item['id'] for item in response.data['results']],
            [self.assigned_lead.pk],
        )

        update_response = self.client.patch(
            reverse('lead-detail', kwargs={'pk': self.assigned_lead.pk}),
            {'name': 'Updated by executive', 'status': 'in_progress'},
            format='json',
        )

        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assigned_lead.refresh_from_db()
        self.assertEqual(self.assigned_lead.name, 'Updated by executive')
        self.assertEqual(self.assigned_lead.status, 'in_progress')

    def test_executive_cannot_view_unassigned_lead_or_change_assignment(self):
        detail_url = reverse('lead-detail', kwargs={'pk': self.other_lead.pk})

        response = self.client.get(detail_url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        update_response = self.client.patch(
            reverse('lead-detail', kwargs={'pk': self.assigned_lead.pk}),
            {'assigned_to': self.other_executive.pk},
            format='json',
        )

        self.assertEqual(update_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assigned_lead.refresh_from_db()
        self.assertEqual(self.assigned_lead.assigned_to, self.executive)

    def test_executive_cannot_create_or_delete_leads(self):
        create_response = self.client.post(
            reverse('lead-list'),
            {'name': 'Forbidden lead', 'email': 'forbidden@example.com'},
            format='json',
        )
        delete_response = self.client.delete(
            reverse('lead-detail', kwargs={'pk': self.assigned_lead.pk}),
        )

        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Lead.objects.filter(pk=self.assigned_lead.pk).exists())

    def test_executive_can_add_note_only_to_assigned_lead(self):
        response = self.client.post(
            reverse('lead-note-create', kwargs={'pk': self.assigned_lead.pk}),
            {'note': 'Followed up with the customer.'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        note = LeadNote.objects.get(pk=response.data['id'])
        self.assertEqual(note.user, self.executive)
        self.assertEqual(note.lead, self.assigned_lead)
        self.assertTrue(
            ActivityLog.objects.filter(
                user=self.executive,
                lead=self.assigned_lead,
                action__startswith='Lead note created',
            ).exists()
        )

        other_lead_response = self.client.post(
            reverse('lead-note-create', kwargs={'pk': self.other_lead.pk}),
            {'note': 'Unauthorized note.'},
            format='json',
        )

        self.assertEqual(other_lead_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(LeadNote.objects.count(), 1)

    def test_executive_activity_log_list_only_includes_assigned_lead_logs(self):
        assigned_log = ActivityLog.objects.create(
            user=self.executive,
            action='Assigned lead action',
            lead=self.assigned_lead,
        )
        ActivityLog.objects.create(
            user=self.other_executive,
            action='Other lead action',
            lead=self.other_lead,
        )

        response = self.client.get(reverse('activity-log-list'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item['id'] for item in response.data['results']],
            [assigned_log.pk],
        )


class LeadAdminPermissionTests(APITestCase):
    def test_admin_can_manage_any_lead(self):
        admin = get_user_model().objects.create_superuser(
            username='lead-admin',
            email='lead-admin@example.com',
            password='SecureLeadPass42!',
        )
        lead = Lead.objects.create(
            name='Admin-managed lead',
            email='admin-managed@example.com',
        )
        self.client.force_authenticate(user=admin)

        response = self.client.delete(
            reverse('lead-detail', kwargs={'pk': lead.pk}),
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Lead.objects.filter(pk=lead.pk).exists())
