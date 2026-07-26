
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator, MaxValueValidator
from django.conf import settings


# ─── Constantes ────────────────────────────────────────────────────────────────

CONGO_CITIES = [
    ('Brazzaville',  'Brazzaville'),
    ('Pointe-Noire', 'Pointe-Noire'),
    ('Dolisie',      'Dolisie'),
    ('Nkayi',        'Nkayi'),
    ('Impfondo',     'Impfondo'),
    ('Ouesso',       'Ouesso'),
    ('Madingou',     'Madingou'),
    ('Sibiti',       'Sibiti'),
    ('Mossendjo',    'Mossendjo'),
    ('Gamboma',      'Gamboma'),
    ('Autre',        'Autre'),
]


# ─── Équipements (Amenity) ────────────────────────────────────────────────────

class Amenity(models.Model):
    """Équipement ou service proposé (WiFi, Piscine, Clim, Parking…)."""

    class Category(models.TextChoices):
        GENERAL    = 'GENERAL',    _('Général')
        ROOM       = 'ROOM',       _('Chambre')
        BATHROOM   = 'BATHROOM',   _('Salle de bain')
        KITCHEN    = 'KITCHEN',    _('Cuisine')
        OUTDOOR    = 'OUTDOOR',    _('Extérieur')
        SERVICES   = 'SERVICES',   _('Services')
        SECURITY   = 'SECURITY',   _('Sécurité')
        TRANSPORT  = 'TRANSPORT',  _('Transport')

    name     = models.CharField(_('nom'), max_length=100, unique=True)
    icon     = models.CharField(_('icône Bootstrap'), max_length=50, blank=True,
                                 help_text='ex: bi-wifi, bi-car-front, bi-thermometer')
    category = models.CharField(_('catégorie'), max_length=15,
                                 choices=Category.choices, default=Category.GENERAL)

    class Meta:
        verbose_name        = _('équipement')
        verbose_name_plural = _('équipements')
        ordering            = ['category', 'name']

    def __str__(self):
        return self.name


# ─── Établissement (Property) ─────────────────────────────────────────────────

class Property(models.Model):
    """
    Établissement d'hébergement : hôtel ou appartement.
    Appartient à un hôtelier.
    """

    class PropertyType(models.TextChoices):
        HOTEL      = 'HOTEL',      _('Hôtel')
        APARTMENT  = 'APARTMENT',  _('Appartement')
        VILLA      = 'VILLA',      _('Villa')
        RESIDENCE  = 'RESIDENCE',  _('Résidence')
        GUESTHOUSE = 'GUESTHOUSE', _('Maison d\'hôtes')

    class StarRating(models.IntegerChoices):
        UNRATED = 0, _('Non classé')
        ONE     = 1, _('1 étoile')
        TWO     = 2, _('2 étoiles')
        THREE   = 3, _('3 étoiles')
        FOUR    = 4, _('4 étoiles')
        FIVE    = 5, _('5 étoiles')

    class Status(models.TextChoices):
        DRAFT     = 'DRAFT',     _('Brouillon')
        PENDING   = 'PENDING',   _('En attente de validation')
        ACTIVE    = 'ACTIVE',    _('Actif')
        INACTIVE  = 'INACTIVE',  _('Inactif')
        SUSPENDED = 'SUSPENDED', _('Suspendu')

    # ── Propriétaire ──────────────────────────────────────────────────────────
    owner        = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='properties', limit_choices_to={'role': 'HOTELIER'}
    )

    # ── Informations de base ──────────────────────────────────────────────────
    name         = models.CharField(_('nom de l\'établissement'), max_length=200)
    slug         = models.SlugField(_('slug'), max_length=220, unique=True)
    property_type= models.CharField(_('type'), max_length=15,
                                     choices=PropertyType.choices, default=PropertyType.HOTEL)
    stars        = models.IntegerField(_('étoiles'), choices=StarRating.choices, default=StarRating.UNRATED)
    description  = models.TextField(_('description'))
    short_desc   = models.CharField(_('description courte'), max_length=300, blank=True)

    # ── Localisation ──────────────────────────────────────────────────────────
    city         = models.CharField(_('ville'), max_length=100, choices=CONGO_CITIES)
    neighborhood = models.CharField(_('quartier'), max_length=150, blank=True)
    address      = models.TextField(_('adresse complète'))
    latitude     = models.DecimalField(_('latitude'), max_digits=9, decimal_places=6,
                                        blank=True, null=True)
    longitude    = models.DecimalField(_('longitude'), max_digits=9, decimal_places=6,
                                        blank=True, null=True)

    # ── Contact ───────────────────────────────────────────────────────────────
    phone        = models.CharField(_('téléphone'), max_length=20, blank=True)
    phone_alt    = models.CharField(_('téléphone alternatif'), max_length=20, blank=True)
    email        = models.EmailField(_('email'), blank=True)
    website      = models.URLField(_('site web'), blank=True)

    # ── Politiques ────────────────────────────────────────────────────────────
    check_in_time  = models.TimeField(_('heure d\'arrivée'), default='14:00')
    check_out_time = models.TimeField(_('heure de départ'), default='12:00')
    min_stay       = models.PositiveIntegerField(_('séjour minimum (nuits)'), default=1)
    cancellation_policy = models.TextField(_('politique d\'annulation'), blank=True)

    # ── Équipements ───────────────────────────────────────────────────────────
    amenities    = models.ManyToManyField(Amenity, blank=True, verbose_name=_('équipements'))

    # ── Statut & gestion ─────────────────────────────────────────────────────
    status       = models.CharField(_('statut'), max_length=10,
                                     choices=Status.choices, default=Status.DRAFT)
    is_featured  = models.BooleanField(_('mise en avant'), default=False)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = _('établissement')
        verbose_name_plural = _('établissements')
        ordering            = ['-is_featured', '-created_at']

    def __str__(self):
        return f"{self.name} ({self.city})"

    def get_main_photo(self):
        return self.photos.filter(is_main=True).first() or self.photos.first()

    def get_average_rating(self):
        reviews = self.reviews.filter(is_approved=True)
        if not reviews.exists():
            return None
        return round(sum(r.rating for r in reviews) / reviews.count(), 1)

    def get_min_price(self):
        rooms = self.rooms.filter(is_available=True)
        if not rooms.exists():
            return None
        return rooms.order_by('price_per_night').first().price_per_night

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE


