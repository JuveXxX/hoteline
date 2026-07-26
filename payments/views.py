"""
payments/views.py
Vues de paiement — simulation complete de MTN Money, Airtel Money,
PayPal et CinetPay (carte bancaire).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponse

from bookings.models import Booking, BookingHistory
from .models import Payment, PaymentAttempt, MobileMoneyTransaction, PayPalTransaction, CinetPayTransaction
from .simulator import mtn_simulator, airtel_simulator, paypal_simulator, cinetpay_simulator


# ─── Helper : recuperer une reservation securisee ─────────────────────────────

def _get_booking(request, booking_ref):
    return get_object_or_404(Booking, reference=booking_ref, client=request.user)


def _confirm_booking(booking, payment):
    """Passe la reservation en CONFIRMED apres paiement reussi."""
    booking.status = Booking.Status.CONFIRMED
    booking.save(update_fields=['status'])
    payment.status      = Payment.Status.SUCCESS
    payment.completed_at = timezone.now()
    payment.save(update_fields=['status', 'completed_at'])
    BookingHistory.objects.create(
        booking    = booking,
        changed_by = booking.client,
        old_status = Booking.Status.PENDING,
        new_status = Booking.Status.CONFIRMED,
        action     = 'Paiement confirme',
        notes      = f"Transaction : {payment.transaction_id}",
    )
    # Notification client
    try:
        from notifications.utils import send_booking_confirmation
        send_booking_confirmation(booking, None)
    except Exception:
        pass


def _fail_payment(payment, reason):
    """Marque le paiement comme echoue."""
    payment.status = Payment.Status.FAILED
    payment.notes  = reason
    payment.save(update_fields=['status', 'notes'])


# ═══════════════════════════════════════════════════════════════════════════════
# MTN MOBILE MONEY
# ═══════════════════════════════════════════════════════════════════════════════

@login_required
def mobile_money_pay(request, booking_ref):
    """
    Page de paiement Mobile Money (MTN ou Airtel).
    Affiche le formulaire de saisie du numero.
    """
    booking = _get_booking(request, booking_ref)
    method  = booking.payments.filter(
        method__in=['MTN_MONEY', 'AIRTEL_MONEY'], status='PENDING'
    ).first()

    # Determiner la methode depuis la session ou le dernier paiement
    pay_method = request.session.get('last_pay_method', 'MTN_MONEY')

    if request.method == 'POST':
        phone  = request.POST.get('phone', '').strip()
        method_choice = request.POST.get('method', 'MTN_MONEY')

        if not phone:
            messages.error(request, "Veuillez entrer votre numero Mobile Money.")
            return redirect('payments:mobile_money', booking_ref=booking_ref)

        # Creer le paiement en base
        payment = Payment.objects.create(
            booking      = booking,
            payer        = request.user,
            method       = method_choice,
            currency     = 'XAF',
            amount       = booking.total_amount,
            amount_xaf   = booking.total_amount,
            payer_phone  = phone,
            status       = Payment.Status.INITIATED,
            ip_address   = request.META.get('REMOTE_ADDR'),
        )

        # Appel simulateur
        if method_choice == 'MTN_MONEY':
            result = mtn_simulator.initiate_payment(
                phone_number = phone,
                amount       = booking.total_amount,
                currency     = 'XAF',
                reference    = booking.reference,
                description  = f"Reservation {booking.reference} - {booking.room.property.name}",
            )
            MobileMoneyTransaction.objects.create(
                payment        = payment,
                operator       = 'MTN',
                payer_msisdn   = phone,
                financial_tx_id= result['financial_transaction_id'],
                external_id    = result['external_id'],
                ussd_status    = 'PENDING',
            )
        else:
            result = airtel_simulator.initiate_payment(
                phone_number = phone,
                amount       = booking.total_amount,
                currency     = 'XAF',
                reference    = booking.reference,
            )
            MobileMoneyTransaction.objects.create(
                payment        = payment,
                operator       = 'AIRTEL',
                payer_msisdn   = phone,
                financial_tx_id= result['transaction']['id'],
                ussd_status    = 'PENDING',
            )

        PaymentAttempt.objects.create(
            payment        = payment,
            attempt_number = 1,
            result         = 'PENDING',
            request_data   = {'phone': phone, 'method': method_choice},
            response_data  = result,
        )

        # Stocker en session pour la page d'attente
        request.session['sim_payment_id'] = payment.id
        request.session['sim_scenario']   = result.get('scenario', 'success')

        return redirect('payments:mobile_waiting', booking_ref=booking_ref)

    return render(request, 'payments/mobile_money.html', {
        'booking':    booking,
        'pay_method': pay_method,
    })


@login_required
def mobile_money_waiting(request, booking_ref):
    """
    Page d'attente USSD — simule la notification push sur le telephone.
    L'utilisateur voit un ecran "Confirmez sur votre telephone".
    """
    booking    = _get_booking(request, booking_ref)
    payment_id = request.session.get('sim_payment_id')
    scenario   = request.session.get('sim_scenario', 'success')

    if not payment_id:
        return redirect('payments:mobile_money', booking_ref=booking_ref)

    payment = get_object_or_404(Payment, id=payment_id, booking=booking)

    return render(request, 'payments/mobile_waiting.html', {
        'booking':  booking,
        'payment':  payment,
        'scenario': scenario,
        'phone':    payment.payer_phone,
    })


@login_required
def mobile_money_confirm(request, booking_ref):
    """
    Appel AJAX/POST : simule le callback de l'operateur apres confirmation USSD.
    En production : ce serait le webhook de MTN/Airtel qui appellerait cette URL.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Methode non autorisee'}, status=405)

    booking    = _get_booking(request, booking_ref)
    payment_id = request.session.get('sim_payment_id')
    scenario   = request.session.get('sim_scenario', 'success')

    payment = get_object_or_404(Payment, id=payment_id, booking=booking)
    mm_tx   = payment.mobile_money_detail

    # Simuler la verification du statut
    if payment.method == 'MTN_MONEY':
        result = mtn_simulator.check_payment_status(mm_tx.financial_tx_id, scenario)
        success = result['status'] == 'SUCCESSFUL'
    else:
        result = airtel_simulator.check_payment_status(mm_tx.financial_tx_id, scenario)
        success = result['status'] == 'TS'

    # Mettre a jour la transaction
    mm_tx.ussd_status    = result['status'] if payment.method == 'MTN_MONEY' else result['status']
    mm_tx.reason         = result.get('reason', '') or result.get('transaction', {}).get('message', '')
    mm_tx.webhook_received = True
    mm_tx.webhook_at     = timezone.now()
    mm_tx.webhook_data   = result
    mm_tx.save()

    if success:
        _confirm_booking(booking, payment)
        request.session.pop('sim_payment_id', None)
        request.session.pop('sim_scenario', None)
        return JsonResponse({'status': 'success', 'redirect': f'/reservations/confirmation/{booking.reference}/'})
    else:
        _fail_payment(payment, mm_tx.reason)
        return JsonResponse({'status': 'failed', 'reason': mm_tx.reason})


