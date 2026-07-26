
from django import forms
from django.utils.translation import gettext_lazy as _
from .models import Property, Room, PropertyPhoto, RoomPhoto, Amenity, RoomAvailability


def bs(extra=''):
    return {'class': f'form-control {extra}'}

def bs_select(extra=''):
    return {'class': f'form-select {extra}'}


# ─── Formulaire etablissement ─────────────────────────────────────────────────

class PropertyForm(forms.ModelForm):

    class Meta:
        model  = Property
        fields = [
            'name', 'property_type', 'stars', 'description', 'short_desc',
            'city', 'neighborhood', 'address', 'latitude', 'longitude',
            'phone', 'phone_alt', 'email', 'website',
            'check_in_time', 'check_out_time', 'min_stay',
            'cancellation_policy', 'amenities',
        ]
        widgets = {
            'name':                forms.TextInput(attrs={**bs(), 'placeholder': "Nom de l'etablissement"}),
            'property_type':       forms.Select(attrs=bs_select()),
            'stars':               forms.Select(attrs=bs_select()),
            'description':         forms.Textarea(attrs={**bs(), 'rows': 5,
                                   'placeholder': "Description detaillee de votre etablissement..."}),
            'short_desc':          forms.TextInput(attrs={**bs(),
                                   'placeholder': "Resume en une ligne (affiché dans les listes)"}),
            'city':                forms.Select(attrs=bs_select()),
            'neighborhood':        forms.TextInput(attrs={**bs(), 'placeholder': "Quartier, zone, avenue..."}),
            'address':             forms.Textarea(attrs={**bs(), 'rows': 2,
                                   'placeholder': "Adresse complete"}),
            'latitude':            forms.NumberInput(attrs={**bs(), 'placeholder': '-4.2634', 'step': 'any'}),
            'longitude':           forms.NumberInput(attrs={**bs(), 'placeholder': '15.2832', 'step': 'any'}),
            'phone':               forms.TextInput(attrs={**bs(), 'placeholder': '+242 06X XXX XXX'}),
            'phone_alt':           forms.TextInput(attrs={**bs(), 'placeholder': '+242 05X XXX XXX'}),
            'email':               forms.EmailInput(attrs={**bs(), 'placeholder': 'contact@monhotel.cg'}),
            'website':             forms.URLInput(attrs={**bs(), 'placeholder': 'https://monhotel.cg'}),
            'check_in_time':       forms.TimeInput(attrs={**bs(), 'type': 'time'}),
            'check_out_time':      forms.TimeInput(attrs={**bs(), 'type': 'time'}),
            'min_stay':            forms.NumberInput(attrs={**bs(), 'min': 1}),
            'cancellation_policy': forms.Textarea(attrs={**bs(), 'rows': 3,
                                   'placeholder': "Ex: Annulation gratuite jusqu'a 48h avant l'arrivee..."}),
            'amenities':           forms.CheckboxSelectMultiple(),
        }
        labels = {
            'name':                "Nom de l'etablissement",
            'property_type':       "Type d'etablissement",
            'stars':               "Categorie (etoiles)",
            'description':         "Description complete",
            'short_desc':          "Description courte",
            'city':                "Ville",
            'neighborhood':        "Quartier / Zone",
            'address':             "Adresse complete",
            'latitude':            "Latitude (GPS)",
            'longitude':           "Longitude (GPS)",
            'phone':               "Telephone principal",
            'phone_alt':           "Telephone alternatif",
            'email':               "Email de contact",
            'website':             "Site web",
            'check_in_time':       "Heure d'arrivee",
            'check_out_time':      "Heure de depart",
            'min_stay':            "Sejour minimum (nuits)",
            'cancellation_policy': "Politique d'annulation",
            'amenities':           "Equipements & services",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Grouper les equipements par categorie
        self.fields['amenities'].queryset = Amenity.objects.all().order_by('category', 'name')
        # Champs obligatoires visuels
        for field in ['name', 'property_type', 'city', 'address', 'description']:
            self.fields[field].required = True

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if len(name) < 3:
            raise forms.ValidationError("Le nom doit contenir au moins 3 caracteres.")
        return name

    def save(self, owner=None, commit=True):
        instance = super().save(commit=False)
        if owner:
            instance.owner = owner
        # Auto-generer le slug
        if not instance.slug:
            from django.utils.text import slugify
            import uuid
            base_slug = slugify(instance.name)
            instance.slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
        if commit:
            instance.save()
            self.save_m2m()
        return instance


# ─── Formulaire photo principale ──────────────────────────────────────────────

class PropertyPhotoForm(forms.ModelForm):
    class Meta:
        model  = PropertyPhoto
        fields = ['image', 'caption', 'is_main', 'order']
        widgets = {
            'image':   forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'caption': forms.TextInput(attrs={**bs(), 'placeholder': "Legende (optionnel)"}),
            'order':   forms.NumberInput(attrs={**bs(), 'min': 0}),
            'is_main': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'image':   "Fichier image",
            'caption': "Legende",
            'is_main': "Photo principale (affichee en premier)",
            'order':   "Ordre d'affichage",
        }


# ─── Formulaire chambre ───────────────────────────────────────────────────────

class RoomForm(forms.ModelForm):
    class Meta:
        model  = Room
        fields = [
            'name', 'room_type', 'floor', 'room_number',
            'max_adults', 'max_children', 'bed_type', 'beds_count', 'size_sqm',
            'price_per_night', 'price_weekend', 'price_monthly',
            'extra_adult_fee', 'extra_child_fee', 'cleaning_fee',
            'description', 'is_available', 'quantity', 'amenities',
        ]
        widgets = {
            'name':             forms.TextInput(attrs={**bs(), 'placeholder': "Ex: Chambre Standard 101"}),
            'room_type':        forms.Select(attrs=bs_select()),
            'floor':            forms.NumberInput(attrs={**bs(), 'min': 0, 'max': 50}),
            'room_number':      forms.TextInput(attrs={**bs(), 'placeholder': "101, A3..."}),
            'max_adults':       forms.NumberInput(attrs={**bs(), 'min': 1, 'max': 20}),
            'max_children':     forms.NumberInput(attrs={**bs(), 'min': 0, 'max': 10}),
            'bed_type':         forms.Select(attrs=bs_select()),
            'beds_count':       forms.NumberInput(attrs={**bs(), 'min': 1}),
            'size_sqm':         forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '0.1',
                                'placeholder': "Ex: 25"}),
            'price_per_night':  forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '500',
                                'placeholder': "Ex: 45000"}),
            'price_weekend':    forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '500',
                                'placeholder': "Laisser vide = meme prix"}),
            'price_monthly':    forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '1000',
                                'placeholder': "Pour long sejour (optionnel)"}),
            'extra_adult_fee':  forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '500'}),
            'extra_child_fee':  forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '500'}),
            'cleaning_fee':     forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '500'}),
            'description':      forms.Textarea(attrs={**bs(), 'rows': 3,
                                'placeholder': "Description de la chambre..."}),
            'quantity':         forms.NumberInput(attrs={**bs(), 'min': 1,
                                'help_text': "Si vous avez plusieurs chambres identiques"}),
            'is_available':     forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'amenities':        forms.CheckboxSelectMultiple(),
        }
        labels = {
            'name':             "Nom / Numero de la chambre",
            'room_type':        "Type de chambre",
            'floor':            "Etage",
            'room_number':      "Numero de chambre",
            'max_adults':       "Capacite adultes",
            'max_children':     "Capacite enfants",
            'bed_type':         "Type de lit",
            'beds_count':       "Nombre de lits",
            'size_sqm':         "Superficie (m²)",
            'price_per_night':  "Prix par nuit (XAF)",
            'price_weekend':    "Prix week-end (XAF)",
            'price_monthly':    "Tarif mensuel (XAF)",
            'extra_adult_fee':  "Supplement adulte (XAF)",
            'extra_child_fee':  "Supplement enfant (XAF)",
            'cleaning_fee':     "Frais de menage (XAF)",
            'description':      "Description",
            'quantity':         "Nombre d'unites identiques",
            'is_available':     "Chambre disponible",
            'amenities':        "Equipements de la chambre",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['amenities'].queryset = Amenity.objects.filter(
            category__in=['ROOM', 'BATHROOM', 'KITCHEN', 'GENERAL']
        ).order_by('category', 'name')
        for field in ['name', 'room_type', 'price_per_night', 'bed_type']:
            self.fields[field].required = True

    def clean_price_per_night(self):
        price = self.cleaned_data.get('price_per_night')
        if price and price < 1000:
            raise forms.ValidationError("Le prix minimum est 1 000 XAF par nuit.")
        return price


# ─── Formulaire photo de chambre ──────────────────────────────────────────────

class RoomPhotoForm(forms.ModelForm):
    class Meta:
        model  = RoomPhoto
        fields = ['image', 'caption', 'is_main', 'order']
        widgets = {
            'image':   forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'caption': forms.TextInput(attrs={**bs(), 'placeholder': "Legende (optionnel)"}),
            'order':   forms.NumberInput(attrs={**bs(), 'min': 0}),
            'is_main': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


# ─── Formulaire blocage calendrier ────────────────────────────────────────────

class RoomAvailabilityForm(forms.ModelForm):
    class Meta:
        model  = RoomAvailability
        fields = ['start_date', 'end_date', 'is_blocked', 'block_reason', 'custom_price', 'notes']
        widgets = {
            'start_date':   forms.DateInput(attrs={**bs(), 'type': 'date'}),
            'end_date':     forms.DateInput(attrs={**bs(), 'type': 'date'}),
            'is_blocked':   forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'block_reason': forms.Select(attrs=bs_select()),
            'custom_price': forms.NumberInput(attrs={**bs(), 'min': 0, 'step': '500',
                            'placeholder': "Prix special (optionnel)"}),
            'notes':        forms.Textarea(attrs={**bs(), 'rows': 2,
                            'placeholder': "Notes internes..."}),
        }
        labels = {
            'start_date':   "Date de debut",
            'end_date':     "Date de fin",
            'is_blocked':   "Bloquer cette periode",
            'block_reason': "Raison du blocage",
            'custom_price': "Prix special sur cette periode (XAF)",
            'notes':        "Notes",
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_date')
        end   = cleaned.get('end_date')
        if start and end and start >= end:
            raise forms.ValidationError("La date de fin doit etre apres la date de debut.")
        return cleaned