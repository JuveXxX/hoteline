
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


# ─── Manager utilisateur ───────────────────────────────────────────────────────

class UserManager(BaseUserManager):
    """Manager personnalisé : email comme identifiant principal."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError(_("L'adresse email est obligatoire."))
        email = self.normalize_email(email)
        extra_fields.setdefault('is_active', True)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', User.Role.ADMIN)
        return self.create_user(email, password, **extra_fields)


# ─── Modèle principal User ────────────────────────────────────────────────────

class User(AbstractBaseUser, PermissionsMixin):
    """
    Utilisateur de la plateforme HotelCongo.
    L'email remplace le username comme identifiant.
    """

    class Role(models.TextChoices):
        CLIENT   = 'CLIENT',   _('Client')
        HOTELIER = 'HOTELIER', _('Hôtelier')
        ADMIN    = 'ADMIN',    _('Administrateur')

    # ── Identité ──────────────────────────────────────────────────────────────
    email        = models.EmailField(_('email'), unique=True)
    first_name   = models.CharField(_('prénom'), max_length=100)
    last_name    = models.CharField(_('nom'), max_length=100)
    phone        = models.CharField(_('téléphone'), max_length=20, blank=True)
    avatar       = models.ImageField(_('photo de profil'), upload_to='avatars/', blank=True, null=True)

    # ── Rôle & statut ─────────────────────────────────────────────────────────
    role         = models.CharField(_('rôle'), max_length=10, choices=Role.choices, default=Role.CLIENT)
    is_active    = models.BooleanField(_('actif'), default=True)
    is_staff     = models.BooleanField(_('staff'), default=False)
    is_verified  = models.BooleanField(_('email vérifié'), default=False)

    # ── Dates ─────────────────────────────────────────────────────────────────
    date_joined  = models.DateTimeField(_('date d\'inscription'), default=timezone.now)
    last_login   = models.DateTimeField(_('dernière connexion'), blank=True, null=True)

    objects = UserManager()

    USERNAME_FIELD  = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    class Meta:
        verbose_name        = _('utilisateur')
        verbose_name_plural = _('utilisateurs')
        ordering            = ['-date_joined']

    def __str__(self):
        return f"{self.get_full_name()} <{self.email}>"

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self):
        return self.first_name

    @property
    def is_client(self):
        return self.role == self.Role.CLIENT

    @property
    def is_hotelier(self):
        return self.role == self.Role.HOTELIER

    @property
    def is_admin_user(self):
        return self.role == self.Role.ADMIN


# ─── Profil Client ────────────────────────────────────────────────────────────

class ClientProfile(models.Model):
    """Informations supplémentaires pour les clients voyageurs."""

    user             = models.OneToOneField(User, on_delete=models.CASCADE, related_name='client_profile')
    date_of_birth    = models.DateField(_('date de naissance'), blank=True, null=True)
    nationality      = models.CharField(_('nationalité'), max_length=100, blank=True)
    id_type          = models.CharField(
        _('type de pièce d\'identité'),
        max_length=20,
        choices=[
            ('CNI',        'Carte Nationale d\'Identité'),
            ('PASSPORT',   'Passeport'),
            ('SEJOUR',     'Titre de séjour'),
        ],
        blank=True
    )
    id_number        = models.CharField(_('numéro de pièce d\'identité'), max_length=50, blank=True)
    preferred_city   = models.CharField(_('ville préférée'), max_length=100, blank=True)
    newsletter       = models.BooleanField(_('abonné newsletter'), default=False)

    class Meta:
        verbose_name        = _('profil client')
        verbose_name_plural = _('profils clients')

    def __str__(self):
        return f"Profil client : {self.user.get_full_name()}"


# ─── Profil Hôtelier ──────────────────────────────────────────────────────────

class HotelierProfile(models.Model):
    """Informations supplémentaires pour les hôteliers / propriétaires."""

    class Status(models.TextChoices):
        PENDING  = 'PENDING',  _('En attente de validation')
        APPROVED = 'APPROVED', _('Approuvé')
        REJECTED = 'REJECTED', _('Rejeté')
        SUSPENDED= 'SUSPENDED',_('Suspendu')

    user             = models.OneToOneField(User, on_delete=models.CASCADE, related_name='hotelier_profile')

    # ── Entreprise ────────────────────────────────────────────────────────────
    company_name     = models.CharField(_('raison sociale'), max_length=200, blank=True)
    rccm_number      = models.CharField(_('numéro RCCM'), max_length=50, blank=True,
                                        help_text='Registre du Commerce et Crédit Mobilier')
    nif_number       = models.CharField(_('numéro NIF'), max_length=50, blank=True,
                                        help_text='Numéro d\'Identification Fiscale')
    company_address  = models.TextField(_('adresse de l\'entreprise'), blank=True)

    # ── Validation ────────────────────────────────────────────────────────────
    status           = models.CharField(_('statut'), max_length=10,
                                        choices=Status.choices, default=Status.PENDING)
    validated_at     = models.DateTimeField(_('validé le'), blank=True, null=True)
    validated_by     = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='validated_hoteliers'
    )
    rejection_reason = models.TextField(_('raison du rejet'), blank=True)

    # ── Finances ──────────────────────────────────────────────────────────────
    bank_name        = models.CharField(_('banque'), max_length=100, blank=True)
    bank_account     = models.CharField(_('numéro de compte'), max_length=50, blank=True)
    mtn_money_number = models.CharField(_('numéro MTN Money'), max_length=20, blank=True)
    airtel_money_num = models.CharField(_('numéro Airtel Money'), max_length=20, blank=True)

    # ── Stats ─────────────────────────────────────────────────────────────────
    commission_rate  = models.DecimalField(
        _('taux de commission (%)'), max_digits=5, decimal_places=2, default=10.00,
        help_text='Commission prélevée par la plateforme sur chaque réservation'
    )
    created_at       = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('profil hôtelier')
        verbose_name_plural = _('profils hôteliers')

    def __str__(self):
        return f"Hôtelier : {self.user.get_full_name()} ({self.get_status_display()})"

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED


# ─── Token de vérification email ──────────────────────────────────────────────

class EmailVerificationToken(models.Model):
    """Token à usage unique pour vérifier l'email d'un utilisateur."""

    user       = models.OneToOneField(User, on_delete=models.CASCADE, related_name='email_token')
    token      = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = _('token de vérification email')

    def __str__(self):
        return f"Token pour {self.user.email}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at


# ─── Token de réinitialisation mot de passe ───────────────────────────────────

class PasswordResetToken(models.Model):
    """Token à usage unique pour réinitialiser le mot de passe."""

    user       = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reset_tokens')
    token      = models.CharField(max_length=64, unique=True)
    is_used    = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = _('token de réinitialisation')

    def __str__(self):
        return f"Reset token pour {self.user.email}"

    @property
    def is_valid(self):
        return not self.is_used and timezone.now() <= self.expires_at