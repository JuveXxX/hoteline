
from django.urls import path
from . import views

app_name = 'bookings'

urlpatterns = [
    # Flux reservation
    path('chambre/<int:room_id>/', views.booking_create, name='create'),
    path('etape-2/', views.booking_step2, name='step2'),
    path('etape-3/', views.booking_step3, name='step3'),
    path('confirmation/<str:ref>/', views.booking_confirmation, name='confirmation'),

    # Mes reservations
    path('mes-reservations/', views.my_bookings,          name='my_bookings'),
    path('reservation/<str:ref>/', views.booking_detail, name='detail'),
    path('annuler/<str:ref>/', views.booking_cancel, name='cancel'),

    # API AJAX
    path('api/prix/', views.price_calculate_api, name='price_api'),
]