from django.shortcuts import render
import secrets
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .forms import (
    ClientRegisterForm, HotelierRegisterForm, LoginForm,
    PasswordForgotForm, PasswordResetForm,
    ClientProfileForm, HotelierProfileForm, ChangePasswordForm,
)
from .models import User, ClientProfile, HotelierProfile, EmailVerificationToken, PasswordResetToken
from notifications.utils import send_verification_email, send_password_reset_email


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _generate_token(length=48):
    return secrets.token_urlsafe(length)


def _get_or_create_profile(user):
    """Retourne le profil Client ou Hôtelier selon le rôle."""
    if user.is_client:
        profile, _ = ClientProfile.objects.get_or_create(user=user)
        return profile
    if user.is_hotelier:
        profile, _ = HotelierProfile.objects.get_or_create(user=user)
        return profile
    return None


# ─── Inscription Client ───────────────────────────────────────────────────────

def register_client(request):
    """Inscription d'un nouveau client voyageur."""
    if request.user.is_authenticated:
        return redirect('properties:home')

    form = ClientRegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        _send_verification(user, request)
        messages.success(request,
            f"Bienvenue {user.first_name} ! Vérifiez votre email pour activer votre compte."
        )
        return redirect('accounts:verification_sent')

    return render(request, 'accounts/register_client.html', {'form': form, 'role': 'client'})


# ─── Inscription Hôtelier ─────────────────────────────────────────────────────

def register_hotelier(request):
    """Inscription d'un hôtelier. Compte mis en attente de validation admin."""
    if request.user.is_authenticated:
        return redirect('properties:home')

    form = HotelierRegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        _send_verification(user, request)
        messages.info(request,
            "Votre demande d'inscription a été soumise. "
            "Vérifiez votre email puis attendez la validation par notre équipe."
        )
        return redirect('accounts:verification_sent')

    return render(request, 'accounts/register_hotelier.html', {'form': form, 'role': 'hotelier'})


def _send_verification(user, request):
    """Crée et envoie le token de vérification email."""
    token_str = _generate_token()
    expires   = timezone.now() + timedelta(hours=24)
    EmailVerificationToken.objects.update_or_create(
        user=user,
        defaults={'token': token_str, 'expires_at': expires}
    )
    try:
        send_verification_email(user, token_str, request)
    except Exception:
        pass  # Ne pas bloquer l'inscription si l'email échoue


def verification_sent(request):
    return render(request, 'accounts/verification_sent.html')


# ─── Vérification email ───────────────────────────────────────────────────────

def verify_email(request, token):
    """Lien cliqué depuis l'email de vérification."""
    token_obj = get_object_or_404(EmailVerificationToken, token=token)

    if token_obj.is_expired:
        messages.error(request, "Ce lien de vérification a expiré. Demandez-en un nouveau.")
        return redirect('accounts:resend_verification')

    user = token_obj.user
    user.is_verified = True
    user.save(update_fields=['is_verified'])
    token_obj.delete()

    messages.success(request, "Votre email est vérifié ! Vous pouvez maintenant vous connecter.")
    return redirect('accounts:login')


def resend_verification(request):
    """Renvoie un email de vérification."""
    if request.method == 'POST':
        email = request.POST.get('email', '').lower().strip()
        try:
            user = User.objects.get(email=email, is_verified=False)
            _send_verification(user, request)
            messages.success(request, "Email de vérification renvoyé !")
        except User.DoesNotExist:
            # Même message pour ne pas révéler si l'email existe
            messages.success(request, "Si ce compte existe et n'est pas vérifié, un email a été envoyé.")
        return redirect('accounts:verification_sent')

    return render(request, 'accounts/resend_verification.html')


# ─── Connexion ────────────────────────────────────────────────────────────────