# ─── Photo d'établissement ────────────────────────────────────────────────────

class PropertyPhoto(models.Model):
    """Photos d'un établissement. Une seule peut être photo principale."""

    property  = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='photos')
    image     = models.ImageField(_('image'), upload_to='properties/photos/')
    caption   = models.CharField(_('légende'), max_length=200, blank=True)
    is_main   = models.BooleanField(_('photo principale'), default=False)
    order     = models.PositiveIntegerField(_('ordre'), default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('photo')
        verbose_name_plural = _('photos')
        ordering            = ['order', '-uploaded_at']

    def __str__(self):
        return f"Photo de {self.property.name} (principal={self.is_main})"

    def save(self, *args, **kwargs):
        # Une seule photo principale par établissement
        if self.is_main:
            PropertyPhoto.objects.filter(
                property=self.property, is_main=True
            ).exclude(pk=self.pk).update(is_main=False)
        super().save(*args, **kwargs)


# ─── Chambre / Unité (Room) ───────────────────────────────────────────────────

class Room(models.Model):
    """
    Chambre d'hôtel ou unité d'appartement.
    Rattachée à un établissement (Property).
    """

    class RoomType(models.TextChoices):
        STANDARD   = 'STANDARD',   _('Standard')
        SUPERIOR   = 'SUPERIOR',   _('Supérieure')
        DELUXE     = 'DELUXE',     _('Deluxe')
        SUITE      = 'SUITE',      _('Suite')
        EXECUTIVE  = 'EXECUTIVE',  _('Exécutive')
        FAMILY     = 'FAMILY',     _('Familiale')
        STUDIO     = 'STUDIO',     _('Studio')
        T1         = 'T1',         _('T1 (1 pièce)')
        T2         = 'T2',         _('T2 (2 pièces)')
        T3         = 'T3',         _('T3 (3 pièces)')
        T4         = 'T4',         _('T4+ (4 pièces et plus)')

    class BedType(models.TextChoices):
        SINGLE    = 'SINGLE',    _('Lit simple')
        DOUBLE    = 'DOUBLE',    _('Lit double')
        QUEEN     = 'QUEEN',     _('Lit queen')
        KING      = 'KING',      _('Lit king')
        TWIN      = 'TWIN',      _('Lits jumeaux')
        BUNK      = 'BUNK',      _('Lits superposés')
        SOFA_BED  = 'SOFA_BED',  _('Canapé-lit')

    # ── Relations ─────────────────────────────────────────────────────────────
    property      = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='rooms')
    amenities     = models.ManyToManyField(Amenity, blank=True, verbose_name=_('équipements chambre'))

    # ── Identité ──────────────────────────────────────────────────────────────
    name          = models.CharField(_('nom / numéro'), max_length=100,
                                      help_text='ex: Chambre 101, Suite Présidentielle')
    room_type     = models.CharField(_('type'), max_length=15,
                                      choices=RoomType.choices, default=RoomType.STANDARD)
    floor         = models.IntegerField(_('étage'), default=0)
    room_number   = models.CharField(_('numéro de chambre'), max_length=10, blank=True)

    # ── Capacité ──────────────────────────────────────────────────────────────
    max_adults    = models.PositiveIntegerField(_('adultes max'), default=2,
                                                validators=[MinValueValidator(1), MaxValueValidator(20)])
    max_children  = models.PositiveIntegerField(_('enfants max'), default=1,
                                                validators=[MaxValueValidator(10)])
    bed_type      = models.CharField(_('type de lit'), max_length=15,
                                      choices=BedType.choices, default=BedType.DOUBLE)
    beds_count    = models.PositiveIntegerField(_('nombre de lits'), default=1)
    size_sqm      = models.DecimalField(_('superficie (m²)'), max_digits=6, decimal_places=1,
                                         blank=True, null=True)

    # ── Tarifs (en XAF - Franc CFA) ───────────────────────────────────────────
    price_per_night    = models.DecimalField(_('prix par nuit (XAF)'), max_digits=10, decimal_places=0)
    price_weekend      = models.DecimalField(_('prix week-end (XAF)'), max_digits=10, decimal_places=0,
                                              blank=True, null=True,
                                              help_text='Laisser vide = même prix que la semaine')
    price_monthly      = models.DecimalField(_('tarif mensuel (XAF)'), max_digits=12, decimal_places=0,
                                              blank=True, null=True,
                                              help_text='Pour les appartements longue durée')
    extra_adult_fee    = models.DecimalField(_('supplément par adulte supplémentaire (XAF)'),
                                              max_digits=8, decimal_places=0, default=0)
    extra_child_fee    = models.DecimalField(_('supplément par enfant (XAF)'),
                                              max_digits=8, decimal_places=0, default=0)
    cleaning_fee       = models.DecimalField(_('frais de ménage (XAF)'), max_digits=8,
                                              decimal_places=0, default=0)

    # ── Description ───────────────────────────────────────────────────────────
    description   = models.TextField(_('description'), blank=True)

    # ── Disponibilité ─────────────────────────────────────────────────────────
    is_available  = models.BooleanField(_('disponible'), default=True)
    quantity      = models.PositiveIntegerField(
        _('nombre d\'unités identiques'), default=1,
        help_text='Si vous avez plusieurs chambres identiques'
    )

    # ── Métadonnées ───────────────────────────────────────────────────────────
    created_at    = models.DateTimeField(auto_now_add=True)
    updated_at    = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = _('chambre')
        verbose_name_plural = _('chambres')
        ordering            = ['property', 'room_type', 'price_per_night']

    def __str__(self):
        return f"{self.name} — {self.property.name} ({self.get_room_type_display()})"

    def get_effective_price(self, date=None):
        """Retourne le prix applicable selon le jour de la semaine."""
        import datetime
        if date is None:
            date = datetime.date.today()
        if date.weekday() >= 5 and self.price_weekend:  # Samedi=5, Dimanche=6
            return self.price_weekend
        return self.price_per_night

    def get_main_photo(self):
        return self.room_photos.filter(is_main=True).first() or self.room_photos.first()