# ═══════════════════════════════════════════════════════════════════════════════
# PAYPAL
# ═══════════════════════════════════════════════════════════════════════════════

@login_required
def paypal_create(request, booking_ref):
    """Cree un ordre PayPal et redirige vers la page d'approbation simulee."""
    booking = _get_booking(request, booking_ref)

    order = paypal_simulator.create_order(booking.total_amount, booking.reference)

    payment = Payment.objects.create(
        booking      = booking,
        payer        = request.user,
        method       = 'PAYPAL',
        currency     = 'USD',
        amount       = order['amount_usd'],
        amount_xaf   = booking.total_amount,
        exchange_rate= 600,
        status       = Payment.Status.INITIATED,
        ip_address   = request.META.get('REMOTE_ADDR'),
    )

    PayPalTransaction.objects.create(
        payment         = payment,
        paypal_order_id = order['id'],
        paypal_status   = 'CREATED',
    )

    PaymentAttempt.objects.create(
        payment        = payment,
        attempt_number = 1,
        result         = 'PENDING',
        request_data   = {'amount_usd': order['amount_usd']},
        response_data  = order,
    )

    request.session['paypal_payment_id'] = payment.id
    request.session['paypal_order_id']   = order['id']

    return redirect('payments:paypal_approve', order_id=order['id'])


