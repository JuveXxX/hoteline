
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils.text import slugify
import uuid

from .models import Property, PropertyPhoto, Room, RoomPhoto, RoomAvailability
from .manage_forms import (
    PropertyForm, PropertyPhotoForm,
    RoomForm, RoomPhotoForm, RoomAvailabilityForm,
)


# ─── Decorateur hotelier ──────────────────────────────────────────────────────

def hotelier_only(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not request.user.is_hotelier:
            messages.error(request, "Acces reserve aux hoteliers.")
            return redirect('properties:home')
        try:
            if not request.user.hotelier_profile.is_approved:
                messages.warning(request, "Votre compte est en attente de validation.")
                return redirect('dashboard:hotelier')
        except Exception:
            messages.warning(request, "Profil hotelier introuvable.")
            return redirect('properties:home')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


def _owns_property(user, prop):
    """Verifie que l'hotelier est bien le proprietaire."""
    return prop.owner == user


# ═══════════════════════════════════════════════════════════════════════════════
# GESTION DES ETABLISSEMENTS
# ═══════════════════════════════════════════════════════════════════════════════

@hotelier_only
def property_create(request):
    """Creer un nouvel etablissement."""
    form = PropertyForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        prop = form.save(owner=request.user, commit=False)
        prop.status = Property.Status.PENDING  # En attente de validation admin
        prop.save()
        form.save_m2m()
        messages.success(request,
            f"Etablissement '{prop.name}' soumis avec succes ! "
            "Il sera visible apres validation par notre equipe."
        )
        return redirect('properties:manage_property', slug=prop.slug)

    # Grouper les equipements par categorie pour l'affichage
    from .models import Amenity
    amenities_by_cat = {}
    for am in Amenity.objects.all().order_by('category', 'name'):
        cat = am.get_category_display()
        amenities_by_cat.setdefault(cat, []).append(am)

    return render(request, 'properties/manage/property_form.html', {
        'form':              form,
        'amenities_by_cat':  amenities_by_cat,
        'action':            'create',
        'title':             'Ajouter un etablissement',
    })


@hotelier_only
def property_edit(request, slug):
    """Modifier un etablissement existant."""
    prop = get_object_or_404(Property, slug=slug)
    if not _owns_property(request.user, prop):
        messages.error(request, "Vous n'etes pas autorise a modifier cet etablissement.")
        return redirect('properties:my_properties')

    form = PropertyForm(request.POST or None, instance=prop)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Modifications enregistrees avec succes.")
        return redirect('properties:manage_property', slug=prop.slug)

    from .models import Amenity
    amenities_by_cat = {}
    for am in Amenity.objects.all().order_by('category', 'name'):
        cat = am.get_category_display()
        amenities_by_cat.setdefault(cat, []).append(am)

    return render(request, 'properties/manage/property_form.html', {
        'form':             form,
        'property':         prop,
        'amenities_by_cat': amenities_by_cat,
        'action':           'edit',
        'title':            f"Modifier — {prop.name}",
    })


@hotelier_only
def property_manage(request, slug):
    """
    Page de gestion centrale d'un etablissement :
    infos generales, photos, chambres, calendrier.
    """
    prop = get_object_or_404(Property, slug=slug)
    if not _owns_property(request.user, prop):
        messages.error(request, "Acces non autorise.")
        return redirect('properties:my_properties')

    rooms   = prop.rooms.prefetch_related('room_photos', 'amenities').order_by('room_type', 'name')
    photos  = prop.photos.order_by('order', '-uploaded_at')

    return render(request, 'properties/manage/property_manage.html', {
        'property': prop,
        'rooms':    rooms,
        'photos':   photos,
    })


@hotelier_only
@require_POST
def property_delete(request, slug):
    """Suppression (soft : passe en INACTIVE) d'un etablissement."""
    prop = get_object_or_404(Property, slug=slug)
    if not _owns_property(request.user, prop):
        messages.error(request, "Acces non autorise.")
        return redirect('properties:my_properties')

    prop.status = Property.Status.INACTIVE
    prop.save(update_fields=['status'])
    messages.success(request, f"Etablissement '{prop.name}' desactive.")
    return redirect('properties:my_properties')


# ─── Photos etablissement ─────────────────────────────────────────────────────

@hotelier_only
def property_photos(request, slug):
    """Gestion des photos d'un etablissement."""
    prop = get_object_or_404(Property, slug=slug)
    if not _owns_property(request.user, prop):
        return redirect('properties:my_properties')

    form = PropertyPhotoForm(request.POST or None, request.FILES or None)

    if request.method == 'POST' and form.is_valid():
        photo = form.save(commit=False)
        photo.property = prop
        photo.save()
        messages.success(request, "Photo ajoutee avec succes.")
        return redirect('properties:manage_photos', slug=slug)

    photos = prop.photos.order_by('order', '-uploaded_at')
    return render(request, 'properties/manage/photos.html', {
        'property': prop,
        'photos':   photos,
        'form':     form,
    })


@hotelier_only
@require_POST
def property_photo_delete(request, slug, photo_id):
    """Suppression d'une photo."""
    prop  = get_object_or_404(Property, slug=slug)
    photo = get_object_or_404(PropertyPhoto, id=photo_id, property=prop)
    if not _owns_property(request.user, prop):
        return JsonResponse({'error': 'Non autorise'}, status=403)
    photo.image.delete(save=False)
    photo.delete()
    messages.success(request, "Photo supprimee.")
    return redirect('properties:manage_photos', slug=slug)


@hotelier_only
@require_POST
def property_photo_set_main(request, slug, photo_id):
    """Definir une photo comme principale."""
    prop  = get_object_or_404(Property, slug=slug)
    photo = get_object_or_404(PropertyPhoto, id=photo_id, property=prop)
    if not _owns_property(request.user, prop):
        return JsonResponse({'error': 'Non autorise'}, status=403)
    # Retirer le flag de toutes les autres
    PropertyPhoto.objects.filter(property=prop).update(is_main=False)
    photo.is_main = True
    photo.save(update_fields=['is_main'])
    messages.success(request, "Photo principale mise a jour.")
    return redirect('properties:manage_photos', slug=slug)


# ═══════════════════════════════════════════════════════════════════════════════
# GESTION DES CHAMBRES
# ═══════════════════════════════════════════════════════════════════════════════

@hotelier_only
def room_create(request, slug):
    """Ajouter une chambre a un etablissement."""
    prop = get_object_or_404(Property, slug=slug)
    if not _owns_property(request.user, prop):
        messages.error(request, "Acces non autorise.")
        return redirect('properties:my_properties')

    form = RoomForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        room = form.save(commit=False)
        room.property = prop
        room.save()
        form.save_m2m()
        messages.success(request, f"Chambre '{room.name}' ajoutee avec succes.")
        return redirect('properties:manage_property', slug=slug)

    from .models import Amenity
    amenities_by_cat = {}
    for am in Amenity.objects.all().order_by('category', 'name'):
        cat = am.get_category_display()
        amenities_by_cat.setdefault(cat, []).append(am)

    return render(request, 'properties/manage/room_form.html', {
        'form':             form,
        'property':         prop,
        'amenities_by_cat': amenities_by_cat,
        'action':           'create',
        'title':            'Ajouter une chambre',
    })


@hotelier_only
def room_edit(request, slug, room_id):
    """Modifier une chambre."""
    prop = get_object_or_404(Property, slug=slug)
    room = get_object_or_404(Room, id=room_id, property=prop)
    if not _owns_property(request.user, prop):
        messages.error(request, "Acces non autorise.")
        return redirect('properties:my_properties')

    form = RoomForm(request.POST or None, instance=room)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f"Chambre '{room.name}' mise a jour.")
        return redirect('properties:manage_property', slug=slug)

    from .models import Amenity
    amenities_by_cat = {}
    for am in Amenity.objects.all().order_by('category', 'name'):
        cat = am.get_category_display()
        amenities_by_cat.setdefault(cat, []).append(am)

    return render(request, 'properties/manage/room_form.html', {
        'form':             form,
        'property':         prop,
        'room':             room,
        'amenities_by_cat': amenities_by_cat,
        'action':           'edit',
        'title':            f"Modifier — {room.name}",
    })