def user_login(request):
    """Connexion par email + mot de passe."""
    if request.user.is_authenticated:
        return _redirect_after_login(request.user)

    form = LoginForm(request, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()

        if not user.is_verified:
            messages.warning(request,
                "Veuillez d'abord vérifier votre email. "
                "<a href='/accounts/reverification/'>Renvoyer le lien</a>."
            )
            return render(request, 'accounts/login.html', {'form': form})

        # Durée de session
        if not form.cleaned_data.get('remember_me'):
            request.session.set_expiry(0)  # Expire à la fermeture du navigateur
        else:
            request.session.set_expiry(60 * 60 * 24 * 30)  # 30 jours

        login(request, user)
        messages.success(request, f"Bon retour, {user.first_name} !")

        # Redirection vers la page demandée ou dashboard
        next_url = request.GET.get('next') or request.POST.get('next')
        if next_url:
            return redirect(next_url)
        return _redirect_after_login(user)

    return render(request, 'accounts/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
    })


def _redirect_after_login(user):
    """Redirige selon le rôle après connexion."""
    if user.is_admin_user or user.is_staff:
        return redirect('dashboard:admin')
    if user.is_hotelier:
        return redirect('dashboard:hotelier')
    return redirect('properties:home')


# ─── Déconnexion ─────────────────────────────────────────────────────────────

def user_logout(request):
    logout(request)
    messages.info(request, "Vous avez été déconnecté.")
    return redirect('properties:home')


# ─── Mot de passe oublié ──────────────────────────────────────────────────────

def password_forgot(request):
    form = PasswordForgotForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        try:
            user = User.objects.get(email=email)
            token_str = _generate_token()
            expires   = timezone.now() + timedelta(hours=2)
            PasswordResetToken.objects.create(
                user=user, token=token_str, expires_at=expires
            )
            try:
                send_password_reset_email(user, token_str, request)
            except Exception:
                pass
        except User.DoesNotExist:
            pass  # Sécurité : ne pas révéler l'existence du compte

        messages.success(request,
            "Si un compte existe avec cet email, vous recevrez un lien de réinitialisation."
        )
        return redirect('accounts:password_forgot')

    return render(request, 'accounts/password_forgot.html', {'form': form})


def password_reset(request, token):
    token_obj = get_object_or_404(PasswordResetToken, token=token)

    if not token_obj.is_valid:
        messages.error(request, "Ce lien a expiré ou a déjà été utilisé.")
        return redirect('accounts:password_forgot')

    form = PasswordResetForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = token_obj.user
        user.set_password(form.cleaned_data['password1'])
        user.save()
        token_obj.is_used = True
        token_obj.save(update_fields=['is_used'])
        messages.success(request, "Mot de passe modifié avec succès ! Vous pouvez vous connecter.")
        return redirect('accounts:login')

    return render(request, 'accounts/password_reset.html', {
        'form': form, 'token': token
    })


# ─── Profil utilisateur ───────────────────────────────────────────────────────

@login_required
def profile(request):
    """Affiche et modifie le profil selon le rôle."""
    user    = request.user
    profile = _get_or_create_profile(user)

    if user.is_client:
        FormClass = ClientProfileForm
    elif user.is_hotelier:
        FormClass = HotelierProfileForm
    else:
        return redirect('dashboard:admin')

    form = FormClass(user=user, instance=profile, data=request.POST or None, files=request.FILES or None)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Votre profil a été mis à jour.")
        return redirect('accounts:profile')

    # Formulaire changement de mot de passe
    pwd_form = ChangePasswordForm(user=user, data=request.POST if 'change_password' in request.POST else None)
    if request.method == 'POST' and 'change_password' in request.POST and pwd_form.is_valid():
        updated_user = pwd_form.save()
        update_session_auth_hash(request, updated_user)  # Garde la session active
        messages.success(request, "Mot de passe modifié avec succès.")
        return redirect('accounts:profile')

    return render(request, 'accounts/profile.html', {
        'form':     form,
        'pwd_form': pwd_form,
        'profile':  profile,
    })


@login_required
def delete_account(request):
    """Désactivation (soft delete) du compte."""
    if request.method == 'POST':
        confirm = request.POST.get('confirm_email', '').lower().strip()
        if confirm == request.user.email.lower():
            request.user.is_active = False
            request.user.save(update_fields=['is_active'])
            logout(request)
            messages.info(request, "Votre compte a été désactivé.")
            return redirect('properties:home')
        else:
            messages.error(request, "Email de confirmation incorrect.")

    return render(request, 'accounts/delete_account.html')
