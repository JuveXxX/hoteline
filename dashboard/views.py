
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Count, Sum, Avg, Q
from django.utils import timezone
from django.http import JsonResponse
import datetime


# Decorateurs de roles

def hotelier_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not request.user.is_hotelier:
            messages.error(request, "Acces reserve aux hoteliers.")
            return redirect('properties:home')
        try:
            if not request.user.hotelier_profile.is_approved:
                return render(request, 'dashboard/pending_approval.html')
        except Exception:
            return render(request, 'dashboard/pending_approval.html')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


def admin_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not (request.user.is_admin_user or request.user.is_staff):
            messages.error(request, "Acces administrateur requis.")
            return redirect('properties:home')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


# Helpers stats

def _date_range(period='month'):
    today = timezone.now().date()
    if period == 'week':
        start = today - datetime.timedelta(days=7)
    elif period == 'month':
        start = today.replace(day=1)
    elif period == 'year':
        start = today.replace(month=1, day=1)
    else:
        start = today - datetime.timedelta(days=30)
    return start, today


def _monthly_revenue(bookings_qs):
    """Retourne les revenus par mois sur les 6 derniers mois."""
    today = timezone.now().date()
    result = []
    for i in range(5, -1, -1):
        month_start = (today.replace(day=1) - datetime.timedelta(days=i * 30)).replace(day=1)
        month_end   = (month_start + datetime.timedelta(days=32)).replace(day=1)
        rev = bookings_qs.filter(
            status__in=['CONFIRMED', 'CHECKED_IN', 'COMPLETED'],
            check_in__gte=month_start,
            check_in__lt=month_end,
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        result.append({
            'month': month_start.strftime('%b %Y'),
            'revenue': int(rev),
        })
    return result


# ══════════════════
# DASHBOARD HOTELIER
# ══════════════════

@hotelier_required
def hotelier_dashboard(request):
    """
    Tableau de bord principal de l'hotelier.
    Stats, reservations recentes, taux d'occupation.
    """
    from properties.models import Property, Room
    from bookings.models import Booking

    user       = request.user
    period     = request.GET.get('period', 'month')
    start, end = _date_range(period)

    # Etablissements de l'hotelier
    properties = Property.objects.filter(owner=user).prefetch_related('rooms')
    prop_ids   = properties.values_list('id', flat=True)
    room_ids   = Room.objects.filter(property__in=prop_ids).values_list('id', flat=True)

    # Reservations de la periode
    bookings_period = Booking.objects.filter(
        room__in=room_ids,
        created_at__date__gte=start,
        created_at__date__lte=end,
    )

    # KPIs
    kpis = {
        'total_bookings':  bookings_period.count(),
        'confirmed':       bookings_period.filter(status__in=['CONFIRMED', 'CHECKED_IN', 'COMPLETED']).count(),
        'pending':         bookings_period.filter(status='PENDING').count(),
        'cancelled':       bookings_period.filter(status='CANCELLED').count(),
        'revenue':         bookings_period.filter(
            status__in=['CONFIRMED', 'CHECKED_IN', 'COMPLETED']
        ).aggregate(total=Sum('total_amount'))['total'] or 0,
        'avg_stay':        bookings_period.aggregate(avg=Avg('nights'))['avg'] or 0,
        'total_rooms':     room_ids.count(),
        'total_properties': properties.count(),
    }

    # Taux d'occupation (aujourd'hui)
    today = timezone.now().date()
    occupied_today = Booking.objects.filter(
        room__in=room_ids,
        status__in=['CONFIRMED', 'CHECKED_IN'],
        check_in__lte=today,
        check_out__gt=today,
    ).count()
    total_rooms = kpis['total_rooms'] or 1
    kpis['occupancy_rate'] = round(occupied_today / total_rooms * 100)

    # Reservations recentes
    recent_bookings = Booking.objects.filter(
        room__in=room_ids
    ).select_related('room__property', 'client').order_by('-created_at')[:10]

    # Arrivees et departs du jour
    arrivals_today = Booking.objects.filter(
        room__in=room_ids,
        check_in=today,
        status__in=['CONFIRMED', 'PENDING'],
    ).select_related('room', 'room__property')

    departures_today = Booking.objects.filter(
        room__in=room_ids,
        check_out=today,
        status__in=['CONFIRMED', 'CHECKED_IN'],
    ).select_related('room', 'room__property')

    # Revenus mensuels (graphique)
    all_bookings = Booking.objects.filter(room__in=room_ids)
    monthly_data = _monthly_revenue(all_bookings)

    # ── Stats par etablissement ────────────────────────────────────────────
    props_stats = []
    for prop in properties:
        prop_rooms = Room.objects.filter(property=prop).values_list('id', flat=True)
        prop_bookings = Booking.objects.filter(room__in=prop_rooms)
        revenue = prop_bookings.filter(
            status__in=['CONFIRMED', 'CHECKED_IN', 'COMPLETED']
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        props_stats.append({
            'property': prop,
            'bookings': prop_bookings.count(),
            'revenue':  revenue,
            'rooms':    prop_rooms.count(),
        })

    return render(request, 'dashboard/hotelier.html', {
        'kpis':              kpis,
        'recent_bookings':   recent_bookings,
        'arrivals_today':    arrivals_today,
        'departures_today':  departures_today,
        'monthly_data':      monthly_data,
        'props_stats':       props_stats,
        'properties':        properties,
        'period':            period,
        'start':             start,
        'end':               end,
    })


@hotelier_required
def hotelier_bookings(request):
    """Liste complete des reservations de l'hotelier avec filtres."""
    from properties.models import Property, Room
    from bookings.models import Booking

    user     = request.user
    prop_ids = Property.objects.filter(owner=user).values_list('id', flat=True)
    room_ids = Room.objects.filter(property__in=prop_ids).values_list('id', flat=True)

    qs = Booking.objects.filter(room__in=room_ids).select_related(
        'room__property', 'client'
    ).order_by('-created_at')

    # Filtres
    status    = request.GET.get('status', '')
    search    = request.GET.get('q', '')
    prop_id   = request.GET.get('property', '')
    date_from = request.GET.get('date_from', '')
    date_to   = request.GET.get('date_to', '')

    if status:
        qs = qs.filter(status=status)
    if search:
        qs = qs.filter(
            Q(reference__icontains=search) |
            Q(guest_first_name__icontains=search) |
            Q(guest_last_name__icontains=search) |
            Q(guest_email__icontains=search) |
            Q(guest_phone__icontains=search)
        )
    if prop_id:
        qs = qs.filter(room__property__id=prop_id)
    if date_from:
        qs = qs.filter(check_in__gte=date_from)
    if date_to:
        qs = qs.filter(check_in__lte=date_to)

    from django.core.paginator import Paginator
    paginator = Paginator(qs, 20)
    page_obj  = paginator.get_page(request.GET.get('page', 1))

    from bookings.models import Booking as B
    properties = Property.objects.filter(owner=user)

    return render(request, 'dashboard/hotelier_bookings.html', {
        'page_obj':       page_obj,
        'total':          paginator.count,
        'status_choices': B.Status.choices,
        'properties':     properties,
        'f_status':       status,
        'f_search':       search,
        'f_property':     prop_id,
        'f_date_from':    date_from,
        'f_date_to':      date_to,
    })


@hotelier_required
def hotelier_booking_action(request, ref):
    """Actions sur une reservation : check-in, check-out, confirmation."""
    from bookings.models import Booking, BookingHistory
    prop_ids = request.user.properties.values_list('id', flat=True)
    from properties.models import Room
    room_ids = Room.objects.filter(property__in=prop_ids).values_list('id', flat=True)
    booking  = get_object_or_404(Booking, reference=ref, room__in=room_ids)

    action = request.POST.get('action')
    old_status = booking.status

    if action == 'confirm' and booking.status == 'PENDING':
        booking.status = 'CONFIRMED'
        msg = "Reservation confirmee."
    elif action == 'checkin' and booking.status == 'CONFIRMED':
        booking.status = 'CHECKED_IN'
        msg = "Arrivee enregistree."
    elif action == 'checkout' and booking.status == 'CHECKED_IN':
        booking.status = 'COMPLETED'
        msg = "Depart enregistre. Sejour termine."
    elif action == 'cancel':
        booking.status = 'CANCELLED'
        booking.cancelled_at = timezone.now()
        booking.cancelled_by = request.user
        booking.cancellation_reason = 'OWNER_REQUEST'
        booking.cancellation_notes  = request.POST.get('reason', '')
        msg = "Reservation annulee."
    else:
        messages.error(request, "Action non autorisee.")
        return redirect('dashboard:hotelier_bookings')

    booking.save()
    BookingHistory.objects.create(
        booking=booking, changed_by=request.user,
        old_status=old_status, new_status=booking.status,
        action=f"Action hotelier : {action}",
    )
    messages.success(request, msg)
    return redirect('dashboard:hotelier_bookings')


# DASHBOARD ADMIN

@admin_required
def admin_dashboard(request):
    """Vue globale de la plateforme pour le super-admin."""
    from properties.models import Property
    from bookings.models import Booking
    from payments.models import Payment
    from accounts.models import User, HotelierProfile

    today      = timezone.now().date()
    this_month = today.replace(day=1)

    # KPIs globaux
    kpis = {
        # Utilisateurs
        'total_users':    User.objects.filter(is_active=True).count(),
        'new_users_month': User.objects.filter(
            date_joined__date__gte=this_month
        ).count(),
        'total_clients':   User.objects.filter(role='CLIENT').count(),
        'total_hoteliers': User.objects.filter(role='HOTELIER').count(),

        # Etablissements
        'total_properties': Property.objects.filter(status='ACTIVE').count(),
        'pending_properties': Property.objects.filter(status='PENDING').count(),

        # Reservations
        'total_bookings':   Booking.objects.count(),
        'bookings_month':   Booking.objects.filter(
            created_at__date__gte=this_month
        ).count(),
        'bookings_today':   Booking.objects.filter(
            created_at__date=today
        ).count(),
        'active_stays':     Booking.objects.filter(
            status='CHECKED_IN'
        ).count(),

        # Revenus
        'revenue_total': Booking.objects.filter(
            status__in=['CONFIRMED', 'CHECKED_IN', 'COMPLETED']
        ).aggregate(t=Sum('total_amount'))['t'] or 0,
        'revenue_month': Booking.objects.filter(
            status__in=['CONFIRMED', 'CHECKED_IN', 'COMPLETED'],
            created_at__date__gte=this_month
        ).aggregate(t=Sum('total_amount'))['t'] or 0,

        # Paiements
        'payments_success': Payment.objects.filter(status='SUCCESS').count(),
        'payments_pending': Payment.objects.filter(status='PENDING').count(),
        'payments_failed':  Payment.objects.filter(status='FAILED').count(),

        # Hoteliers en attente
        'pending_hoteliers': HotelierProfile.objects.filter(status='PENDING').count(),
    }

    # ── Reservations recentes (toutes) ────────────────────────────────────
    recent_bookings = Booking.objects.select_related(
        'room__property', 'client'
    ).order_by('-created_at')[:15]

    # ── Hoteliers en attente de validation ────────────────────────────────
    pending_hoteliers = HotelierProfile.objects.filter(
        status='PENDING'
    ).select_related('user').order_by('created_at')

    # ── Etablissements en attente ─────────────────────────────────────────
    pending_properties = Property.objects.filter(
        status='PENDING'
    ).select_related('owner').order_by('created_at')

    # ── Revenus mensuels ──────────────────────────────────────────────────
    all_bookings = Booking.objects.all()
    monthly_data = _monthly_revenue(all_bookings)

    # ── Repartition par methode de paiement ───────────────────────────────
    payment_methods = Payment.objects.filter(
        status='SUCCESS'
    ).values('method').annotate(
        count=Count('id'),
        total=Sum('amount_xaf')
    ).order_by('-total')

    # ── Top etablissements ────────────────────────────────────────────────
    top_properties = Property.objects.filter(
        status='ACTIVE'
    ).annotate(
        booking_count=Count('rooms__bookings'),
        revenue=Sum('rooms__bookings__total_amount',
                    filter=Q(rooms__bookings__status__in=['CONFIRMED','COMPLETED']))
    ).order_by('-booking_count')[:5]

    return render(request, 'dashboard/admin.html', {
        'kpis':               kpis,
        'recent_bookings':    recent_bookings,
        'pending_hoteliers':  pending_hoteliers,
        'pending_properties': pending_properties,
        'monthly_data':       monthly_data,
        'payment_methods':    payment_methods,
        'top_properties':     top_properties,
    })


@admin_required
def admin_validate_hotelier(request, user_id):
    """Approuver ou rejeter un hotelier."""
    from accounts.models import User, HotelierProfile
    hotelier = get_object_or_404(User, id=user_id, role='HOTELIER')
    profile  = get_object_or_404(HotelierProfile, user=hotelier)
    action   = request.POST.get('action')

    if action == 'approve':
        profile.status       = HotelierProfile.Status.APPROVED
        profile.validated_at = timezone.now()
        profile.validated_by = request.user
        profile.save()
        messages.success(request,
            f"Hotelier {hotelier.get_full_name()} approuve avec succes.")
    elif action == 'reject':
        profile.status           = HotelierProfile.Status.REJECTED
        profile.rejection_reason = request.POST.get('reason', '')
        profile.save()
        messages.warning(request,
            f"Hotelier {hotelier.get_full_name()} rejete.")

    return redirect('dashboard:admin')


@admin_required
def admin_validate_property(request, prop_id):
    """Activer ou rejeter un etablissement."""
    from properties.models import Property
    prop   = get_object_or_404(Property, id=prop_id)
    action = request.POST.get('action')

    if action == 'activate':
        prop.status = Property.Status.ACTIVE
        prop.save(update_fields=['status'])
        messages.success(request, f"Etablissement '{prop.name}' active.")
    elif action == 'reject':
        prop.status = Property.Status.SUSPENDED
        prop.save(update_fields=['status'])
        messages.warning(request, f"Etablissement '{prop.name}' suspendu.")

    return redirect('dashboard:admin')


@admin_required
def admin_users(request):
    """Liste et gestion des utilisateurs."""
    from accounts.models import User
    qs = User.objects.order_by('-date_joined')

    role   = request.GET.get('role', '')
    search = request.GET.get('q', '')
    if role:
        qs = qs.filter(role=role)
    if search:
        qs = qs.filter(
            Q(email__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search)
        )

    from django.core.paginator import Paginator
    paginator = Paginator(qs, 25)
    page_obj  = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'dashboard/admin_users.html', {
        'page_obj': page_obj,
        'f_role':   role,
        'f_search': search,
        'roles':    User.Role.choices,
    })


@admin_required
def admin_stats_api(request):
    """Endpoint JSON pour les graphiques du dashboard admin."""
    from bookings.models import Booking
    from payments.models import Payment

    monthly = _monthly_revenue(Booking.objects.all())
    methods = list(Payment.objects.filter(status='SUCCESS').values(
        'method'
    ).annotate(total=Sum('amount_xaf')).order_by('-total'))

    return JsonResponse({
        'monthly_revenue': monthly,
        'payment_methods': [
            {'method': m['method'], 'total': str(m['total'] or 0)}
            for m in methods
        ],
    })