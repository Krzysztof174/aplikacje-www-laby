from datetime import timedelta

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import filters, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from .filters import EventFilter
from .models import Category, Event, EventReview, Tag, Ticket
from .pagination import StandardResultsSetPagination
from .permissions import (
    HasConfirmedTicketForEvent,
    IsAdminOrReadOnly,
    IsEventOrganizerOrAdmin,
    IsOrganizerOrReadOnly,
    IsReviewAuthorOrReadOnly,
    IsTicketOwnerOrEventOrganizer,
)
from .serializers import (
    CategorySerializer,
    EventListSerializer,
    EventModelSerializer,
    EventReviewSerializer,
    RescheduleEventSerializer,
    TagSerializer,
    TicketSerializer,
)

ErrorSerializer = inline_serializer(name='Error', fields={'error': serializers.CharField()})


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        if category.events.exists():
            return Response(
                {"error": "Cannot delete a category that has events assigned to it."},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(responses=EventListSerializer(many=True))
    @action(detail=True, methods=['get'])
    def events(self, request, pk=None):
        category = self.get_object()
        events = category.events.filter(is_published=True).select_related('category', 'organizer').prefetch_related('tags')
        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [IsAdminOrReadOnly]

    @extend_schema(responses=EventListSerializer(many=True))
    @action(detail=True, methods=['get'])
    def events(self, request, pk=None):
        tag = self.get_object()
        events = tag.events.filter(is_published=True).select_related('category', 'organizer').prefetch_related('tags')
        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventModelSerializer
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = EventFilter
    search_fields = ['title', 'description', 'location', 'tags__name']
    ordering_fields = ['date', 'price', 'created_at', 'capacity']
    ordering = ['date']

    def get_queryset(self):
        base_qs = Event.objects.select_related('category', 'organizer').prefetch_related('tags').distinct()
        user = self.request.user

        if user.is_authenticated and user.is_staff:
            return base_qs.all()
        if user.is_authenticated:
            return base_qs.filter(Q(is_published=True) | Q(organizer=user))
        return base_qs.filter(is_published=True)

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'upcoming', 'free_events']:
            permission_classes = [permissions.AllowAny]
        elif self.action in ['create', 'my_organized', 'book']:
            permission_classes = [permissions.IsAuthenticated]
        elif self.action == 'stats':
            permission_classes = [permissions.IsAuthenticated, IsEventOrganizerOrAdmin]
        else:
            permission_classes = [permissions.IsAuthenticated, IsOrganizerOrReadOnly]
        return [permission() for permission in permission_classes]

    def get_serializer_class(self):
        if self.action in ['list', 'upcoming', 'free_events', 'my_organized']:
            return EventListSerializer
        return EventModelSerializer

    def perform_create(self, serializer):
        serializer.save(organizer=self.request.user)

    @action(detail=False, methods=['get'])
    def upcoming(self, request):
        upcoming_events = self.get_queryset().filter(
            is_published=True,
            date__gte=timezone.now()
        ).order_by('date')
        serializer = self.get_serializer(upcoming_events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'])
    def free_events(self, request):
        free_events = self.get_queryset().filter(is_published=True, price=0)
        serializer = self.get_serializer(free_events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(parameters=[OpenApiParameter('is_published', bool, description="Filter by publication status")])
    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def my_organized(self, request):
        events = Event.objects.filter(organizer=request.user).select_related('category', 'organizer').prefetch_related('tags').order_by('-date')
        is_published = request.query_params.get('is_published', '').lower()
        if is_published in ('true', 'false'):
            events = events.filter(is_published=is_published == 'true')
        serializer = self.get_serializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        request=None,
        responses=inline_serializer(
            name='PublishToggle',
            fields={'message': serializers.CharField(), 'is_published': serializers.BooleanField()}
        )
    )
    @action(detail=True, methods=['post'])
    def publish_toggle(self, request, pk=None):
        event = self.get_object()
        event.is_published = not event.is_published
        event.save(update_fields=['is_published', 'updated_at'])
        status_text = "published" if event.is_published else "hidden"
        return Response({
            "message": f"Event '{event.title}' is now {status_text}.",
            "is_published": event.is_published
        }, status=status.HTTP_200_OK)

    @extend_schema(
        request=inline_serializer(name='ManageTags', fields={'tag_id': serializers.IntegerField()}),
        responses={200: TagSerializer(many=True), 400: ErrorSerializer}
    )
    @action(detail=True, methods=['post', 'delete'], url_path='manage-tags')
    def manage_tags(self, request, pk=None):
        event = self.get_object()
        tag_id = request.data.get('tag_id')
        if tag_id is None:
            return Response({"error": "The 'tag_id' field is required."}, status=status.HTTP_400_BAD_REQUEST)
        tag = get_object_or_404(Tag, pk=tag_id)

        if request.method == 'POST':
            event.tags.add(tag)
        else:
            event.tags.remove(tag)
        return Response(TagSerializer(event.tags.all(), many=True).data, status=status.HTTP_200_OK)

    @extend_schema(request=None, responses={201: EventModelSerializer})
    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        original = self.get_object()
        new_event = Event.objects.create(
            title=f"{original.title} (Copy)",
            slug=f"{original.slug}-copy-{int(timezone.now().timestamp())}",
            category=original.category,
            organizer=request.user,
            description=original.description,
            location=original.location,
            date=original.date + timedelta(days=7),
            capacity=original.capacity,
            price=original.price,
            is_published=False,
        )
        new_event.tags.set(original.tags.all())
        serializer = EventModelSerializer(new_event)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Book a ticket",
        description="Books a ticket for the event inside a transaction that locks the event row, which prevents overbooking.",
        request=None,
        responses={
            201: OpenApiResponse(
                response=inline_serializer(
                    name='BookingResult',
                    fields={'message': serializers.CharField(), 'ticket': TicketSerializer()}
                ),
                description="Ticket booked."
            ),
            400: OpenApiResponse(response=ErrorSerializer, description="Event not published or the user already holds an active ticket."),
            401: OpenApiResponse(description="Authentication required."),
            409: OpenApiResponse(response=ErrorSerializer, description="The event is sold out."),
        }
    )
    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated])
    def book(self, request, pk=None):
        with transaction.atomic():
            event = Event.objects.select_for_update().get(pk=self.get_object().pk)

            if not event.is_published:
                return Response(
                    {"error": "You cannot book a ticket for an unpublished event."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            existing_ticket = Ticket.objects.filter(event=event, user=request.user).first()

            if existing_ticket and existing_ticket.status in ['reserved', 'confirmed', 'used']:
                return Response(
                    {"error": "You already hold an active ticket for this event."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            active_tickets_count = event.tickets.filter(
                status__in=['reserved', 'confirmed', 'used']
            ).count()

            if active_tickets_count >= event.capacity:
                return Response(
                    {"error": "There are no seats left for this event (sold out)."},
                    status=status.HTTP_409_CONFLICT
                )

            if existing_ticket and existing_ticket.status == 'cancelled':
                existing_ticket.status = 'confirmed'
                existing_ticket.save(update_fields=['status'])
                ticket = existing_ticket
            else:
                ticket = Ticket.objects.create(event=event, user=request.user, status='confirmed')

        serializer = TicketSerializer(ticket)
        return Response(
            {"message": "Booking completed successfully!", "ticket": serializer.data},
            status=status.HTTP_201_CREATED
        )

    @extend_schema(
        summary="Event sales and attendance report",
        description="Ticket sales, check-in attendance, revenue and review statistics. Available to the event organizer and administrators.",
        responses={
            200: OpenApiResponse(
                response=inline_serializer(
                    name='EventStats',
                    fields={
                        'event_id': serializers.IntegerField(),
                        'title': serializers.CharField(),
                        'capacity': serializers.IntegerField(),
                        'tickets_sold': serializers.IntegerField(),
                        'checked_in_attendees': serializers.IntegerField(),
                        'cancelled_tickets': serializers.IntegerField(),
                        'available_seats': serializers.IntegerField(),
                        'occupancy_rate_percent': serializers.FloatField(),
                        'total_revenue_pln': serializers.FloatField(),
                        'reviews_count': serializers.IntegerField(),
                        'average_rating': serializers.FloatField(allow_null=True),
                    }
                ),
                description="Event report."
            ),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="The user is not the organizer of this event."),
        }
    )
    @action(detail=True, methods=['get'], permission_classes=[permissions.IsAuthenticated, IsEventOrganizerOrAdmin])
    def stats(self, request, pk=None):
        event = self.get_object()

        ticket_metrics = event.tickets.aggregate(
            active_count=Count('id', filter=Q(status__in=['confirmed', 'used'])),
            checked_in_count=Count('id', filter=Q(status='used')),
            cancelled_count=Count('id', filter=Q(status='cancelled')),
        )
        review_metrics = event.reviews.aggregate(
            average_rating=Avg('rating'),
            reviews_count=Count('id')
        )

        tickets_sold = ticket_metrics['active_count']
        total_revenue = tickets_sold * event.price
        occupancy_rate = round((tickets_sold / event.capacity) * 100, 2) if event.capacity > 0 else 0.0

        return Response({
            "event_id": event.id,
            "title": event.title,
            "capacity": event.capacity,
            "tickets_sold": tickets_sold,
            "checked_in_attendees": ticket_metrics['checked_in_count'],
            "cancelled_tickets": ticket_metrics['cancelled_count'],
            "available_seats": max(0, event.capacity - tickets_sold),
            "occupancy_rate_percent": occupancy_rate,
            "total_revenue_pln": float(total_revenue),
            "reviews_count": review_metrics['reviews_count'],
            "average_rating": round(review_metrics['average_rating'], 2) if review_metrics['average_rating'] else None,
        }, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Reschedule an event",
        description="Moves the event to a new future date inside a transaction and reports how many confirmed attendees are affected.",
        request=RescheduleEventSerializer,
        responses={
            200: OpenApiResponse(
                response=inline_serializer(
                    name='RescheduleResult',
                    fields={
                        'message': serializers.CharField(),
                        'old_date': serializers.DateTimeField(),
                        'new_date': serializers.DateTimeField(),
                        'affected_participants_count': serializers.IntegerField(),
                    }
                ),
                description="Event rescheduled."
            ),
            400: OpenApiResponse(description="Invalid or past date."),
            401: OpenApiResponse(description="Authentication required."),
            403: OpenApiResponse(description="The user is not the organizer of this event."),
        }
    )
    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated, IsOrganizerOrReadOnly])
    def reschedule(self, request, pk=None):
        target = self.get_object()
        serializer = RescheduleEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_date = serializer.validated_data['new_date']

        with transaction.atomic():
            event = Event.objects.select_for_update().get(pk=target.pk)
            old_date = event.date
            event.date = new_date
            event.save(update_fields=['date', 'updated_at'])
            affected_tickets = event.tickets.filter(status='confirmed').count()

        return Response({
            "message": f"Event '{event.title}' has been rescheduled.",
            "old_date": old_date,
            "new_date": event.date,
            "affected_participants_count": affected_tickets,
        }, status=status.HTTP_200_OK)


class TicketViewSet(viewsets.ModelViewSet):
    serializer_class = TicketSerializer
    permission_classes = [permissions.IsAuthenticated, IsTicketOwnerOrEventOrganizer]
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        base_qs = Ticket.objects.select_related('event', 'event__organizer', 'user')
        if getattr(self, 'swagger_fake_view', False):
            return base_qs.none()
        if user.is_staff:
            return base_qs.all()
        return base_qs.filter(Q(user=user) | Q(event__organizer=user))

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(responses={405: ErrorSerializer})
    def destroy(self, request, *args, **kwargs):
        return Response(
            {"error": "Physically deleting tickets is blocked. Use the /cancel/ action."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED
        )

    @extend_schema(
        summary="Check a ticket in at the entrance",
        description="Marks a confirmed ticket as used. Only the organizer of the event or an administrator can do this.",
        request=None,
        responses={
            200: OpenApiResponse(response=TicketSerializer, description="Ticket checked in."),
            400: OpenApiResponse(response=ErrorSerializer, description="The ticket is cancelled or already used."),
            403: OpenApiResponse(response=ErrorSerializer, description="The user is not the event organizer."),
        }
    )
    @action(detail=True, methods=['post'])
    def check_in(self, request, pk=None):
        ticket = self.get_object()
        if not (ticket.event.organizer == request.user or request.user.is_staff):
            return Response(
                {"error": "Only the event organizer can check a ticket in at the entrance."},
                status=status.HTTP_403_FORBIDDEN
            )
        if ticket.status == 'cancelled':
            return Response({"error": "This ticket has been cancelled and cannot be checked in."}, status=status.HTTP_400_BAD_REQUEST)
        if ticket.status == 'used':
            return Response({"error": "This ticket has already been used."}, status=status.HTTP_400_BAD_REQUEST)
        if ticket.status != 'confirmed':
            return Response({"error": "Only confirmed tickets can be checked in."}, status=status.HTTP_400_BAD_REQUEST)

        ticket.status = 'used'
        ticket.save(update_fields=['status'])
        return Response(self.get_serializer(ticket).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Cancel a ticket",
        description="Cancels the ticket. Only the ticket owner or an administrator can do this, at least 24 hours before the event starts.",
        request=None,
        responses={
            200: OpenApiResponse(response=TicketSerializer, description="Ticket cancelled."),
            400: OpenApiResponse(response=ErrorSerializer, description="Less than 24 hours before the event, or the ticket cannot be cancelled."),
            403: OpenApiResponse(response=ErrorSerializer, description="The user is not the ticket owner."),
        }
    )
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        ticket = self.get_object()
        if not (ticket.user == request.user or request.user.is_staff):
            return Response({"error": "Only the ticket owner can cancel this ticket."}, status=status.HTTP_403_FORBIDDEN)
        if ticket.status in ('cancelled', 'used'):
            return Response({"error": f"A ticket with status '{ticket.status}' cannot be cancelled."}, status=status.HTTP_400_BAD_REQUEST)
        if ticket.event.date <= timezone.now() + timedelta(hours=24):
            return Response(
                {"error": "A ticket cannot be cancelled less than 24 hours before the event starts."},
                status=status.HTTP_400_BAD_REQUEST
            )

        ticket.status = 'cancelled'
        ticket.save(update_fields=['status'])
        return Response(self.get_serializer(ticket).data, status=status.HTTP_200_OK)


class EventReviewViewSet(viewsets.ModelViewSet):
    serializer_class = EventReviewSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, HasConfirmedTicketForEvent, IsReviewAuthorOrReadOnly]

    def get_queryset(self):
        queryset = EventReview.objects.select_related('event', 'user')
        event_id = self.request.query_params.get('event')
        if event_id and event_id.isdigit():
            queryset = queryset.filter(event_id=event_id)
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
