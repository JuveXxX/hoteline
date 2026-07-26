
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
import uuid


def generate_transaction_id():
    """Identifiant unique de transaction."""
    return uuid.uuid4().hex.upper()


class Payment(models.Model):
    """
    Paiement principal associé à une réservation.
    Un paiement peut avoir plusieurs tentatives (PaymentAttempt).
    """

    class Method(models.TextChoices):
        MTN_MONEY    = 'MTN_MONEY',    _('MTN Mobile Money')
        AIRTEL_MONEY = 'AIRTEL_MONEY', _('Airtel Money')
        PAYPAL       = 'PAYPAL',       _('PayPal')
        CARD         = 'CARD',         _('Carte bancaire')
        ON_SITE      = 'ON_SITE',      _('Paiement sur place')

    class Status(models.TextChoices):
        PENDING   = 'PENDING',   _('En attente')
        INITIATED = 'INITIATED', _('Initié')
        SUCCESS   = 'SUCCESS',   _('Succès')
        FAILED    = 'FAILED',    _('Échoué')
        CANCELLED = 'CANCELLED', _('Annulé')
        REFUNDED  = 'REFUNDED',  _('Remboursé')
        PARTIAL   = 'PARTIAL',   _('Remboursé partiellement')

    class Currency(models.TextChoices):
        XAF = 'XAF', _('Franc CFA (XAF)')
        USD = 'USD', _('Dollar américain (USD)')
        EUR = 'EUR', _('Euro (EUR)')

    # ── Relations ─────────────────────────────────────────────────────────────
    booking      = models.ForeignKey(
        'bookings.Booking', on_delete=models.PROTECT, related_name='payments'
    )
    payer        = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='payments'
    )

    # ── Identifiants ──────────────────────────────────────────────────────────
    transaction_id    = models.CharField(_('ID transaction interne'), max_length=64,
                                          unique=True, default=generate_transaction_id)
    external_ref      = models.CharField(_('référence externe (opérateur)'), max_length=200,
                                          blank=True, help_text='ID retourné par MTN, Airtel, PayPal…')

    # ── Méthode & montant ─────────────────────────────────────────────────────
    method       = models.CharField(_('méthode'), max_length=15, choices=Method.choices)
    currency     = models.CharField(_('devise'), max_length=3,
                                     choices=Currency.choices, default=Currency.XAF)
    amount       = models.DecimalField(_('montant'), max_digits=12, decimal_places=2)
    amount_xaf   = models.DecimalField(_('montant en XAF'), max_digits=12, decimal_places=0,
                                        help_text='Montant converti en XAF pour uniformiser')

    # ── Taux de change (si devise différente de XAF) ───────────────────────────
    exchange_rate = models.DecimalField(_('taux de change'), max_digits=10, decimal_places=4,
                                         default=1.0000)

    # ── Statut ────────────────────────────────────────────────────────────────
    status        = models.CharField(_('statut'), max_length=10,
                                      choices=Status.choices, default=Status.PENDING)

    # ── Téléphone (Mobile Money) ───────────────────────────────────────────────
    payer_phone   = models.CharField(_('numéro Mobile Money'), max_length=20, blank=True,
                                      help_text='Numéro utilisé pour MTN/Airtel (+242XXXXXXXXX)')

    # ── Remboursement ─────────────────────────────────────────────────────────
    refunded_amount = models.DecimalField(_('montant remboursé'), max_digits=12,
                                           decimal_places=2, default=0)
    refund_reason   = models.TextField(_('motif du remboursement'), blank=True)
    refunded_at     = models.DateTimeField(_('remboursé le'), blank=True, null=True)

    # ── Paiement sur place ────────────────────────────────────────────────────
    on_site_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='confirmed_payments',
        help_text='Employé de l\'hôtel qui a encaissé le paiement'
    )
    on_site_receipt_number = models.CharField(_('numéro de reçu'), max_length=50, blank=True)

    # ── Métadonnées ───────────────────────────────────────────────────────────
    ip_address    = models.GenericIPAddressField(_('adresse IP'), blank=True, null=True)
    user_agent    = models.TextField(_('user agent'), blank=True)
    notes         = models.TextField(_('notes'), blank=True)
    created_at    = models.DateTimeField(auto_now_add=True)
    updated_at    = models.DateTimeField(auto_now=True)
    completed_at  = models.DateTimeField(_('complété le'), blank=True, null=True)

    class Meta:
        verbose_name        = _('paiement')
        verbose_name_plural = _('paiements')
        ordering            = ['-created_at']
        indexes             = [
            models.Index(fields=['transaction_id']),
            models.Index(fields=['external_ref']),
            models.Index(fields=['booking', 'status']),
            models.Index(fields=['method', 'status']),
        ]

    def __str__(self):
        return (
            f"{self.transaction_id} — {self.get_method_display()} "
            f"{self.amount} {self.currency} ({self.get_status_display()})"
        )

    @property
    def is_successful(self):
        return self.status == self.Status.SUCCESS

    @property
    def is_mobile_money(self):
        return self.method in [self.Method.MTN_MONEY, self.Method.AIRTEL_MONEY]


