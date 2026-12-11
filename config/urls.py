
from django.contrib import admin
from django.urls import include, path
from authentication.views import home
from common.views import api_home
from reminders.views import RunRemindersTaskView

urlpatterns = [
    path('', home, name='home'),
    path('admin/', admin.site.urls),
    path('api/', api_home, name='api-home'),
    path('api/auth/', include('authentication.urls')),
    path('api/accounts/', include('Accounts.urls')),
    path('api/transactions/', include('transactions.urls')),
    path('api/categories/', include('categories.urls')),
    path('api/businesses/', include('businesses.urls')),
    path('api/loans/', include('loans.urls')),
    path('api/financial-reminders/', include('reminders.urls')),
    path('api/dashboard/', include('dashboard.urls')),
    path(
        'api/tasks/run-reminders/',
        RunRemindersTaskView.as_view(),
        name='run-reminders-task',
    ),
]