@login_required
def paypal_approve(request, order_id):
    """
    Page de simulation de l'approbation PayPal.
    En production : l'utilisateur serait redirige vers paypal.com.
    """
    payment = get_object_or_404(
        Payment,
        id=request.session.get('paypal_payment_id'),
        payer=request.user
    )
    booking = payment.booking

    # Taux simule
    amount_usd = float(booking.total_amount) / 600

    return render(request, 'payments/paypal_approve.html', {
        'booking':    booking,
        'payment':    payment,
        'order_id':   order_id,
        'amount_usd': round(amount_usd, 2),
        'amount_xaf': booking.total_amount,
    })


@login_required
def paypal_capture(request, order_id):
    """Capture le paiement PayPal apres approbation (simule)."""
    if request.method != 'POST':
        return redirect('properties:home')

    payment = get_object_or_404(
        Payment,
        id=request.session.get('paypal_payment_id'),
        payer=request.user
    )
    booking     = payment.booking
    payer_email = request.POST.get('paypal_email', 'buyer@test.com')

    result  = paypal_simulator.capture_order(order_id, payer_email)
    pp_tx   = payment.paypal_detail

    if result['status'] == 'COMPLETED':
        captures   = result['purchase_units'][0]['payments']['captures']
        capture_id = captures[0]['id']
        pp_tx.paypal_payer_id    = result['payer']['payer_id']
        pp_tx.paypal_payer_email = result['payer']['email_address']
        pp_tx.capture_id         = capture_id
        pp_tx.paypal_status      = 'COMPLETED'
        pp_tx.save()
        _confirm_booking(booking, payment)
        request.session.pop('paypal_payment_id', None)
        request.session.pop('paypal_order_id', None)
        messages.success(request, "Paiement PayPal confirme !")
        return redirect('bookings:confirmation', ref=booking.reference)
    else:
        pp_tx.paypal_status = 'FAILED'
        pp_tx.save()
        _fail_payment(payment, 'Paiement PayPal refuse')
        messages.error(request, "Le paiement PayPal a ete refuse. Essayez une autre methode.")
        return redirect('payments:choose', booking_ref=booking.reference)


# ═══════════════════════════════════════════════════════════════════════════════
# CINETPAY — CARTE BANCAIRE
# ═══════════════════════════════════════════════════════════════════════════════

@login_required
def card_create(request, booking_ref):
    """Initialise un paiement CinetPay et redirige vers la page de paiement simulee."""
    booking = _get_booking(request, booking_ref)

    from django.urls import reverse
    return_url = request.build_absolute_uri(
        reverse('payments:card_return', kwargs={'booking_ref': booking_ref})
    )
    notify_url = request.build_absolute_uri(
        reverse('payments:card_notify', kwargs={'booking_ref': booking_ref})
    )

    result = cinetpay_simulator.initialize_payment(
        amount         = int(booking.total_amount),
        transaction_id = booking.reference,
        booking_ref    = booking.reference,
        return_url     = return_url,
        notify_url     = notify_url,
    )

    payment = Payment.objects.create(
        booking      = booking,
        payer        = request.user,
        method       = 'CARD',
        currency     = 'XAF',
        amount       = booking.total_amount,
        amount_xaf   = booking.total_amount,
        status       = Payment.Status.INITIATED,
        ip_address   = request.META.get('REMOTE_ADDR'),
    )

    CinetPayTransaction.objects.create(
        payment                  = payment,
        cinetpay_transaction_id  = booking.reference,
        payment_token            = result['data']['payment_token'],
        payment_url              = result['data']['payment_url'],
        cinetpay_status          = 'CREATED',
    )

    PaymentAttempt.objects.create(
        payment        = payment,
        attempt_number = 1,
        result         = 'PENDING',
        response_data  = result,
    )

    request.session['card_payment_id'] = payment.id
    return redirect('payments:card_checkout',
                    token=result['data']['payment_token'])