@hotelier_only
@require_POST
def room_delete(request, slug, room_id):
    """Supprimer une chambre (soft : is_available=False)."""
    prop = get_object_or_404(Property, slug=slug)
    room = get_object_or_404(Room, id=room_id, property=prop)
    if not _owns_property(request.user, prop):
        messages.error(request, "Acces non autorise.")
        return redirect('properties:my_properties')

    # Verifier qu'il n'y a pas de reservations actives
    from bookings.models import Booking
    active = Booking.objects.filter(
        room=room,
        status__in=['PENDING', 'CONFIRMED', 'CHECKED_IN'],
    ).exists()

    if active:
        messages.error(request,
            "Impossible de supprimer cette chambre : des reservations actives existent.")
        return redirect('properties:manage_property', slug=slug)

    room.is_available = False
    room.save(update_fields=['is_available'])
    messages.success(request, f"Chambre '{room.name}' desactivee.")
    return redirect('properties:manage_property', slug=slug)


# ─── Photos chambre ───────────────────────────────────────────────────────────

@hotelier_only
def room_photos(request, slug, room_id):
    """Gestion des photos d'une chambre."""
    prop = get_object_or_404(Property, slug=slug)
    room = get_object_or_404(Room, id=room_id, property=prop)
    if not _owns_property(request.user, prop):
        return redirect('properties:my_properties')

    form = RoomPhotoForm(request.POST or None, request.FILES or None)

    if request.method == 'POST' and form.is_valid():
        photo = form.save(commit=False)
        photo.room = room
        photo.save()
        messages.success(request, "Photo ajoutee.")
        return redirect('properties:room_photos', slug=slug, room_id=room_id)

    photos = room.room_photos.order_by('order')
    return render(request, 'properties/manage/room_photos.html', {
        'property': prop,
        'room':     room,
        'photos':   photos,
        'form':     form,
    })


