"""
bookings/views.py
Flux complet de reservation en 3 etapes + confirmation + mes reservations.
Session Django utilisee pour conserver les donnees entre les etapes.
"""

import datetime
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from properties.models import Room
from .models import Booking, BookingHistory
from .forms import BookingStep1Form, BookingStep2Form, BookingStep3Form
from .utils import (
    is_room_available, calculate_booking_price,
    apply_promo_code, generate_booking_qr
)


# ─── Cle de session ───────────────────────────────────────────────────────────
SESSION_KEY = 'booking_data'


def _get_session_data(request):
    return request.session.get(SESSION_KEY, {})

def _set_session_data(request, data):
    request.session[SESSION_KEY] = data
    request.session.modified = True

def _clear_session(request):
    request.session.pop(SESSION_KEY, None)


# ─── ETAPE 1 : Dates & voyageurs ──────────────────────────────────────────────

def booking_create(request, room_id):
    """
    Etape 1 : selection/confirmation des dates et du nombre de voyageurs.
    Accessible sans etre connecte (connexion requise a l'etape 2).
    """
    room = get_object_or_404(Room, id=room_id, is_available=True)
    prop = room.property

    # Valeurs initiales depuis l'URL (venant de la page detail)
    initial = {
        'check_in':  request.GET.get('checkin', ''),
        'check_out': request.GET.get('checkout', ''),
        'adults':    request.GET.get('adultes', 1),
        'children':  0,
    }

    form = BookingStep1Form(room=room, data=request.POST or None, initial=initial)
    price_info = None
    discount    = Decimal('0')
    promo_obj   = None
    promo_error = None

    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data
        check_in  = cd['check_in']
        check_out = cd['check_out']
        adults    = cd['adults']
        children  = cd.get('children') or 0

        price_info = calculate_booking_price(room, check_in, check_out, adults, children)

        # Appliquer code promo si fourni
        if cd.get('promo_code') and price_info:
            discount, promo_obj, promo_error = apply_promo_code(
                cd['promo_code'], price_info['subtotal'], prop
            )
            if promo_obj:
                price_info['discount'] = discount
                price_info['total']    = price_info['total'] - discount

        if price_info and 'next' in request.POST:
            # Sauvegarder en session et passer a l'etape 2
            _set_session_data(request, {
                'room_id':    room.id,
                'check_in':   check_in.isoformat(),
                'check_out':  check_out.isoformat(),
                'adults':     adults,
                'children':   children,
                'price_info': {
                    k: str(v) for k, v in price_info.items()
                    if k != 'price_detail'
                },
                'promo_code': cd.get('promo_code', ''),
                'discount':   str(discount),
            })
            return redirect('bookings:step2')

    elif request.method == 'GET' and initial['check_in'] and initial['check_out']:
        # Pré-calculer le prix si les dates arrivent de l'URL
        try:
            ci = datetime.date.fromisoformat(initial['check_in'])
            co = datetime.date.fromisoformat(initial['check_out'])
            price_info = calculate_booking_price(
                room, ci, co, int(initial['adults']), 0
            )
        except Exception:
            pass

    return render(request, 'bookings/step1.html', {
        'form':       form,
        'room':       room,
        'property':   prop,
        'price_info': price_info,
        'discount':   discount,
        'promo_error': promo_error,
    })


# ─── ETAPE 2 : Informations client ────────────────────────────────────────────