class PaymentAttempt(models.Model):
    """
    Chaque tentative de paiement pour un Payment donné.
    Permet de tracer les échecs et de rejouer sans créer un nouveau Payment.
    """

    class Result(models.TextChoices):
        SUCCESS = 'SUCCESS', _('Succès')
        FAILED  = 'FAILED',  _('Échec')
        TIMEOUT = 'TIMEOUT', _('Délai dépassé')
        PENDING = 'PENDING', _('En attente (callback)')

    payment      = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='attempts')
    attempt_number = models.PositiveIntegerField(_('tentative n°'), default=1)
    result       = models.CharField(_('résultat'), max_length=10,
                                     choices=Result.choices, default=Result.PENDING)

    # Données brutes envoyées à l'API de paiement
    request_data = models.JSONField(_('données de la requête'), default=dict, blank=True)
    # Réponse brute de l'API
    response_data= models.JSONField(_('données de la réponse'), default=dict, blank=True)

    error_code   = models.CharField(_('code d\'erreur'), max_length=50, blank=True)
    error_message= models.TextField(_('message d\'erreur'), blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('tentative de paiement')
        verbose_name_plural = _('tentatives de paiement')
        ordering            = ['-created_at']
        unique_together     = [['payment', 'attempt_number']]

    def __str__(self):
        return f"Tentative {self.attempt_number} — {self.payment.transaction_id} ({self.get_result_display()})"


class MobileMoneyTransaction(models.Model):
    """
    Détails spécifiques aux transactions Mobile Money (MTN / Airtel).
    Stocke les informations retournées par les APIs USSD.
    """

    class Operator(models.TextChoices):
        MTN    = 'MTN',    'MTN Mobile Money'
        AIRTEL = 'AIRTEL', 'Airtel Money'

    payment          = models.OneToOneField(
        Payment, on_delete=models.CASCADE, related_name='mobile_money_detail'
    )
    operator         = models.CharField(_('opérateur'), max_length=10, choices=Operator.choices)

    # Numéros
    payer_msisdn     = models.CharField(_('MSISDN payeur'), max_length=20,
                                         help_text='Numéro au format international : +242XXXXXXXXX')

    # Identifiants opérateurs
    financial_tx_id  = models.CharField(_('financial transaction ID'), max_length=200, blank=True,
                                         help_text='ID financier retourné par l\'opérateur')
    external_id      = models.CharField(_('external ID'), max_length=200, blank=True)

    # Statut USSD
    ussd_status      = models.CharField(_('statut USSD'), max_length=50, blank=True,
                                         help_text='SUCCESSFUL, FAILED, PENDING…')
    reason           = models.CharField(_('raison'), max_length=200, blank=True)

    # Callback / Webhook
    webhook_received = models.BooleanField(_('webhook reçu'), default=False)
    webhook_data     = models.JSONField(_('données webhook'), default=dict, blank=True)
    webhook_at       = models.DateTimeField(_('webhook reçu le'), blank=True, null=True)

    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = _('transaction Mobile Money')
        verbose_name_plural = _('transactions Mobile Money')

    def __str__(self):
        return f"{self.get_operator_display()} — {self.payer_msisdn} ({self.ussd_status})"


class PayPalTransaction(models.Model):
    """Détails spécifiques aux paiements PayPal."""

    payment          = models.OneToOneField(
        Payment, on_delete=models.CASCADE, related_name='paypal_detail'
    )
    paypal_order_id  = models.CharField(_('PayPal Order ID'), max_length=100, blank=True)
    paypal_payer_id  = models.CharField(_('PayPal Payer ID'), max_length=100, blank=True)
    paypal_payer_email = models.EmailField(_('email PayPal du payeur'), blank=True)
    capture_id       = models.CharField(_('Capture ID'), max_length=100, blank=True)
    paypal_status    = models.CharField(_('statut PayPal'), max_length=50, blank=True)
    ipn_data         = models.JSONField(_('données IPN'), default=dict, blank=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _('transaction PayPal')

    def __str__(self):
        return f"PayPal {self.paypal_order_id} ({self.paypal_status})"


class CinetPayTransaction(models.Model):
    """Détails spécifiques aux paiements par carte via CinetPay."""

    payment          = models.OneToOneField(
        Payment, on_delete=models.CASCADE, related_name='cinetpay_detail'
    )
    cinetpay_transaction_id = models.CharField(_('CinetPay Transaction ID'), max_length=100, blank=True)
    payment_token    = models.CharField(_('payment token'), max_length=200, blank=True)
    payment_url      = models.URLField(_('URL de paiement'), blank=True)
    cinetpay_status  = models.CharField(_('statut CinetPay'), max_length=50, blank=True)
    card_last4       = models.CharField(_('4 derniers chiffres carte'), max_length=4, blank=True)
    card_brand       = models.CharField(_('marque carte'), max_length=20, blank=True,
                                         help_text='VISA, MASTERCARD…')
    notify_data      = models.JSONField(_('données de notification'), default=dict, blank=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _('transaction CinetPay')

    def __str__(self):
        return f"CinetPay {self.cinetpay_transaction_id} ({self.cinetpay_status})"


class Refund(models.Model):
    """Remboursement d'un paiement."""

    class Status(models.TextChoices):
        PENDING   = 'PENDING',   _('En attente')
        PROCESSED = 'PROCESSED', _('Traité')
        FAILED    = 'FAILED',    _('Échoué')

    payment       = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name='refunds')
    requested_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='refund_requests'
    )
    amount        = models.DecimalField(_('montant remboursé'), max_digits=12, decimal_places=2)
    reason        = models.TextField(_('motif'))
    status        = models.CharField(_('statut'), max_length=10,
                                      choices=Status.choices, default=Status.PENDING)
    processed_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='processed_refunds'
    )
    processed_at  = models.DateTimeField(_('traité le'), blank=True, null=True)
    external_ref  = models.CharField(_('référence externe'), max_length=200, blank=True)
    notes         = models.TextField(_('notes'), blank=True)
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('remboursement')
        verbose_name_plural = _('remboursements')
        ordering            = ['-created_at']

    def __str__(self):
        return f"Remboursement {self.amount} XAF — {self.payment.transaction_id} ({self.get_status_display()})"