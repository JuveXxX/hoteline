"""
bookings/utils.py
Logique metier : calcul des prix, verification disponibilite,
generation reference, QR code.
"""

import datetime
from decimal import Decimal


# ─── Verification disponibilite ───────────────────────────────────────────────

def is_room_available(room, check_in, check_out, exclude_booking_id=None):
    """
    Verifie si une chambre est disponible sur la periode donnee.
    Retourne (True, None) si disponible, (False, raison) sinon.
    """
    from .models import Booking
    from properties.models import RoomAvailability

    if not room.is_available:
        return False, "Cette chambre n'est plus disponible."

    if check_in >= check_out:
        return False, "La date de depart doit etre apres la date d'arrivee."

    if check_in < datetime.date.today():
        return False, "La date d'arrivee ne peut pas etre dans le passe."

    # Verifier les reservations existantes
    bookings_qs = Booking.objects.filter(
        room=room,
        status__in=['PENDING', 'CONFIRMED', 'CHECKED_IN'],
        check_in__lt=check_out,
        check_out__gt=check_in,
    )
    if exclude_booking_id:
        bookings_qs = bookings_qs.exclude(id=exclude_booking_id)

    if bookings_qs.exists():
        return False, "Cette chambre est deja reservee pour ces dates."

    # Verifier les blocages manuels
    blocked = RoomAvailability.objects.filter(
        room=room,
        is_blocked=True,
        start_date__lt=check_out,
        end_date__gt=check_in,
    )
    if blocked.exists():
        reason = blocked.first().get_block_reason_display()
        return False, f"Cette chambre est indisponible sur cette periode ({reason})."

    return True, None


def get_available_count(room, check_in, check_out):
    """
    Retourne le nombre d'unites encore disponibles pour la chambre sur la periode.
    (utile quand room.quantity > 1)
    """
    from .models import Booking
    booked_count = Booking.objects.filter(
        room=room,
        status__in=['PENDING', 'CONFIRMED', 'CHECKED_IN'],
        check_in__lt=check_out,
        check_out__gt=check_in,
    ).count()
    return max(0, room.quantity - booked_count)


# ─── Calcul du prix ───────────────────────────────────────────────────────────

def calculate_booking_price(room, check_in, check_out, adults=1, children=0):
    """
    Calcule le detail du prix d'une reservation.
    Retourne un dict avec tous les montants en XAF.
    """
    TVA_RATE = Decimal('0.185')  # 18.5% TVA Congo

    nights = (check_out - check_in).days
    if nights <= 0:
        return None

    # Prix par nuit selon les jours (semaine / week-end)
    subtotal = Decimal('0')
    price_detail = []

    current = check_in
    while current < check_out:
        is_weekend = current.weekday() >= 5  # Samedi=5, Dimanche=6
        price = room.price_weekend if (is_weekend and room.price_weekend) else room.price_per_night
        subtotal += Decimal(str(price))
        price_detail.append({
            'date':    current.strftime('%d/%m/%Y'),
            'weekday': current.strftime('%A'),
            'price':   price,
            'weekend': is_weekend,
        })
        current += datetime.timedelta(days=1)

    # Supplements personnes
    extra_adults   = max(0, adults - room.max_adults)
    extra_children = max(0, children - room.max_children) if room.max_children > 0 else 0

    extra_fees = (
        Decimal(str(room.extra_adult_fee))   * extra_adults +
        Decimal(str(room.extra_child_fee))   * extra_children +
        Decimal(str(room.cleaning_fee))
    )

    # TVA
    taxes = (subtotal + extra_fees) * TVA_RATE

    total = subtotal + extra_fees + taxes

    return {
        'nights':        nights,
        'price_per_night': room.price_per_night,
        'subtotal':      subtotal.quantize(Decimal('1')),
        'extra_fees':    extra_fees.quantize(Decimal('1')),
        'cleaning_fee':  Decimal(str(room.cleaning_fee)),
        'taxes':         taxes.quantize(Decimal('1')),
        'total':         total.quantize(Decimal('1')),
        'price_detail':  price_detail,
        'extra_adults':  extra_adults,
        'extra_children': extra_children,
    }


def apply_promo_code(code_str, subtotal, property_obj=None):
    """
    Valide et applique un code promo.
    Retourne (discount_amount, promo_obj, error_msg).
    """
    from .models import PromoCode

    try:
        promo = PromoCode.objects.get(code=code_str.upper())
    except PromoCode.DoesNotExist:
        return Decimal('0'), None, "Code promo invalide."

    if not promo.check_validity():
        return Decimal('0'), None, "Ce code promo est expire ou epuise."

    if promo.restricted_to and property_obj and promo.restricted_to != property_obj:
        return Decimal('0'), None, "Ce code promo n'est pas valable pour cet etablissement."

    if subtotal < Decimal(str(promo.min_amount)):
        return Decimal('0'), None, f"Montant minimum requis : {promo.min_amount} XAF."

    if promo.discount_type == 'PERCENTAGE':
        discount = (subtotal * Decimal(str(promo.discount_value)) / 100).quantize(Decimal('1'))
    else:
        discount = min(Decimal(str(promo.discount_value)), subtotal)

    return discount, promo, None


# ─── Generation QR code ───────────────────────────────────────────────────────

def generate_booking_qr(booking):
    """
    Genere un QR code pour la reservation.
    Retourne une chaine base64 (data URI) ou None si qrcode n'est pas installe.
    """
    try:
        import qrcode
        import io
        import base64

        data = (
            f"HotelCongo\n"
            f"Ref: {booking.reference}\n"
            f"Client: {booking.guest_full_name}\n"
            f"Hotel: {booking.room.property.name}\n"
            f"Chambre: {booking.room.name}\n"
            f"Arrivee: {booking.check_in.strftime('%d/%m/%Y')}\n"
            f"Depart: {booking.check_out.strftime('%d/%m/%Y')}\n"
            f"Nuits: {booking.nights}\n"
            f"Total: {booking.total_amount} XAF"
        )

        qr = qrcode.QRCode(version=1, box_size=6, border=2)
        qr.add_data(data)
        qr.make(fit=True)

        img = qr.make_image(fill_color='black', back_color='white')
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        b64 = base64.b64encode(buffer.getvalue()).decode()
        return f"data:image/png;base64,{b64}"

    except ImportError:
        return None