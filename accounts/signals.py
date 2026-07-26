from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import User, ClientProfile, HotelierProfile
 
 
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Crée automatiquement le profil correspondant au rôle."""
    if created:
        if instance.role == User.Role.CLIENT:
            ClientProfile.objects.get_or_create(user=instance)
        elif instance.role == User.Role.HOTELIER:
            HotelierProfile.objects.get_or_create(user=instance)