from rest_framework import permissions
from .models import Ticket


class IsAdminOrReadOnly(permissions.BasePermission):
    message = "Only administrators can modify the category and tag dictionaries."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_staff)


class IsOrganizerOrReadOnly(permissions.BasePermission):
    message = "You are not the organizer of this event. You are not allowed to modify it."

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.organizer == request.user or request.user.is_staff


class IsEventOrganizerOrAdmin(permissions.BasePermission):
    message = "Only the organizer of this event can access this resource."

    def has_object_permission(self, request, view, obj):
        return obj.organizer == request.user or request.user.is_staff


class IsTicketOwnerOrEventOrganizer(permissions.BasePermission):
    message = "Only the ticket owner or the event organizer can access this ticket."

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        return obj.user == request.user or obj.event.organizer == request.user


class IsReviewAuthorOrReadOnly(permissions.BasePermission):
    message = "Only the author of this review can modify or delete it."

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.user == request.user or request.user.is_staff


class HasConfirmedTicketForEvent(permissions.BasePermission):
    message = "You can only review an event for which you hold a confirmed or used ticket."

    def has_permission(self, request, view):
        if request.method != 'POST':
            return True
        event_id = request.data.get('event')
        if not str(event_id or '').isdigit():
            return True
        return Ticket.objects.filter(
            event_id=event_id,
            user=request.user,
            status__in=['confirmed', 'used']
        ).exists()
