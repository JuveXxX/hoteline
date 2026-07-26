
from django import template

register = template.Library()

@register.filter
def split(value, delimiter=','):
    """Divise une chaine par un delimiteur."""
    return [v.strip() for v in value.split(delimiter)]

@register.filter
def get_item(dictionary, key):
    """Recupere un element d'un dict par cle."""
    return dictionary.get(key, 0)