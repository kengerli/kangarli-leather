from django.urls import path
from django.contrib.auth import views as auth_views
from django_ratelimit.decorators import ratelimit
from . import views

app_name = 'account'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('register/', views.register, name='register'),
    # Axes locks one account per address; this caps guessing across many accounts
    path('login/', ratelimit(key='ip', rate='20/m', method='POST', block=True)(
        auth_views.LoginView.as_view(template_name='account/login.html')
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('settings/', views.settings_view, name='settings'),
    path('logged-out/', views.logged_out_page, name='logged_out_page'),
]
