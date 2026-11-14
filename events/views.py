from django.http import HttpResponse
from django.shortcuts import render, get_object_or_404
from .models import Event, Category


def about_view(request):
    return HttpResponse(
        "EventHub lets organizers create and publish events such as conferences, workshops and concerts, "
        "lets attendees buy tickets for them, and allows everyone to rate and review the events they attended."
    )


def event_list(request):
    events = Event.objects.filter(is_published=True).select_related('category', 'organizer')
    q = request.GET.get('q', '').strip()
    if q:
        events = events.filter(title__icontains=q)
    return render(request, 'events/event_list.html', {
        'events': events,
        'categories': Category.objects.all(),
        'q': q,
    })


def event_detail(request, slug):
    event = get_object_or_404(
        Event.objects.select_related('category', 'organizer'),
        slug=slug,
        is_published=True
    )
    related_events = (
        Event.objects.filter(category=event.category, is_published=True)
        .exclude(id=event.id)
        .select_related('category')[:3]
    )
    return render(request, 'events/event_detail.html', {
        'event': event,
        'related_events': related_events,
    })


def events_by_category(request, category_slug):
    category = get_object_or_404(Category, slug=category_slug)
    events = category.events.filter(is_published=True).select_related('category', 'organizer')
    return render(request, 'events/event_list.html', {
        'events': events,
        'categories': Category.objects.all(),
        'current_category': category,
    })
