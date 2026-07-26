
from django.urls import path
from . import views
from . import manage_views


app_name = 'properties'

urlpatterns = [
    path('', views.home, name='home'),
    path('etablissements/', views.property_list, name='list'),
    path('etablissement/<slug:slug>/', views.property_detail, name='detail'),
    path('mes-etablissements/', views.my_properties, name='my_properties'),
    path('api/chambre/<int:room_id>/disponibilite/', views.room_availability_api, name='room_availability_api'),
     # Etablissement
    path('gerer/nouveau/', manage_views.property_create, name='property_create'),
    path('gerer/<slug:slug>/modifier/', manage_views.property_edit, name='property_edit'),
    path('gerer/<slug:slug>/', manage_views.property_manage, name='manage_property'),
    path('gerer/<slug:slug>/supprimer/', manage_views.property_delete, name='property_delete'),

    # Photos etablissement
    path('gerer/<slug:slug>/photos/', manage_views.property_photos, name='manage_photos'),
    path('gerer/<slug:slug>/photos/<int:photo_id>/supprimer/', manage_views.property_photo_delete, name='photo_delete'),
    path('gerer/<slug:slug>/photos/<int:photo_id>/principale/', manage_views.property_photo_set_main, name='photo_set_main'),

    # Chambres
    path('gerer/<slug:slug>/chambre/nouvelle/', manage_views.room_create, name='room_create'),
    path('gerer/<slug:slug>/chambre/<int:room_id>/modifier/', manage_views.room_edit, name='room_edit'),
    path('gerer/<slug:slug>/chambre/<int:room_id>/supprimer/', manage_views.room_delete, name='room_delete'),

    # Photos chambre
    path('gerer/<slug:slug>/chambre/<int:room_id>/photos/', manage_views.room_photos, name='room_photos'),
    path('gerer/<slug:slug>/chambre/<int:room_id>/photos/<int:photo_id>/supprimer/', manage_views.room_photo_delete, name='room_photo_delete'),

    # Calendrier
    path('gerer/<slug:slug>/chambre/<int:room_id>/calendrier/', manage_views.room_calendar, name='room_calendar'),
    path('gerer/<slug:slug>/chambre/<int:room_id>/calendrier/<int:rule_id>/supprimer/', manage_views.availability_delete, name='availability_delete'),
]