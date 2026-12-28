from django import forms
from django.contrib.auth import get_user_model
from django.contrib.admin.forms import AdminAuthenticationForm

User = get_user_model()

class EmailAdminAuthenticationForm(AdminAuthenticationForm):
    username = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(attrs={'autofocus': True}),
    )

    def clean(self):
        email = self.cleaned_data.get('username')
        if email:
            user = User.objects.filter(email__iexact=email).first()
            if user is not None:
                self.cleaned_data['username'] = user.get_username()
        return super().clean()
