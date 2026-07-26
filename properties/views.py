
from django.shortcuts import render, get_object_or_404
from django.db.models import Q, Avg, Min
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.http import JsonResponse

from .models import Property, Room, Amenity, Review, RoomAvailability


# ─── Page d'accueil ───────────────────────────────────────────────────────────

def home(request):
    """Page d'accueil : hero, recherche rapide, etablissements en vedette."""

    # Etablissements en vedette (max 6)
    featured = Property.objects.filter(
        status='ACTIVE', is_featured=True
    ).prefetch_related('photos', 'rooms', 'reviews').order_by('-created_at')[:6]

    # Derniers ajouts
    latest = Property.objects.filter(
        status='ACTIVE'
    ).prefetch_related('photos', 'rooms').order_by('-created_at')[:4]

    # Stats pour la page d'accueil
    stats = {
        'total_properties': Property.objects.filter(status='ACTIVE').count(),
        'total_cities': Property.objects.filter(status='ACTIVE').values('city').distinct().count(),
        'total_reviews': Review.objects.filter(is_approved=True).count(),
    }

    # Villes disponibles avec compte
    from django.db.models import Count
    cities_data = (
        Property.objects
        .filter(status='ACTIVE')
        .values('city')
        .annotate(count=Count('id'))
        .order_by('-count')[:6]
    )

    return render(request, 'properties/home.html', {
        'featured': featured,
        'latest': latest,
        'stats': stats,
        'cities_data': cities_data,
    })


# ─── Liste / Recherche ────────────────────────────────────────────────────────

def property_list(request):
    """Liste des etablissements avec filtres et pagination."""

    qs = Property.objects.filter(status='ACTIVE').prefetch_related(
        'photos', 'rooms', 'amenities', 'reviews'
    )

    # ── Filtres GET ──────────────────────────────────────────────────────────
    ville = request.GET.get('ville', '').strip()
    type_prop = request.GET.get('type', '').strip()
    etoiles = request.GET.get('etoiles', '').strip()
    prix_min = request.GET.get('prix_min', '').strip()
    prix_max = request.GET.get('prix_max', '').strip()
    search = request.GET.get('q', '').strip()
    checkin = request.GET.get('checkin', '').strip()
    checkout = request.GET.get('checkout', '').strip()
    adultes = request.GET.get('adultes', '1').strip()
    tri = request.GET.get('tri', 'pertinence')
    amenity_ids = request.GET.getlist('equipements')

    # Appliquer les filtres
    if ville:
        qs = qs.filter(city__icontains=ville)
    if type_prop:
        qs = qs.filter(property_type=type_prop)
    if etoiles:
        qs = qs.filter(stars=int(etoiles))
    if search:
        qs = qs.filter(
            Q(name__icontains=search) |
            Q(description__icontains=search) |
            Q(city__icontains=search) |
            Q(neighborhood__icontains=search)
        )
    if prix_min:
        qs = qs.filter(rooms__price_per_night__gte=int(prix_min))
    if prix_max:
        qs = qs.filter(rooms__price_per_night__lte=int(prix_max))
    if amenity_ids:
        for aid in amenity_ids:
            qs = qs.filter(amenities__id=aid)

    # Filtre capacite
    try:
        nb_adultes = int(adultes)
        if nb_adultes > 1:
            qs = qs.filter(rooms__max_adults__gte=nb_adultes)
    except ValueError:
        pass

    # Tri
    if tri == 'prix_asc':
        qs = qs.annotate(min_price=Min('rooms__price_per_night')).order_by('min_price')
    elif tri == 'prix_desc':
        qs = qs.annotate(min_price=Min('rooms__price_per_night')).order_by('-min_price')
    elif tri == 'etoiles':
        qs = qs.order_by('-stars')
    elif tri == 'note':
        qs = qs.annotate(avg_rating=Avg('reviews__rating')).order_by('-avg_rating')
    else:
        qs = qs.order_by('-is_featured', '-created_at')

    qs = qs.distinct()

    # Pagination
    paginator = Paginator(qs, 9)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    # Donnees pour les filtres
    amenities_list = Amenity.objects.all().order_by('category', 'name')

    return render(request, 'properties/list.html', {
        'page_obj': page_obj,
        'total': paginator.count,
        'amenities': amenities_list,
        # Valeurs des filtres pour re-affichage
        'f_ville': ville,
        'f_type': type_prop,
        'f_etoiles': etoiles,
        'f_prix_min': prix_min,
        'f_prix_max': prix_max,
        'f_search': search,
        'f_checkin': checkin,
        'f_checkout': checkout,
        'f_adultes': adultes,
        'f_tri': tri,
        'f_amenities': amenity_ids,
        'property_types': Property.PropertyType.choices,
    })


