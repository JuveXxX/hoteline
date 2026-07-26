"""
bookings/forms.py
Formulaires du flux de reservation : informations client, choix paiement.
"""

from django import forms
from django.utils.translation import gettext_lazy as _
from .models import Booking


def bs_input(placeholder='', input_type='text'):
    return forms.TextInput(attrs={
        'class': 'form-control',
        'placeholder': placeholder,
        'type': input_type,
    })

def bs_select():
    return forms.Select(attrs={'class': 'form-select'})


class BookingStep1Form(forms.Form):
    """
    Etape 1 : Informations du sejour (dates, voyageurs).
    Utilisee pour valider les donnees avant de passer a l'etape 2.
    """
    check_in  = forms.DateField(
        label=_('Date d\'arrivee'),
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
    )
    check_out = forms.DateField(
        label=_('Date de depart'),
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
    )
    adults = forms.IntegerField(
        label=_('Adultes'), min_value=1, max_value=20, initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '20'}),
    )
    children = forms.IntegerField(
        label=_('Enfants'), min_value=0, max_value=10, initial=0, required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'max': '10'}),
    )
    promo_code = forms.CharField(
        label=_('Code promo'), max_length=20, required=False,
        widget=bs_input('CODE PROMO'),
    )

    def __init__(self, room, *args, **kwargs):
        self.room = room
        super().__init__(*args, **kwargs)

    def clean(self):
        import datetime
        from .utils import is_room_available

        cleaned = super().clean()
        check_in  = cleaned.get('check_in')
        check_out = cleaned.get('check_out')

        if check_in and check_out:
            if check_in < datetime.date.today():
                self.add_error('check_in', "La date d'arrivee ne peut pas etre dans le passe.")
            elif check_in >= check_out:
                self.add_error('check_out', "La date de depart doit etre apres l'arrivee.")
            else:
                available, reason = is_room_available(self.room, check_in, check_out)
                if not available:
                    raise forms.ValidationError(reason)

        adults = cleaned.get('adults', 1)
        if adults and self.room and adults > self.room.max_adults * self.room.quantity:
            self.add_error('adults', f"Capacite maximale : {self.room.max_adults} adultes.")

        return cleaned


class BookingStep2Form(forms.Form):
    """
    Etape 2 : Informations personnelles du client.
    """
    first_name = forms.CharField(
        label=_('Prenom'), max_length=100,
        widget=bs_input('Votre prenom'),
    )
    last_name = forms.CharField(
        label=_('Nom'), max_length=100,
        widget=bs_input('Votre nom de famille'),
    )
    email = forms.EmailField(
        label=_('Email'), widget=forms.EmailInput(attrs={
            'class': 'form-control', 'placeholder': 'votre@email.com'
        }),
    )
    phone = forms.CharField(
        label=_('Telephone'), max_length=20,
        widget=bs_input('+242 XX XXX XXXX', 'tel'),
        help_text='Numero ou nous pouvons vous contacter en cas de besoin.',
    )
    id_type = forms.ChoiceField(
        label=_('Type de piece d\'identite'),
        choices=[
            ('',        '-- Choisir --'),
            ('CNI',     'Carte Nationale d\'Identite'),
            ('PASSPORT','Passeport'),
            ('SEJOUR',  'Titre de sejour'),
        ],
        required=False,
        widget=bs_select(),
    )
    id_number = forms.CharField(
        label=_('Numero de piece'), max_length=50, required=False,
        widget=bs_input('Numero de la piece d\'identite'),
    )
    special_requests = forms.CharField(
        label=_('Demandes speciales'), required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Chambre haute, lit bebe, arrivee tardive...',
        }),
    )

    def __init__(self, user=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Pre-remplir si l'utilisateur est connecte
        if user and user.is_authenticated:
            self.fields['first_name'].initial = user.first_name
            self.fields['last_name'].initial  = user.last_name
            self.fields['email'].initial      = user.email
            self.fields['phone'].initial      = user.phone
            try:
                profile = user.client_profile
                self.fields['id_type'].initial   = profile.id_type
                self.fields['id_number'].initial = profile.id_number
            except Exception:
                pass


class BookingStep3Form(forms.Form):
    """
    Etape 3 : Choix du mode de paiement.
    """
    PAYMENT_CHOICES = [
        ('MTN_MONEY',    'MTN Mobile Money'),
        ('AIRTEL_MONEY', 'Airtel Money'),
        ('PAYPAL',       'PayPal'),
        ('CARD',         'Carte bancaire (Visa / Mastercard)'),
        ('ON_SITE',      'Paiement sur place (a l\'arrivee)'),
    ]

    payment_method = forms.ChoiceField(
        label=_('Mode de paiement'),
        choices=PAYMENT_CHOICES,
        widget=forms.RadioSelect(attrs={'class': 'form-check-input'}),
    )
    # Numero Mobile Money (affiché conditionnellement)
    mobile_number = forms.CharField(
        label=_('Numero Mobile Money'),
        max_length=20, required=False,
        widget=bs_input('+242 06X XXX XXX ou +242 05X XXX XXX', 'tel'),
        help_text='Entrez le numero associe a votre compte MTN Money ou Airtel Money.',
    )
    accept_conditions = forms.BooleanField(
        label=_('J\'accepte les conditions de reservation et la politique d\'annulation'),
        required=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    def clean(self):
        cleaned = super().clean()
        method = cleaned.get('payment_method')
        mobile = cleaned.get('mobile_number', '').strip()

        if method in ('MTN_MONEY', 'AIRTEL_MONEY') and not mobile:
            self.add_error('mobile_number',
                'Veuillez entrer votre numero Mobile Money pour ce mode de paiement.')

        if method == 'MTN_MONEY' and mobile and not mobile.startswith('+24206'):
            self.add_error('mobile_number',
                'Un numero MTN Congo commence par +242 06X...')

        if method == 'AIRTEL_MONEY' and mobile and not mobile.startswith('+24205'):
            self.add_error('mobile_number',
                'Un numero Airtel Congo commence par +242 05X...')

        return cleaned