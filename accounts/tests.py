from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from drf_spectacular.generators import SchemaGenerator

from .roles import ROLE_GROUP_NAMES


class AuthenticationAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='sales-user',
            email='sales@example.com',
            password='test-password-123',
        )

    def login(self, email='sales@example.com'):
        response = self.client.post(
            reverse('accounts:login'),
            {'email': email, 'password': 'test-password-123'},
            format='json',
        )
        return response

    def test_login_returns_jwt_pair_and_user_details(self):
        response = self.login(email='SALES@EXAMPLE.COM')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['id'], self.user.pk)
        self.assertEqual(response.data['user']['role'], self.user.role)

    def test_login_rejects_username_instead_of_email(self):
        response = self.client.post(
            reverse('accounts:login'),
            {'email': 'sales-user', 'password': 'test-password-123'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_returns_the_authenticated_users_profile(self):
        token_pair = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token_pair["access"]}')

        response = self.client.get(reverse('accounts:me'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], self.user.pk)
        self.assertEqual(response.data['email'], self.user.email)
        self.assertEqual(response.data['role'], self.user.role)
        self.assertNotIn('password', response.data)

    def test_me_accepts_django_token_authentication(self):
        response = self.login()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {response.data["token"]}',
        )

        me_response = self.client.get(reverse('accounts:me'))

        self.assertEqual(me_response.status_code, status.HTTP_200_OK)
        self.assertEqual(me_response.data['id'], self.user.pk)

    def test_me_requires_authentication(self):
        response = self.client.get(reverse('accounts:me'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_rotates_refresh_token(self):
        token_pair = self.login().data

        response = self.client.post(
            reverse('accounts:refresh'),
            {'refresh': token_pair['refresh']},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertNotEqual(response.data['refresh'], token_pair['refresh'])
        old_refresh_response = self.client.post(
            reverse('accounts:refresh'),
            {'refresh': token_pair['refresh']},
            format='json',
        )
        self.assertEqual(old_refresh_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_new_users_default_to_sales_executive(self):
        self.assertEqual(self.user.role, get_user_model().Role.SALES_EXECUTIVE)

    def test_superusers_receive_admin_role(self):
        admin_user = get_user_model().objects.create_superuser(
            username='admin-user',
            email='admin@example.com',
            password='test-password-123',
        )

        self.assertEqual(admin_user.role, get_user_model().Role.ADMIN)

    def test_logout_requires_authentication(self):
        response = self.client.post(reverse('accounts:logout'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_the_users_refresh_token(self):
        token_pair = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token_pair["access"]}')

        response = self.client.post(
            reverse('accounts:logout'),
            {'refresh': token_pair['refresh']},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        refresh_response = self.client.post(
            reverse('accounts:refresh'),
            {'refresh': token_pair['refresh']},
            format='json',
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_cannot_blacklist_another_users_refresh_token(self):
        other_user = get_user_model().objects.create_user(
            username='another-user',
            email='another@example.com',
            password='test-password-123',
        )
        own_pair = self.login().data
        other_pair = self.login(email=other_user.email).data
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {own_pair["access"]}')

        response = self.client.post(
            reverse('accounts:logout'),
            {'refresh': other_pair['refresh']},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        refresh_response = self.client.post(
            reverse('accounts:refresh'),
            {'refresh': other_pair['refresh']},
            format='json',
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)


class RegistrationAPITests(APITestCase):
    password = 'V7!kQ9zLp2#xN5a'

    def registration_data(self, username):
        return {
            'username': username,
            'email': f'{username}@example.com',
            'password': self.password,
            'password2': self.password,
        }

    def admin_login(self):
        admin_user = get_user_model().objects.filter(
            username='registration-admin',
        ).first()
        if admin_user is None:
            admin_user = get_user_model().objects.create_superuser(
                username='registration-admin',
                email='registration-admin@example.com',
                password=self.password,
            )
        response = self.client.post(
            reverse('accounts:login'),
            {'email': admin_user.email, 'password': self.password},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')

    def create_user_as_admin(self, username, role):
        self.admin_login()
        data = self.registration_data(username)
        data['role'] = role
        return self.client.post(
            reverse('accounts:admin_user_create'),
            data,
            format='json',
        )

    def test_public_registration_route_is_disabled(self):
        response = self.client.post(
            '/accounts/register/',
            self.registration_data('public-user'),
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(get_user_model().objects.filter(username='public-user').exists())

    def test_admin_can_create_sales_executive(self):
        response = self.create_user_as_admin(
            'new-executive',
            get_user_model().Role.SALES_EXECUTIVE,
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = get_user_model().objects.get(username='new-executive')
        self.assertEqual(user.role, get_user_model().Role.SALES_EXECUTIVE)
        self.assertTrue(user.check_password(self.password))
        self.assertNotIn('password', response.data)

    def test_admin_can_create_sales_manager(self):
        response = self.create_user_as_admin(
            'new-manager',
            get_user_model().Role.SALES_MANAGER,
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = get_user_model().objects.get(username='new-manager')
        self.assertEqual(user.role, get_user_model().Role.SALES_MANAGER)

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        self.create_user_as_admin(
            'first-user',
            get_user_model().Role.SALES_EXECUTIVE,
        )
        self.client.credentials()
        duplicate = self.registration_data('second-user')
        duplicate['email'] = 'FIRST-USER@EXAMPLE.COM'
        duplicate['role'] = get_user_model().Role.SALES_EXECUTIVE
        self.admin_login()

        response = self.client.post(
            reverse('accounts:admin_user_create'),
            duplicate,
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='second-user').exists())

    def test_swagger_has_admin_role_choice_and_no_public_register_route(self):
        schema = SchemaGenerator().get_schema(request=None, public=True)
        self.assertNotIn('/accounts/register/', schema['paths'])
        request_schema = schema['paths']['/accounts/admin/users/']['post']['requestBody'][
            'content'
        ]['application/json']['schema']
        if '$ref' in request_schema:
            component_name = request_schema['$ref'].rsplit('/', 1)[-1]
            request_schema = schema['components']['schemas'][component_name]

        self.assertIn('role', request_schema.get('properties', {}))

    def test_anonymous_cannot_create_users(self):
        response = self.client.post(
            reverse('accounts:admin_user_create'),
            {
                **self.registration_data('anonymous-user'),
                'role': get_user_model().Role.SALES_EXECUTIVE,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(get_user_model().objects.filter(username='anonymous-user').exists())

    def test_sales_manager_cannot_create_users(self):
        manager = get_user_model().objects.create_user(
            username='existing-manager',
            email='existing-manager@example.com',
            password=self.password,
            role=get_user_model().Role.SALES_MANAGER,
        )
        login = self.client.post(
            reverse('accounts:login'),
            {'email': manager.email, 'password': self.password},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login.data["access"]}')
        data = self.registration_data('manager-created-user')
        data['role'] = get_user_model().Role.SALES_EXECUTIVE

        response = self.client.post(
            reverse('accounts:admin_user_create'),
            data,
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(get_user_model().objects.filter(username='manager-created-user').exists())

    def test_admin_cannot_create_an_admin_role(self):
        data = self.registration_data('new-admin')
        data['role'] = get_user_model().Role.ADMIN
        self.admin_login()

        response = self.client.post(
            reverse('accounts:admin_user_create'),
            data,
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='new-admin').exists())

    def test_registration_rejects_mismatched_passwords(self):
        data = self.registration_data('mismatch')
        data['password2'] = 'DifferentPassword42!'
        data['role'] = get_user_model().Role.SALES_EXECUTIVE
        self.admin_login()

        response = self.client.post(
            reverse('accounts:admin_user_create'),
            data,
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='mismatch').exists())

    def test_registration_rejects_common_password(self):
        data = self.registration_data('weak-password')
        data['password'] = data['password2'] = 'password123'
        data['role'] = get_user_model().Role.SALES_EXECUTIVE
        self.admin_login()

        response = self.client.post(
            reverse('accounts:admin_user_create'),
            data,
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='weak-password').exists())

    def test_registration_rejects_invalid_phone(self):
        data = self.registration_data('invalid-phone')
        data['role'] = get_user_model().Role.SALES_EXECUTIVE
        data['phone'] = 'abc1234567'
        self.admin_login()

        response = self.client.post(
            reverse('accounts:admin_user_create'),
            data,
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='invalid-phone').exists())


class AdminEmailLoginTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username='admin-login-user',
            email='admin-login@example.com',
            password='SecureAdminPass42!',
        )

    def test_admin_panel_accepts_email_and_password(self):
        response = self.client.post(
            reverse('admin:login'),
            {
                'username': 'ADMIN-LOGIN@EXAMPLE.COM',
                'password': 'SecureAdminPass42!',
            },
        )

        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assertEqual(
            self.client.session.get('_auth_user_id'),
            str(self.user.pk),
        )

    def test_admin_panel_does_not_accept_username_as_login(self):
        response = self.client.post(
            reverse('admin:login'),
            {
                'username': self.user.username,
                'password': 'SecureAdminPass42!',
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn('_auth_user_id', self.client.session)


class RoleGroupTests(APITestCase):
    def test_role_groups_are_created_after_migrations(self):
        groups = set(
            Group.objects.filter(name__in=ROLE_GROUP_NAMES.values()).values_list(
                'name',
                flat=True,
            )
        )

        self.assertSetEqual(groups, set(ROLE_GROUP_NAMES.values()))

    def test_user_group_membership_tracks_role_changes(self):
        user = get_user_model().objects.create_user(
            username='role-group-user',
            email='role-group@example.com',
            password='SecureRolePass42!',
            role=get_user_model().Role.SALES_EXECUTIVE,
        )
        additional_group = Group.objects.create(name='Additional group')
        user.groups.add(additional_group)

        self.assertTrue(user.groups.filter(name='executive').exists())

        user.role = get_user_model().Role.SALES_MANAGER
        user.save(update_fields=['role'])

        self.assertSetEqual(
            set(user.groups.values_list('name', flat=True)),
            {'manager', 'Additional group'},
        )