@login_required
def booking_step2(request):
    """
    Etape 2 : informations personnelles du client.
    Connexion obligatoire.
    """
    session = _get_session_data(request)
    if not session.get('room_id'):
        messages.error(request, "Session expiree. Recommencez votre reservation.")
        return redirect('properties:home')

    room = get_object_or_404(Room, id=session['room_id'])
    check_in  = datetime.date.fromisoformat(session['check_in'])
    check_out = datetime.date.fromisoformat(session['check_out'])

    # Re-verifier la disponibilite (quelqu'un aurait pu reserver entre temps)
    available, reason = is_room_available(room, check_in, check_out)
    if not available:
        _clear_session(request)
        messages.error(request, f"Desolé : {reason}")
        return redirect('properties:detail', slug=room.property.slug)

    form = BookingStep2Form(user=request.user, data=request.POST or None)

    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data
        session.update({
            'first_name':       cd['first_name'],
            'last_name':        cd['last_name'],
            'email':            cd['email'],
            'phone':            cd['phone'],
            'id_type':          cd.get('id_type', ''),
            'id_number':        cd.get('id_number', ''),
            'special_requests': cd.get('special_requests', ''),
        })
        _set_session_data(request, session)
        return redirect('bookings:step3')

    # Recap prix
    price_info = session.get('price_info', {})

    return render(request, 'bookings/step2.html', {
        'form':       form,
        'room':       room,
        'property':   room.property,
        'session':    session,
        'price_info': price_info,
        'check_in':   check_in,
        'check_out':  check_out,
    })


# ─── ETAPE 3 : Paiement ───────────────────────────────────────────────────────

@login_required
def booking_step3(request):
    """
    Etape 3 : choix du mode de paiement et recapitulatif final.
    """
    session = _get_session_data(request)
    if not session.get('room_id') or not session.get('first_name'):
        messages.error(request, "Session expiree. Recommencez votre reservation.")
        return redirect('properties:home')

    room = get_object_or_404(Room, id=session['room_id'])
    check_in  = datetime.date.fromisoformat(session['check_in'])
    check_out = datetime.date.fromisoformat(session['check_out'])

    form = BookingStep3Form(data=request.POST or None)

    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data
        session['payment_method'] = cd['payment_method']
        session['mobile_number']  = cd.get('mobile_number', '')
        _set_session_data(request, session)

        # Creer la reservation en base
        booking = _create_booking(request, session, room, check_in, check_out)
        _clear_session(request)

        # Rediriger vers le paiement selon la methode
        method = cd['payment_method']
        if method == 'ON_SITE':
            return redirect('bookings:confirmation', ref=booking.reference)
        elif method in ('MTN_MONEY', 'AIRTEL_MONEY'):
            return redirect('payments:mobile_money', booking_ref=booking.reference)
        elif method == 'PAYPAL':
            return redirect('payments:paypal_create', booking_ref=booking.reference)
        elif method == 'CARD':
            return redirect('payments:card_create', booking_ref=booking.reference)
        else:
            return redirect('bookings:confirmation', ref=booking.reference)

    price_info = session.get('price_info', {})

    return render(request, 'bookings/step3.html', {
        'form':       form,
        'room':       room,
        'property':   room.property,
        'session':    session,
        'price_info': price_info,
        'check_in':   check_in,
        'check_out':  check_out,
    })


def _create_booking(request, session, room, check_in, check_out):
    """Cree l'objet Booking en base de donnees depuis les donnees de session."""
    pi = session.get('price_info', {})

    booking = Booking.objects.create(
        client         = request.user,
        room           = room,
        check_in       = check_in,
        check_out      = check_out,
        adults         = int(session.get('adults', 1)),
        children       = int(session.get('children', 0)),
        guest_first_name  = session.get('first_name', ''),
        guest_last_name   = session.get('last_name', ''),
        guest_email       = session.get('email', ''),
        guest_phone       = session.get('phone', ''),
        guest_id_type     = session.get('id_type', ''),
        guest_id_number   = session.get('id_number', ''),
        special_requests  = session.get('special_requests', ''),
        price_per_night   = room.price_per_night,
        subtotal          = Decimal(pi.get('subtotal', '0')),
        extra_fees        = Decimal(pi.get('extra_fees', '0')),
        cleaning_fee      = Decimal(pi.get('cleaning_fee', '0')),
        taxes             = Decimal(pi.get('taxes', '0')),
        discount_amount   = Decimal(session.get('discount', '0')),
        total_amount      = Decimal(pi.get('total', '0')),
        status            = Booking.Status.PENDING,
        source            = 'WEB',
    )

    # Historique
    BookingHistory.objects.create(
        booking    = booking,
        changed_by = request.user,
        new_status = Booking.Status.PENDING,
        action     = 'Reservation creee',
        notes      = f"Methode de paiement : {session.get('payment_method', '')}",
    )

    # Notification email (silencieuse si echec)
    try:
        from notifications.utils import send_booking_alert_to_hotelier
        send_booking_alert_to_hotelier(booking)
    except Exception:
        pass

    return booking


