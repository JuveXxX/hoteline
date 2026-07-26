"""payments/urls.py"""
from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    # Mobile Money (MTN + Airtel)
    path('mobile/<str:booking_ref>/',         views.mobile_money_pay,     name='mobile_money'),
    path('mobile/<str:booking_ref>/attente/', views.mobile_money_waiting, name='mobile_waiting'),
    path('mobile/<str:booking_ref>/confirmer/', views.mobile_money_confirm, name='mobile_confirm'),

    # PayPal
    path('paypal/<str:booking_ref>/creer/',          views.paypal_create,  name='paypal_create'),
    path('paypal/approuver/<str:order_id>/',          views.paypal_approve, name='paypal_approve'),
    path('paypal/capturer/<str:order_id>/',           views.paypal_capture, name='paypal_capture'),

    # Carte bancaire (CinetPay)
    path('carte/<str:booking_ref>/creer/',            views.card_create,   name='card_create'),
    path('carte/checkout/<str:token>/',               views.card_checkout, name='card_checkout'),
    path('carte/<str:booking_ref>/retour/',           views.card_return,   name='card_return'),
    path('carte/<str:booking_ref>/notification/',     views.card_notify,   name='card_notify'),

    # Autres
    path('choisir/<str:booking_ref>/',                views.payment_choose,   name='choose'),
    path('historique/',                               views.payment_history,  name='history'),
]