@login_required
def card_checkout(request, token):
    """
    Page de paiement par carte simulee.
    En production : l'utilisateur serait sur la page CinetPay.
    """
    cp_tx   = get_object_or_404(CinetPayTransaction, payment_token=token)
    payment = cp_tx.payment
    booking = payment.booking

    if booking.client != request.user:
        messages.error(request, "Acces non autorise.")
        return redirect('properties:home')

    return render(request, 'payments/card_checkout.html', {
        'booking': booking,
        'payment': payment,
        'token':   token,
        'test_cards': [
            {'number': '4111 1111 1111 1111', 'brand': 'Visa',       'result': 'Succes'},
            {'number': '4000 0000 0000 0002', 'brand': 'Visa',       'result': 'Refusee'},
            {'number': '5500 0000 0000 0004', 'brand': 'Mastercard', 'result': 'Succes'},
        ],
    })


@login_required
def card_return(request, booking_ref):
    """
    URL de retour apres paiement CinetPay (appele apres le checkout).
    En production : CinetPay redirige ici avec des parametres de resultat.
    """
    booking    = _get_booking(request, booking_ref)
    payment_id = request.session.get('card_payment_id')
    card_number= request.POST.get('card_number', '').replace(' ', '')
    payment    = get_object_or_404(Payment, id=payment_id, booking=booking)
    cp_tx      = payment.cinetpay_detail

    result = cinetpay_simulator.verify_payment(booking.reference, card_number)

    if result['code'] == '00':
        cp_tx.cinetpay_status  = 'ACCEPTED'
        cp_tx.card_last4       = card_number[-4:] if len(card_number) >= 4 else '****'
        cp_tx.card_brand       = 'VISA' if card_number.startswith('4') else 'MASTERCARD'
        cp_tx.notify_data      = result
        cp_tx.save()
        _confirm_booking(booking, payment)
        request.session.pop('card_payment_id', None)
        messages.success(request, "Paiement par carte confirme !")
        return redirect('bookings:confirmation', ref=booking.reference)
    else:
        cp_tx.cinetpay_status = 'REFUSED'
        cp_tx.notify_data     = result
        cp_tx.save()
        _fail_payment(payment, result['message'])
        messages.error(request, f"Paiement refuse : {result['message']}")
        return redirect('payments:choose', booking_ref=booking_ref)


@csrf_exempt
def card_notify(request, booking_ref):
    """Webhook CinetPay (notification serveur). En production : verifier la signature."""
    return HttpResponse('OK', status=200)


# ═══════════════════════════════════════════════════════════════════════════════
# PAGE CHOIX PAIEMENT (redirect depuis booking step3)
# ═══════════════════════════════════════════════════════════════════════════════

@login_required
def payment_choose(request, booking_ref):
    """
    Page de choix de methode de paiement si le client veut en changer.
    Utilisee apres un echec de paiement.
    """
    booking = _get_booking(request, booking_ref)
    return render(request, 'payments/choose.html', {'booking': booking})


# ═══════════════════════════════════════════════════════════════════════════════
# HISTORIQUE PAIEMENTS
# ═══════════════════════════════════════════════════════════════════════════════

@login_required
def payment_history(request):
    """Historique des paiements de l'utilisateur connecte."""
    payments = Payment.objects.filter(
        payer=request.user
    ).select_related('booking__room__property').order_by('-created_at')

    return render(request, 'payments/history.html', {'payments': payments})