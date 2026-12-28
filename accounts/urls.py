from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import AdminUserCreateView, CurrentUserView, LoginView, LogoutView

urlpatterns = [
    # path('register/', RegisterView.as_view(), name='register'),
    path('admin/users/', AdminUserCreateView.as_view(), name='admin_user_create'),
    path('login/', LoginView.as_view(), name='login'),
    path('refresh/', TokenRefreshView.as_view(), name='refresh'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('me/', CurrentUserView.as_view(), name='me'),
]