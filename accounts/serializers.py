from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

class BaseRegistrationSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(
        validators=[UniqueValidator(queryset=User.objects.all(), lookup='iexact')],
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password2 = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'phone', 'password', 'password2')
        read_only_fields = ('id',)

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({'password2': 'Passwords do not match.'})

        user = User(
            username=attrs.get('username', ''),
            email=attrs.get('email', ''),
        )
        try:
            password_validation.validate_password(attrs['password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)}) from exc

        return attrs

    def validate_email(self, value):
        return value.strip().lower()

    def create_user(self, validated_data, role):
        validated_data.pop('password2')
        password = validated_data.pop('password')
        return User.objects.create_user(
            password=password,
            role=role,
            **validated_data,
        )

class RegisterSerializer(BaseRegistrationSerializer):
    def create(self, validated_data):
        return self.create_user(validated_data, User.Role.SALES_EXECUTIVE)

class AdminUserCreateSerializer(BaseRegistrationSerializer):
    role = serializers.ChoiceField(
        choices=(
            (User.Role.SALES_EXECUTIVE, User.Role.SALES_EXECUTIVE.label),
            (User.Role.SALES_MANAGER, User.Role.SALES_MANAGER.label),
        ),
    )

    class Meta(BaseRegistrationSerializer.Meta):
        fields = (
            'id',
            'username',
            'email',
            'phone',
            'role',
            'password',
            'password2',
        )

    def create(self, validated_data):
        role = validated_data.pop('role')
        return self.create_user(validated_data, role)

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        request = self.context.get('request')
        email = attrs['email'].strip().lower()
        matching_users = list(User.objects.filter(email__iexact=email)[:2])
        if len(matching_users) != 1:
            authenticate(
                request=request,
                username=email,
                password=attrs['password'],
            )
            raise AuthenticationFailed('Invalid email or password.')

        user = authenticate(
            request=request,
            username=matching_users[0].get_username(),
            password=attrs['password'],
        )
        if user is None:
            raise AuthenticationFailed('Invalid email or password.')

        refresh = RefreshToken.for_user(user)
        auth_token, _ = Token.objects.get_or_create(user=user)
        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'token': auth_token.key,
            'user': {
                'id': user.pk,
                'username': user.get_username(),
                'email': user.email,
                'role': user.role,
            },
        }

class CurrentUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'phone',
            'role',
        )
        read_only_fields = fields

class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(write_only=True)

    def validate_refresh(self, value):
        try:
            refresh = RefreshToken(value)
        except TokenError as exc:
            raise serializers.ValidationError('Invalid or expired refresh token.') from exc

        request_user_id = self.context['request'].user.pk
        token_user_id = refresh.get(api_settings.USER_ID_CLAIM)
        if str(token_user_id) != str(request_user_id):
            raise serializers.ValidationError('Refresh token does not belong to this user.')

        self.refresh_token = refresh
        return value

    def save(self, **kwargs):
        self.refresh_token.blacklist()
        Token.objects.filter(user=self.context['request'].user).delete()
