
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings


def _send_email(subject, template, context, recipient_email):
    """Helper interne pour envoyer un email HTML + texte."""
    html_message  = render_to_string(template, context)
    plain_message = strip_tags(html_message)
    send_mail(
        subject=subject,
        message=plain_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient_email],
        html_message=html_message,
        fail_silently=False,
    )


def send_verification_email(user, token, request):
    """Email de vérification d'adresse email."""
    from django.urls import reverse
    verify_url = request.build_absolute_uri(
        reverse('accounts:verify_email', kwargs={'token': token})
    )
    _send_email(
        subject='Vérifiez votre adresse email — HotelCongo',
        template='emails/verify_email.html',
        context={'user': user, 'verify_url': verify_url},
        recipient_email=user.email,
    )


def send_password_reset_email(user, token, request):
    """Email de réinitialisation de mot de passe."""
    from django.urls import reverse
    reset_url = request.build_absolute_uri(
        reverse('accounts:password_reset', kwargs={'token': token})
    )
    _send_email(
        subject='Réinitialisez votre mot de passe — HotelCongo',
        template='emails/password_reset.html',
        context={'user': user, 'reset_url': reset_url},
        recipient_email=user.email,
    )


def send_booking_confirmation(booking, request):
    """Email de confirmation de réservation au client."""
    _send_email(
        subject=f'Réservation confirmée {booking.reference} — HotelCongo',
        template='emails/booking_confirmation.html',
        context={'booking': booking},
        recipient_email=booking.guest_email,
    )


def send_booking_alert_to_hotelier(booking):
    """Alerte email à l'hôtelier pour une nouvelle réservation."""
    owner_email = booking.room.property.owner.email
    _send_email(
        subject=f'Nouvelle réservation {booking.reference} — HotelCongo',
        template='emails/new_booking_alert.html',
        context={'booking': booking},
        recipient_email=owner_email,
    )


def send_booking_cancellation(booking):
    """Email d'annulation au client."""
    _send_email(
        subject=f'Réservation annulée {booking.reference} — HotelCongo',
        template='emails/booking_cancellation.html',
        context={'booking': booking},
        recipient_email=booking.guest_email,
    )