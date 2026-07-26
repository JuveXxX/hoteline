
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator
from django.conf import settings
import uuid


def generate_booking_reference():
    """Génère une référence unique style HCG-2024-XXXX."""
    from django.utils import timezone
    year = timezone.now().year
    uid  = uuid.uuid4().hex[:6].upper()
    return f"HCG-{year}-{uid}"


class Booking(models.Model):
    """
    Réservation complète d'une chambre ou d'un appartement.
    Cycle de vie : PENDING → CONFIRMED → CHECKED_IN → COMPLETED
                           ↘ CANCELLED
    """

    class Status(models.TextChoices):
        PENDING    = 'PENDING',    _('En attente')
        CONFIRMED  = 'CONFIRMED',  _('Confirmée')
        CHECKED_IN = 'CHECKED_IN', _('Arrivée enregistrée')
        COMPLETED  = 'COMPLETED',  _('Séjour terminé')
        CANCELLED  = 'CANCELLED',  _('Annulée')
        REFUNDED   = 'REFUNDED',   _('Remboursée')
        NO_SHOW    = 'NO_SHOW',    _('Non présenté')

    class CancellationReason(models.TextChoices):
        CLIENT_REQUEST   = 'CLIENT_REQUEST',   _('Demande du client')
        OWNER_REQUEST    = 'OWNER_REQUEST',     _('Annulation par l\'hôtelier')
        PAYMENT_FAILED   = 'PAYMENT_FAILED',   _('Échec de paiement')
        NO_AVAILABILITY  = 'NO_AVAILABILITY',  _('Plus disponible')
        OTHER            = 'OTHER',            _('Autre raison')

    # ── Référence ─────────────────────────────────────────────────────────────
    reference    = models.CharField(
        _('référence'), max_length=20, unique=True, default=generate_booking_reference
    )

    # ── Relations ─────────────────────────────────────────────────────────────
    client       = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='bookings', limit_choices_to={'role': 'CLIENT'}
    )
    room         = models.ForeignKey(
        'properties.Room', on_delete=models.PROTECT, related_name='bookings'
    )

    # ── Dates ─────────────────────────────────────────────────────────────────
    check_in     = models.DateField(_('date d\'arrivée'))
    check_out    = models.DateField(_('date de départ'))
    nights       = models.PositiveIntegerField(_('nombre de nuits'), default=1)

    # ── Occupants ─────────────────────────────────────────────────────────────
    adults       = models.PositiveIntegerField(_('nombre d\'adultes'), default=1,
                                               validators=[MinValueValidator(1)])
    children     = models.PositiveIntegerField(_('nombre d\'enfants'), default=0)

    # ── Informations du client (snapshot au moment de la réservation) ─────────
    guest_first_name = models.CharField(_('prénom'), max_length=100)
    guest_last_name  = models.CharField(_('nom'), max_length=100)
    guest_email      = models.EmailField(_('email'))
    guest_phone      = models.CharField(_('téléphone'), max_length=20)
    guest_id_type    = models.CharField(_('type de pièce d\'identité'), max_length=20, blank=True)
    guest_id_number  = models.CharField(_('numéro de pièce d\'identité'), max_length=50, blank=True)
    special_requests = models.TextField(_('demandes spéciales'), blank=True)

    # ── Tarification (en XAF) ─────────────────────────────────────────────────
    price_per_night  = models.DecimalField(_('prix par nuit (XAF)'), max_digits=10, decimal_places=0)
    subtotal         = models.DecimalField(_('sous-total (XAF)'), max_digits=12, decimal_places=0)
    extra_fees       = models.DecimalField(_('frais supplémentaires (XAF)'), max_digits=10,
                                            decimal_places=0, default=0)
    cleaning_fee     = models.DecimalField(_('frais de ménage (XAF)'), max_digits=10,
                                            decimal_places=0, default=0)
    taxes            = models.DecimalField(_('taxes (XAF)'), max_digits=10,
                                            decimal_places=0, default=0,
                                            help_text='TVA et autres taxes applicables')
    discount_amount  = models.DecimalField(_('remise (XAF)'), max_digits=10,
                                            decimal_places=0, default=0)
    total_amount     = models.DecimalField(_('montant total (XAF)'), max_digits=12, decimal_places=0)

    # ── Statut ────────────────────────────────────────────────────────────────
    status           = models.CharField(_('statut'), max_length=15,
                                         choices=Status.choices, default=Status.PENDING)

    # ── Annulation ────────────────────────────────────────────────────────────
    cancelled_at     = models.DateTimeField(_('annulée le'), blank=True, null=True)
    cancelled_by     = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='cancelled_bookings'
    )
    cancellation_reason = models.CharField(_('raison annulation'), max_length=20,
                                            choices=CancellationReason.choices, blank=True)
    cancellation_notes  = models.TextField(_('notes annulation'), blank=True)

    # ── Métadonnées ───────────────────────────────────────────────────────────
    source       = models.CharField(
        _('source'), max_length=20,
        choices=[
            ('WEB',    'Site web'),
            ('MOBILE', 'Application mobile'),
            ('PHONE',  'Réservation téléphonique'),
            ('DIRECT', 'En personne'),
        ],
        default='WEB'
    )
    notes        = models.TextField(_('notes internes'), blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = _('réservation')
        verbose_name_plural = _('réservations')
        ordering            = ['-created_at']
        indexes             = [
            models.Index(fields=['reference']),
            models.Index(fields=['client', 'status']),
            models.Index(fields=['room', 'check_in', 'check_out']),
            models.Index(fields=['status', 'check_in']),
        ]

    def __str__(self):
        return f"{self.reference} — {self.guest_first_name} {self.guest_last_name} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        # Calcul automatique du nombre de nuits
        if self.check_in and self.check_out:
            delta = self.check_out - self.check_in
            self.nights = delta.days
        super().save(*args, **kwargs)

    @property
    def guest_full_name(self):
        return f"{self.guest_first_name} {self.guest_last_name}"

    @property
    def is_cancellable(self):
        """Une réservation est annulable si elle n'a pas encore commencé."""
        from django.utils import timezone
        return (
            self.status in [self.Status.PENDING, self.Status.CONFIRMED]
            and self.check_in > timezone.now().date()
        )

    @property
    def payment_status(self):
        """Retourne le statut du paiement associé."""
        payment = self.payments.filter(status='SUCCESS').first()
        if payment:
            return 'PAID'
        payment = self.payments.filter(status='PENDING').first()
        if payment:
            return 'PENDING'
        return 'UNPAID'


class BookingHistory(models.Model):
    """
    Journal de toutes les modifications d'une réservation.
    Traçabilité complète pour résoudre les litiges.
    """

    booking    = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True
    )
    old_status = models.CharField(_('ancien statut'), max_length=15, blank=True)
    new_status = models.CharField(_('nouveau statut'), max_length=15, blank=True)
    action     = models.CharField(_('action'), max_length=100)
    notes      = models.TextField(_('notes'), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('historique réservation')
        verbose_name_plural = _('historiques réservations')
        ordering            = ['-created_at']

    def __str__(self):
        return f"{self.booking.reference} — {self.action}"


class PromoCode(models.Model):
    """Code promotionnel applicable à une réservation."""

    class DiscountType(models.TextChoices):
        PERCENTAGE = 'PERCENTAGE', _('Pourcentage')
        FIXED      = 'FIXED',      _('Montant fixe (XAF)')

    code             = models.CharField(_('code'), max_length=20, unique=True)
    description      = models.CharField(_('description'), max_length=200, blank=True)
    discount_type    = models.CharField(_('type de remise'), max_length=15,
                                         choices=DiscountType.choices, default=DiscountType.PERCENTAGE)
    discount_value   = models.DecimalField(_('valeur de la remise'), max_digits=10, decimal_places=2)
    min_amount       = models.DecimalField(_('montant minimum (XAF)'), max_digits=10,
                                            decimal_places=0, default=0)
    max_uses         = models.PositiveIntegerField(_('utilisations maximum'), default=0,
                                                   help_text='0 = illimité')
    current_uses     = models.PositiveIntegerField(_('utilisations actuelles'), default=0)
    valid_from       = models.DateField(_('valide du'))
    valid_until      = models.DateField(_('valide jusqu\'au'))
    is_active        = models.BooleanField(_('actif'), default=True)

    # Restriction optionnelle à un établissement
    restricted_to         = models.ForeignKey(
        'properties.Property', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='promo_codes'
    )
    created_at       = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('code promo')
        verbose_name_plural = _('codes promo')

    def __str__(self):
        return f"{self.code} ({self.discount_value}{'%' if self.discount_type == 'PERCENTAGE' else ' XAF'})"

    @property
    def check_validity(self):
        from django.utils import timezone
        today = timezone.now().date()
        uses_ok = (self.max_uses == 0) or (self.current_uses < self.max_uses)
        return self.is_active and self.valid_from <= today <= self.valid_until and uses_ok