@hotelier_only
@require_POST
def room_photo_delete(request, slug, room_id, photo_id):
    """Supprimer une photo de chambre."""
    prop  = get_object_or_404(Property, slug=slug)
    room  = get_object_or_404(Room, id=room_id, property=prop)
    photo = get_object_or_404(RoomPhoto, id=photo_id, room=room)
    if not _owns_property(request.user, prop):
        return redirect('properties:my_properties')
    photo.image.delete(save=False)
    photo.delete()
    messages.success(request, "Photo supprimee.")
    return redirect('properties:room_photos', slug=slug, room_id=room_id)


# ─── Calendrier disponibilite ─────────────────────────────────────────────────

@hotelier_only
def room_calendar(request, slug, room_id):
    """Gestion du calendrier de disponibilite d'une chambre."""
    prop = get_object_or_404(Property, slug=slug)
    room = get_object_or_404(Room, id=room_id, property=prop)
    if not _owns_property(request.user, prop):
        return redirect('properties:my_properties')

    form = RoomAvailabilityForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        avail = form.save(commit=False)
        avail.room = room
        avail.save()
        messages.success(request, "Periode enregistree dans le calendrier.")
        return redirect('properties:room_calendar', slug=slug, room_id=room_id)

    from django.utils import timezone
    rules = RoomAvailability.objects.filter(
        room=room,
        end_date__gte=timezone.now().date()
    ).order_by('start_date')

    # Donnees pour le calendrier JS
    from bookings.models import Booking
    bookings_data = list(Booking.objects.filter(
        room=room,
        status__in=['CONFIRMED', 'CHECKED_IN', 'PENDING'],
        check_out__gte=timezone.now().date(),
    ).values('check_in', 'check_out', 'reference', 'guest_first_name', 'guest_last_name'))

    rules_data = list(rules.values('start_date', 'end_date', 'is_blocked', 'block_reason', 'custom_price'))

    return render(request, 'properties/manage/calendar.html', {
        'property':     prop,
        'room':         room,
        'rules':        rules,
        'form':         form,
        'bookings_json': bookings_data,
        'rules_json':    rules_data,
    })


@hotelier_only
@require_POST
def availability_delete(request, slug, room_id, rule_id):
    """Supprimer une regle de disponibilite."""
    prop  = get_object_or_404(Property, slug=slug)
    room  = get_object_or_404(Room, id=room_id, property=prop)
    rule  = get_object_or_404(RoomAvailability, id=rule_id, room=room)
    if not _owns_property(request.user, prop):
        return redirect('properties:my_properties')
    rule.delete()
    messages.success(request, "Periode supprimee du calendrier.")
    return redirect('properties:room_calendar', slug=slug, room_id=room_id)