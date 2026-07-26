
from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    # Inscription
    path('inscription/client/',    views.register_client,    name='register_client'),
    path('inscription/hotelier/',  views.register_hotelier,  name='register_hotelier'),

    # Vérification email
    path('verification/envoye/',           views.verification_sent,    name='verification_sent'),
    path('verification/<str:token>/',      views.verify_email,         name='verify_email'),
    path('reverification/',                views.resend_verification,  name='resend_verification'),

    # Connexion / Déconnexion
    path('connexion/',    views.user_login,   name='login'),
    path('deconnexion/',  views.user_logout,  name='logout'),

    # Mot de passe
    path('mot-de-passe-oublie/',             views.password_forgot, name='password_forgot'),
    path('reinitialisation/<str:token>/',    views.password_reset,  name='password_reset'),

    # Profil
    path('profil/',          views.profile,        name='profile'),
    path('supprimer-compte/',views.delete_account, name='delete_account'),
]