import django_filters
from django.db.models import Avg, Count, F, Q
from .models import Event


class EventFilter(django_filters.FilterSet):
    min_price = django_filters.NumberFilter(field_name='price', lookup_expr='gte', label="Minimum price")
    max_price = django_filters.NumberFilter(field_name='price', lookup_expr='lte', label="Maximum price")

    date_from = django_filters.IsoDateTimeFilter(field_name='date', lookup_expr='gte', label="Date from")
    date_to = django_filters.IsoDateTimeFilter(field_name='date', lookup_expr='lte', label="Date to")

    category_slug = django_filters.CharFilter(field_name='category__slug', lookup_expr='exact')
    tag = django_filters.CharFilter(field_name='tags__slug', lookup_expr='exact')

    is_free = django_filters.BooleanFilter(method='filter_is_free', label="Free only")
    has_available_seats = django_filters.BooleanFilter(method='filter_available_seats', label="With available seats only")
    min_rating = django_filters.NumberFilter(method='filter_min_rating', label="Minimum average rating")

    class Meta:
        model = Event
        fields = ['category', 'organizer', 'is_published']

    def filter_is_free(self, queryset, name, value):
        if value is True:
            return queryset.filter(price=0)
        elif value is False:
            return queryset.filter(price__gt=0)
        return queryset

    def filter_available_seats(self, queryset, name, value):
        qs = queryset.annotate(
            sold_tickets=Count(
                'tickets',
                filter=Q(tickets__status__in=['reserved', 'confirmed', 'used']),
                distinct=True
            )
        )
        if value is True:
            return qs.filter(capacity__gt=F('sold_tickets'))
        elif value is False:
            return qs.filter(capacity__lte=F('sold_tickets'))
        return queryset

    def filter_min_rating(self, queryset, name, value):
        return queryset.annotate(avg_rating=Avg('reviews__rating')).filter(avg_rating__gte=value)