# ─── Photo de chambre ─────────────────────────────────────────────────────────

class RoomPhoto(models.Model):
    """Photos d'une chambre."""

    room      = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='room_photos')
    image     = models.ImageField(_('image'), upload_to='properties/rooms/')
    caption   = models.CharField(_('légende'), max_length=200, blank=True)
    is_main   = models.BooleanField(_('photo principale'), default=False)
    order     = models.PositiveIntegerField(_('ordre'), default=0)

    class Meta:
        verbose_name        = _('photo de chambre')
        verbose_name_plural = _('photos de chambre')
        ordering            = ['order']

    def __str__(self):
        return f"Photo : {self.room.name}"

    def save(self, *args, **kwargs):
        if self.is_main:
            RoomPhoto.objects.filter(
                room=self.room, is_main=True
            ).exclude(pk=self.pk).update(is_main=False)
        super().save(*args, **kwargs)


# ─── Disponibilité (calendrier) ───────────────────────────────────────────────

class RoomAvailability(models.Model):
    """
    Règles de disponibilité / blocage d'une chambre sur une période.
    Permet à l'hôtelier de bloquer des dates (nettoyage, maintenance, etc.)
    ou de définir des tarifs spéciaux.
    """

    class BlockReason(models.TextChoices):
        BOOKED      = 'BOOKED',      _('Réservé')
        MAINTENANCE = 'MAINTENANCE', _('Maintenance')
        CLEANING    = 'CLEANING',    _('Nettoyage')
        OWNER_USE   = 'OWNER_USE',   _('Usage propriétaire')
        OTHER       = 'OTHER',       _('Autre')

    room         = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='availability_rules')
    start_date   = models.DateField(_('date de début'))
    end_date     = models.DateField(_('date de fin'))
    is_blocked   = models.BooleanField(_('bloqué'), default=False)
    block_reason = models.CharField(_('raison du blocage'), max_length=15,
                                     choices=BlockReason.choices, blank=True)
    custom_price = models.DecimalField(_('prix spécial (XAF)'), max_digits=10,
                                        decimal_places=0, blank=True, null=True,
                                        help_text='Surcharge le prix normal si renseigné')
    notes        = models.TextField(_('notes'), blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('disponibilité chambre')
        verbose_name_plural = _('disponibilités chambres')
        ordering            = ['room', 'start_date']

    def __str__(self):
        status = 'Bloqué' if self.is_blocked else 'Prix spécial'
        return f"{self.room.name} — {status} du {self.start_date} au {self.end_date}"


# ─── Avis / Évaluation ────────────────────────────────────────────────────────

class Review(models.Model):
    """Avis laissé par un client après son séjour."""

    property     = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='reviews')
    author       = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews'
    )
    booking      = models.OneToOneField(
        'bookings.Booking', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='review'
    )

    # ── Notes (1 à 5) ─────────────────────────────────────────────────────────
    rating       = models.IntegerField(
        _('note globale'), validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    cleanliness  = models.IntegerField(_('propreté'), validators=[MinValueValidator(1), MaxValueValidator(5)], default=3)
    comfort      = models.IntegerField(_('confort'), validators=[MinValueValidator(1), MaxValueValidator(5)], default=3)
    location     = models.IntegerField(_('emplacement'), validators=[MinValueValidator(1), MaxValueValidator(5)], default=3)
    value        = models.IntegerField(_('rapport qualité/prix'), validators=[MinValueValidator(1), MaxValueValidator(5)], default=3)
    staff        = models.IntegerField(_('personnel'), validators=[MinValueValidator(1), MaxValueValidator(5)], default=3)

    # ── Contenu ───────────────────────────────────────────────────────────────
    title        = models.CharField(_('titre'), max_length=150, blank=True)
    comment      = models.TextField(_('commentaire'))
    pros         = models.TextField(_('points positifs'), blank=True)
    cons         = models.TextField(_('points négatifs'), blank=True)

    # ── Réponse de l'hôtelier ─────────────────────────────────────────────────
    owner_reply  = models.TextField(_('réponse du propriétaire'), blank=True)
    replied_at   = models.DateTimeField(_('répondu le'), blank=True, null=True)

    # ── Modération ────────────────────────────────────────────────────────────
    is_approved  = models.BooleanField(_('approuvé'), default=False)
    is_featured  = models.BooleanField(_('mis en avant'), default=False)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = _('avis')
        verbose_name_plural = _('avis')
        ordering            = ['-created_at']
        constraints         = [
            models.UniqueConstraint(
                fields=['property', 'author'],
                name='unique_review_per_property_per_author'
            )
        ]

    def __str__(self):
        return f"Avis de {self.author.get_full_name()} sur {self.property.name} ({self.rating}/5)"