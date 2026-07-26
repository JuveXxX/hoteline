from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    # Hotelier
    path('hotelier/', views.hotelier_dashboard, name='hotelier'),
    path('hotelier/reservations/', views.hotelier_bookings, name='hotelier_bookings'),
    path('hotelier/reservation/<str:ref>/action/', views.hotelier_booking_action, name='hotelier_booking_action'),

    # Admin
    path('admin/', views.admin_dashboard, name='admin'),
    path('admin/hotelier/<int:user_id>/valider/', views.admin_validate_hotelier, name='validate_hotelier'),
    path('admin/etablissement/<int:prop_id>/valider/', views.admin_validate_property, name='validate_property'),
    path('admin/utilisateurs/', views.admin_users, name='admin_users'),
    path('admin/api/stats/', views.admin_stats_api, name='admin_stats_api'),
]