# ─── Confirmation ─────────────────────────────────────────────────────────────

@login_required
def booking_confirmation(request, ref):
    """Page de confirmation avec QR code."""
    booking = get_object_or_404(
        Booking, reference=ref, client=request.user
    )
    qr_code = generate_booking_qr(booking)

    return render(request, 'bookings/confirmation.html', {
        'booking': booking,
        'qr_code': qr_code,
    })


# ─── Mes reservations ─────────────────────────────────────────────────────────

@login_required
def my_bookings(request):
    """Liste des reservations du client connecte."""
    status_filter = request.GET.get('status', '')

    qs = Booking.objects.filter(
        client=request.user
    ).select_related('room__property').order_by('-created_at')

    if status_filter:
        qs = qs.filter(status=status_filter)

    return render(request, 'bookings/my_bookings.html', {
        'bookings':      qs,
        'status_filter': status_filter,
        'status_choices': Booking.Status.choices,
    })


# ─── Detail reservation ───────────────────────────────────────────────────────

@login_required
def booking_detail(request, ref):
    """Detail d'une reservation."""
    booking = get_object_or_404(Booking, reference=ref, client=request.user)
    qr_code = generate_booking_qr(booking)
    history = booking.history.all().order_by('-created_at')

    return render(request, 'bookings/detail.html', {
        'booking': booking,
        'qr_code': qr_code,
        'history': history,
    })


# ─── Annulation ───────────────────────────────────────────────────────────────

@login_required
@require_POST
def booking_cancel(request, ref):
    """Annulation d'une reservation par le client."""
    booking = get_object_or_404(Booking, reference=ref, client=request.user)

    if not booking.is_cancellable:
        messages.error(request, "Cette reservation ne peut plus etre annulee.")
        return redirect('bookings:detail', ref=ref)

    from django.utils import timezone
    old_status     = booking.status
    booking.status = Booking.Status.CANCELLED
    booking.cancelled_at     = timezone.now()
    booking.cancelled_by     = request.user
    booking.cancellation_reason = 'CLIENT_REQUEST'
    booking.cancellation_notes  = request.POST.get('reason', '')
    booking.save()

    BookingHistory.objects.create(
        booking    = booking,
        changed_by = request.user,
        old_status = old_status,
        new_status = Booking.Status.CANCELLED,
        action     = 'Reservation annulee par le client',
        notes      = request.POST.get('reason', ''),
    )

    try:
        from notifications.utils import send_booking_cancellation
        send_booking_cancellation(booking)
    except Exception:
        pass

    messages.success(request, f"Reservation {ref} annulee avec succes.")
    return redirect('bookings:my_bookings')


# ─── API : Calcul prix AJAX ───────────────────────────────────────────────────

def price_calculate_api(request):
    """
    Endpoint AJAX pour recalculer le prix en temps reel
    quand l'utilisateur change les dates.
    """
    try:
        room_id   = int(request.GET.get('room_id', 0))
        check_in  = datetime.date.fromisoformat(request.GET.get('checkin', ''))
        check_out = datetime.date.fromisoformat(request.GET.get('checkout', ''))
        adults    = int(request.GET.get('adults', 1))
        children  = int(request.GET.get('children', 0))
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Parametres invalides'}, status=400)

    room = get_object_or_404(Room, id=room_id)
    available, reason = is_room_available(room, check_in, check_out)
    if not available:
        return JsonResponse({'error': reason}, status=400)

    price_info = calculate_booking_price(room, check_in, check_out, adults, children)
    if not price_info:
        return JsonResponse({'error': 'Impossible de calculer le prix'}, status=400)

    return JsonResponse({
        'nights':       price_info['nights'],
        'subtotal':     str(price_info['subtotal']),
        'extra_fees':   str(price_info['extra_fees']),
        'taxes':        str(price_info['taxes']),
        'total':        str(price_info['total']),
        'available':    True,
    })