from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from leads.models import Lead, LeadNote


class ReportRolePermissionTests(APITestCase):
    endpoint_names = (
        'report-lead-summary',
        'report-conversion',
        'report-executive-performance',
        'report-lead-sources',
        'report-activities',
    )

    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_superuser(
            username='report-admin',
            email='report-admin@example.com',
            password='SecureReport42!',
        )
        self.manager = user_model.objects.create_user(
            username='report-manager',
            email='report-manager@example.com',
            password='SecureReport42!',
            role=user_model.Role.SALES_MANAGER,
        )
        self.executive = user_model.objects.create_user(
            username='report-executive',
            email='report-executive@example.com',
            password='SecureReport42!',
            role=user_model.Role.SALES_EXECUTIVE,
        )
        self.other_executive = user_model.objects.create_user(
            username='other-executive',
            email='other-executive@example.com',
            password='SecureReport42!',
            role=user_model.Role.SALES_EXECUTIVE,
        )

        self.assigned_new = Lead.objects.create(
            name='Assigned new',
            email='assigned-new@example.com',
            source='Referral',
            status='new',
            assigned_to=self.executive,
        )
        self.assigned_converted = Lead.objects.create(
            name='Assigned converted',
            email='assigned-converted@example.com',
            source='Website',
            status='converted',
            assigned_to=self.executive,
        )
        self.other_lost = Lead.objects.create(
            name='Other lost',
            email='other-lost@example.com',
            source='Referral',
            status='lost',
            assigned_to=self.other_executive,
        )
        self.unassigned_progress = Lead.objects.create(
            name='Unassigned progress',
            email='unassigned-progress@example.com',
            source='Website',
            status='in_progress',
        )

        LeadNote.objects.create(
            lead=self.assigned_new,
            user=self.executive,
            note='Executive own note.',
        )
        LeadNote.objects.create(
            lead=self.assigned_converted,
            user=self.other_executive,
            note='Other executive note.',
        )
        LeadNote.objects.create(
            lead=self.other_lost,
            user=self.manager,
            note='Manager note.',
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_can_access_all_five_reports(self):
        self.authenticate(self.admin)

        for endpoint_name in self.endpoint_names:
            with self.subTest(endpoint=endpoint_name):
                response = self.client.get(reverse(endpoint_name))
                self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_sales_manager_can_access_all_five_reports(self):
        self.authenticate(self.manager)

        for endpoint_name in self.endpoint_names:
            with self.subTest(endpoint=endpoint_name):
                response = self.client.get(reverse(endpoint_name))
                self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_sales_executive_can_access_only_allowed_reports(self):
        self.authenticate(self.executive)

        allowed = {
            'report-lead-summary',
            'report-conversion',
            'report-activities',
        }
        for endpoint_name in self.endpoint_names:
            with self.subTest(endpoint=endpoint_name):
                response = self.client.get(reverse(endpoint_name))
                expected = (
                    status.HTTP_200_OK
                    if endpoint_name in allowed
                    else status.HTTP_403_FORBIDDEN
                )
                self.assertEqual(response.status_code, expected)

    def test_unauthenticated_requests_return_401_for_all_reports(self):
        for endpoint_name in self.endpoint_names:
            with self.subTest(endpoint=endpoint_name):
                response = self.client.get(reverse(endpoint_name))
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_executive_summary_and_conversion_only_include_assigned_leads(self):
        self.authenticate(self.executive)

        summary = self.client.get(reverse('report-lead-summary'))
        conversion = self.client.get(reverse('report-conversion'))

        self.assertEqual(summary.status_code, status.HTTP_200_OK)
        self.assertEqual(summary.data['total_leads'], 2)
        self.assertEqual(summary.data['new_leads'], 1)
        self.assertEqual(summary.data['converted'], 1)
        self.assertEqual(conversion.data['total_leads'], 2)
        self.assertEqual(conversion.data['converted'], 1)
        self.assertEqual(conversion.data['conversion_rate'], 50.0)

    def test_admin_and_manager_summary_include_all_leads(self):
        for user in (self.admin, self.manager):
            with self.subTest(user=user.username):
                self.authenticate(user)
                response = self.client.get(reverse('report-lead-summary'))
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data['total_leads'], 4)
                self.assertEqual(response.data['converted'], 1)
                self.assertEqual(response.data['lost'], 1)

    def test_admin_and_manager_source_reports_include_all_leads(self):
        for user in (self.admin, self.manager):
            with self.subTest(user=user.username):
                self.authenticate(user)
                response = self.client.get(reverse('report-lead-sources'))
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                sources = {
                    row['source']: row['total_leads']
                    for row in response.data['sources']
                }
                self.assertEqual(sources, {'Referral': 2, 'Website': 2})

    def test_admin_and_manager_performance_include_all_executives(self):
        for user in (self.admin, self.manager):
            with self.subTest(user=user.username):
                self.authenticate(user)
                response = self.client.get(
                    reverse('report-executive-performance')
                )
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(len(response.data['executives']), 2)
                self.assertEqual(
                    {row['executive_id'] for row in response.data['executives']},
                    {self.executive.pk, self.other_executive.pk},
                )

    def test_admin_and_manager_activity_reports_include_all_notes(self):
        for user in (self.admin, self.manager):
            with self.subTest(user=user.username):
                self.authenticate(user)
                response = self.client.get(reverse('report-activities'))
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data['total_activities'], 3)

    def test_executive_activity_report_only_includes_their_notes(self):
        self.authenticate(self.executive)

        response = self.client.get(reverse('report-activities'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_activities'], 1)
        self.assertEqual(
            response.data['recent_activities'][0]['user_id'],
            self.executive.pk,
        )
        self.assertEqual(
            response.data['recent_activities'][0]['note'],
            'Executive own note.',
        )
