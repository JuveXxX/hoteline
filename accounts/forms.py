
from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from .models import User, ClientProfile, HotelierProfile


# ─── Widgets Bootstrap réutilisables ──────────────────────────────────────────

def bs_input(placeholder='', type_='text', extra_class=''):
    return forms.TextInput(attrs={
        'class': f'form-control {extra_class}',
        'placeholder': placeholder,
    })

def bs_email(placeholder=''):
    return forms.EmailInput(attrs={
        'class': 'form-control',
        'placeholder': placeholder,
    })

def bs_password(placeholder=''):
    return forms.PasswordInput(attrs={
        'class': 'form-control',
        'placeholder': placeholder,
        'autocomplete': 'new-password',
    })

def bs_select(extra_class=''):
    return forms.Select(attrs={'class': f'form-select {extra_class}'})

def bs_textarea(placeholder='', rows=4):
    return forms.Textarea(attrs={
        'class': 'form-control',
        'placeholder': placeholder,
        'rows': rows,
    })


# ─── Formulaire d'inscription Client ─────────────────────────────────────────

class ClientRegisterForm(forms.ModelForm):
    password1 = forms.CharField(
        label=_('Mot de passe'),
        widget=bs_password('Créez un mot de passe fort'),
        help_text=_('Minimum 8 caractères, avec chiffres et lettres.')
    )
    password2 = forms.CharField(
        label=_('Confirmer le mot de passe'),
        widget=bs_password('Retapez le mot de passe'),
    )
    accept_terms = forms.BooleanField(
        label=_("J'accepte les conditions d'utilisation et la politique de confidentialité"),
        required=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model  = User
        fields = ['first_name', 'last_name', 'email', 'phone']
        widgets = {
            'first_name': bs_input('Votre prénom'),
            'last_name':  bs_input('Votre nom de famille'),
            'email':      bs_email('votre@email.com'),
            'phone':      bs_input('+242 XX XXX XXXX', 'tel'),
        }
        labels = {
            'first_name': _('Prénom'),
            'last_name':  _('Nom'),
            'email':      _('Adresse email'),
            'phone':      _('Téléphone'),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_("Cette adresse email est déjà utilisée."))
        return email

    def clean_password1(self):
        password = self.cleaned_data.get('password1')
        if password:
            validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', _("Les deux mots de passe ne correspondent pas."))
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CLIENT
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user


# ─── Formulaire d'inscription Hôtelier ───────────────────────────────────────

class HotelierRegisterForm(forms.ModelForm):
    password1 = forms.CharField(
        label=_('Mot de passe'),
        widget=bs_password('Créez un mot de passe fort'),
    )
    password2 = forms.CharField(
        label=_('Confirmer le mot de passe'),
        widget=bs_password('Retapez le mot de passe'),
    )
    # Champs HotelierProfile
    company_name = forms.CharField(
        label=_('Raison sociale / Nom de l\'établissement'),
        max_length=200,
        widget=bs_input('Hôtel, Résidence, SARL…'),
    )
    rccm_number = forms.CharField(
        label=_('Numéro RCCM (optionnel)'),
        max_length=50, required=False,
        widget=bs_input('RCCM/BZV/XX/XXXX/X/XXXXX'),
        help_text=_('Registre du Commerce et Crédit Mobilier'),
    )
    nif_number = forms.CharField(
        label=_('Numéro NIF (optionnel)'),
        max_length=50, required=False,
        widget=bs_input('Numéro d\'Identification Fiscale'),
    )
    mtn_money_number = forms.CharField(
        label=_('Numéro MTN Money (pour recevoir les paiements)'),
        max_length=20, required=False,
        widget=bs_input('+242 06X XXX XXX', 'tel'),
    )
    airtel_money_num = forms.CharField(
        label=_('Numéro Airtel Money (pour recevoir les paiements)'),
        max_length=20, required=False,
        widget=bs_input('+242 05X XXX XXX', 'tel'),
    )
    accept_terms = forms.BooleanField(
        label=_("J'accepte les conditions d'utilisation et la charte des hôteliers"),
        required=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model  = User
        fields = ['first_name', 'last_name', 'email', 'phone']
        widgets = {
            'first_name': bs_input('Prénom du responsable'),
            'last_name':  bs_input('Nom du responsable'),
            'email':      bs_email('email@etablissement.com'),
            'phone':      bs_input('+242 XX XXX XXXX', 'tel'),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_("Cette adresse email est déjà utilisée."))
        return email

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', _("Les deux mots de passe ne correspondent pas."))
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.HOTELIER
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
            HotelierProfile.objects.create(
                user=user,
                company_name=self.cleaned_data.get('company_name', ''),
                rccm_number=self.cleaned_data.get('rccm_number', ''),
                nif_number=self.cleaned_data.get('nif_number', ''),
                mtn_money_number=self.cleaned_data.get('mtn_money_number', ''),
                airtel_money_num=self.cleaned_data.get('airtel_money_num', ''),
                status=HotelierProfile.Status.PENDING,
            )
        return user


# ─── Formulaire de connexion ──────────────────────────────────────────────────

class LoginForm(forms.Form):
    email = forms.EmailField(
        label=_('Adresse email'),
        widget=bs_email('votre@email.com'),
    )
    password = forms.CharField(
        label=_('Mot de passe'),
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Votre mot de passe',
            'autocomplete': 'current-password',
        }),
    )
    remember_me = forms.BooleanField(
        label=_('Se souvenir de moi'),
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        email    = cleaned.get('email', '').lower().strip()
        password = cleaned.get('password')

        if email and password:
            self.user_cache = authenticate(self.request, username=email, password=password)
            if self.user_cache is None:
                raise forms.ValidationError(
                    _("Email ou mot de passe incorrect. Vérifiez vos informations.")
                )
            if not self.user_cache.is_active:
                raise forms.ValidationError(
                    _("Ce compte est désactivé. Contactez le support.")
                )
        return cleaned

    def get_user(self):
        return self.user_cache


# ─── Formulaire mot de passe oublié ───────────────────────────────────────────

class PasswordForgotForm(forms.Form):
    email = forms.EmailField(
        label=_('Adresse email'),
        widget=bs_email('votre@email.com'),
        help_text=_('Entrez l\'email associé à votre compte. Nous vous enverrons un lien de réinitialisation.'),
    )

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        # On ne révèle pas si l'email existe ou non (sécurité)
        return email


# ─── Formulaire réinitialisation mot de passe ─────────────────────────────────

class PasswordResetForm(forms.Form):
    password1 = forms.CharField(
        label=_('Nouveau mot de passe'),
        widget=bs_password('Créez un nouveau mot de passe'),
    )
    password2 = forms.CharField(
        label=_('Confirmer le mot de passe'),
        widget=bs_password('Retapez le nouveau mot de passe'),
    )

    def clean_password1(self):
        password = self.cleaned_data.get('password1')
        if password:
            validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', _("Les deux mots de passe ne correspondent pas."))
        return cleaned


# ─── Formulaire modification profil Client ────────────────────────────────────

class ClientProfileForm(forms.ModelForm):
    # Champs User
    first_name = forms.CharField(label=_('Prénom'), max_length=100, widget=bs_input('Prénom'))
    last_name  = forms.CharField(label=_('Nom'), max_length=100, widget=bs_input('Nom'))
    phone      = forms.CharField(label=_('Téléphone'), max_length=20, required=False,
                                  widget=bs_input('+242 XX XXX XXXX', 'tel'))
    avatar     = forms.ImageField(
        label=_('Photo de profil'), required=False,
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    class Meta:
        model  = ClientProfile
        fields = ['date_of_birth', 'nationality', 'id_type', 'id_number', 'preferred_city', 'newsletter']
        widgets = {
            'date_of_birth':   forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'nationality':     bs_input('Nationalité'),
            'id_type':         bs_select(),
            'id_number':       bs_input('Numéro de pièce d\'identité'),
            'preferred_city':  bs_select(),
            'newsletter':      forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'date_of_birth':  _('Date de naissance'),
            'nationality':    _('Nationalité'),
            'id_type':        _('Type de pièce d\'identité'),
            'id_number':      _('Numéro de pièce'),
            'preferred_city': _('Ville préférée'),
            'newsletter':     _('Recevoir les offres par email'),
        }

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        # Pré-remplir les champs User
        self.fields['first_name'].initial = user.first_name
        self.fields['last_name'].initial  = user.last_name
        self.fields['phone'].initial      = user.phone

    def save(self, commit=True):
        profile = super().save(commit=False)
        # Sauvegarder aussi les champs User
        self.user.first_name = self.cleaned_data['first_name']
        self.user.last_name  = self.cleaned_data['last_name']
        self.user.phone      = self.cleaned_data.get('phone', '')
        if self.cleaned_data.get('avatar'):
            self.user.avatar = self.cleaned_data['avatar']
        if commit:
            self.user.save()
            profile.save()
        return profile


# ─── Formulaire modification profil Hôtelier ─────────────────────────────────

class HotelierProfileForm(forms.ModelForm):
    first_name   = forms.CharField(label=_('Prénom'), max_length=100, widget=bs_input('Prénom'))
    last_name    = forms.CharField(label=_('Nom'), max_length=100, widget=bs_input('Nom'))
    phone        = forms.CharField(label=_('Téléphone'), max_length=20, required=False,
                                    widget=bs_input('+242 XX XXX XXXX', 'tel'))

    class Meta:
        model  = HotelierProfile
        fields = ['company_name', 'rccm_number', 'nif_number',
                  'company_address', 'bank_name', 'bank_account',
                  'mtn_money_number', 'airtel_money_num']
        widgets = {
            'company_name':     bs_input('Raison sociale'),
            'rccm_number':      bs_input('RCCM/BZV/…'),
            'nif_number':       bs_input('Numéro NIF'),
            'company_address':  bs_textarea('Adresse complète', rows=3),
            'bank_name':        bs_input('Nom de la banque'),
            'bank_account':     bs_input('Numéro de compte'),
            'mtn_money_number': bs_input('+242 06X XXX XXX', 'tel'),
            'airtel_money_num': bs_input('+242 05X XXX XXX', 'tel'),
        }

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['first_name'].initial = user.first_name
        self.fields['last_name'].initial  = user.last_name
        self.fields['phone'].initial      = user.phone

    def save(self, commit=True):
        profile = super().save(commit=False)
        self.user.first_name = self.cleaned_data['first_name']
        self.user.last_name  = self.cleaned_data['last_name']
        self.user.phone      = self.cleaned_data.get('phone', '')
        if commit:
            self.user.save()
            profile.save()
        return profile


# ─── Formulaire changement de mot de passe ────────────────────────────────────

class ChangePasswordForm(forms.Form):
    current_password = forms.CharField(
        label=_('Mot de passe actuel'),
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Mot de passe actuel'}),
    )
    new_password1 = forms.CharField(
        label=_('Nouveau mot de passe'),
        widget=bs_password('Nouveau mot de passe'),
    )
    new_password2 = forms.CharField(
        label=_('Confirmer le nouveau mot de passe'),
        widget=bs_password('Confirmez le nouveau mot de passe'),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        pwd = self.cleaned_data.get('current_password')
        if not self.user.check_password(pwd):
            raise forms.ValidationError(_("Le mot de passe actuel est incorrect."))
        return pwd

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('new_password1')
        p2 = cleaned.get('new_password2')
        if p1 and p2 and p1 != p2:
            self.add_error('new_password2', _("Les deux mots de passe ne correspondent pas."))
        if p1:
            validate_password(p1, self.user)
        return cleaned

    def save(self):
        self.user.set_password(self.cleaned_data['new_password1'])
        self.user.save()
        return self.user