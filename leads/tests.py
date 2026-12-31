from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from django.core.files.uploadedfile import SimpleUploadedFile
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

    def test_manager_cannot_post_same_assigned_lead_data_twice(self):
        executive = get_user_model().objects.create_user(
            username='duplicate-assigned-executive',
            email='duplicate-assigned-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        payload = {
            'name': 'Duplicate assigned lead',
            'email': 'duplicate-assigned@example.com',
            'phone': '9800000000',
            'company': 'Example Inc',
            'source': 'website',
            'status': 'new',
            'assigned_to': executive.pk,
        }

        first_response = self.client.post(
            self.list_url,
            payload,
            format='json',
        )
        second_response = self.client.post(
            self.list_url,
            payload,
            format='json',
        )

        self.assertEqual(first_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', second_response.data)
        self.assertEqual(
            Lead.objects.filter(
                email__iexact='duplicate-assigned@example.com'
            ).count(),
            1,
        )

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


class LeadImportAPITests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_superuser(
            username='import-admin',
            email='import-admin@example.com',
            password='SecureLeadPass42!',
        )
        self.client.force_authenticate(user=self.user)
        self.url = reverse('lead-import')

    def upload_csv(self, content):
        return SimpleUploadedFile(
            'leads.csv',
            content.encode('utf-8'),
            content_type='text/csv',
        )

    def test_import_creates_leads_from_csv(self):
        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email,phone,company,source,status\n'
                'Imported Lead,imported@example.com,,,,new\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['imported'], 1)
        lead = Lead.objects.get(email='imported@example.com')
        self.assertEqual(lead.created_by, self.user)

    def test_import_skips_existing_email(self):
        Lead.objects.create(
            name='Existing Lead',
            email='existing@example.com',
        )

        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email\n'
                'Duplicate Lead,existing@example.com\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['skipped'], 1)
        self.assertEqual(response.data['imported'], 0)

    def test_import_rejects_csv_without_required_headers(self):
        response = self.client.post(
            self.url,
            {'file': self.upload_csv('name,phone\nLead,1234567890\n')},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
        self.assertFalse(Lead.objects.filter(name='Lead').exists())

    def test_import_rejects_assigned_user_that_is_not_executive(self):
        manager = get_user_model().objects.create_user(
            username='assigned-manager',
            email='assigned-manager@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_MANAGER,
        )

        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email,assigned_to\n'
                f'Assigned Lead,assigned@example.com,{manager.pk}\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['failed'], 1)
        self.assertIn('assigned_to', response.data['errors'][0]['errors'])

    def test_import_rejects_nonexistent_assigned_user(self):
        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email,assigned_to\n'
                'Assigned Lead,assigned@example.com,999999\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['failed'], 1)
        self.assertIn('assigned_to', response.data['errors'][0]['errors'])

    def test_manager_can_assign_active_executive(self):
        manager = get_user_model().objects.create_user(
            username='import-manager',
            email='import-manager@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_MANAGER,
        )
        executive = get_user_model().objects.create_user(
            username='active-executive',
            email='active-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        self.client.force_authenticate(user=manager)

        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email,assigned_to\n'
                f'Manager Lead,manager-lead@example.com,{executive.pk}\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['imported'], 1)
        self.assertEqual(
            Lead.objects.get(email='manager-lead@example.com').assigned_to,
            executive,
        )

    def test_manager_cannot_assign_inactive_executive(self):
        manager = get_user_model().objects.create_user(
            username='inactive-manager',
            email='inactive-manager@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_MANAGER,
        )
        executive = get_user_model().objects.create_user(
            username='inactive-executive',
            email='inactive-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
            is_active=False,
        )
        self.client.force_authenticate(user=manager)

        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email,assigned_to\n'
                f'Inactive Lead,inactive-lead@example.com,{executive.pk}\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['failed'], 1)
        self.assertIn('assigned_to', response.data['errors'][0]['errors'])

    def test_sales_executive_cannot_import(self):
        executive = get_user_model().objects.create_user(
            username='import-executive',
            email='import-executive@example.com',
            password='SecureLeadPass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        self.client.force_authenticate(user=executive)

        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email\n'
                'Executive Lead,executive@example.com\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_import_rejects_unexpected_csv_column(self):
        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email,unexpected\n'
                'Unexpected Lead,unexpected@example.com,value\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('unexpected_columns', response.data)
        self.assertFalse(
            Lead.objects.filter(email='unexpected@example.com').exists()
        )

    def test_import_rejects_malformed_row_with_extra_fields(self):
        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email\n'
                'Malformed Lead,malformed@example.com,extra\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['failed'], 1)
        self.assertIn('Malformed CSV row', response.data['errors'][0]['error'])
        self.assertFalse(
            Lead.objects.filter(email='malformed@example.com').exists()
        )

    def test_invalid_row_rolls_back_all_valid_rows(self):
        response = self.client.post(
            self.url,
            {'file': self.upload_csv(
                'name,email\n'
                'Valid Lead,valid@example.com\n'
                'Invalid Lead,\n'
            )},
            format='multipart',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['imported'], 0)
        self.assertFalse(
            Lead.objects.filter(email='valid@example.com').exists()
        )