# ─── Detail etablissement ─────────────────────────────────────────────────────

def property_detail(request, slug):
    """Page detail d'un etablissement avec chambres et avis."""

    prop = get_object_or_404(
        Property.objects.prefetch_related('photos', 'rooms__room_photos', 'amenities', 'owner'),
        slug=slug, status='ACTIVE'
    )

    rooms = prop.rooms.filter(is_available=True).prefetch_related('room_photos', 'amenities')
    reviews = prop.reviews.filter(is_approved=True).select_related('author').order_by('-created_at')[:10]

    # Dates de recherche transmises
    checkin  = request.GET.get('checkin', '')
    checkout = request.GET.get('checkout', '')
    adultes  = request.GET.get('adultes', '1')

    # Note moyenne par critere
    avg_ratings = {}
    if reviews.exists():
        from django.db.models import Avg
        agg = prop.reviews.filter(is_approved=True).aggregate(
            avg_global=Avg('rating'),
            avg_clean=Avg('cleanliness'),
            avg_comfort=Avg('comfort'),
            avg_location=Avg('location'),
            avg_value=Avg('value'),
            avg_staff=Avg('staff'),
        )
        avg_ratings = {k: round(v, 1) if v else 0 for k, v in agg.items()}

    # Etablissements similaires (meme ville)
    similar = Property.objects.filter(
        status='ACTIVE', city=prop.city
    ).exclude(id=prop.id).prefetch_related('photos')[:3]

    return render(request, 'properties/detail.html', {
        'property': prop,
        'rooms': rooms,
        'reviews': reviews,
        'avg_ratings': avg_ratings,
        'similar': similar,
        'checkin': checkin,
        'checkout': checkout,
        'adultes': adultes,
    })


# ─── Vues hotelier ────────────────────────────────────────────────────────────

@login_required
def my_properties(request):
    """Liste des etablissements du proprietaire connecte."""
    if not request.user.is_hotelier:
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden()

    props = Property.objects.filter(
        owner=request.user
    ).prefetch_related('photos', 'rooms').order_by('-created_at')

    return render(request, 'properties/my_properties.html', {'properties': props})


# ─── API : disponibilite chambre (AJAX) ───────────────────────────────────────

def room_availability_api(request, room_id):
    """Retourne les dates bloquees d'une chambre en JSON (pour le calendrier)."""
    from .models import Room
    room = get_object_or_404(Room, id=room_id)

    blocked = RoomAvailability.objects.filter(
        room=room, is_blocked=True,
        end_date__gte=timezone.now().date()
    ).values('start_date', 'end_date')

    # Ajouter les dates des reservations confirmees
    from bookings.models import Booking
    booked = Booking.objects.filter(
        room=room,
        status__in=['CONFIRMED', 'CHECKED_IN'],
        check_out__gte=timezone.now().date()
    ).values('check_in', 'check_out')

    dates_blocked = []
    for b in blocked:
        dates_blocked.append({'start': str(b['start_date']), 'end': str(b['end_date'])})
    for b in booked:
        dates_blocked.append({'start': str(b['check_in']), 'end': str(b['check_out'])})

    return JsonResponse({'blocked_ranges': dates_blocked})