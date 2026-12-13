from django.contrib.auth.models import User
from django.db.models import Avg, Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, permissions, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Category, Event, OrganizerProfile, Tag
from .permissions import IsOrganizerOrReadOnly
from .serializers import (
    ChangePasswordSerializer,
    CurrentUserSerializer,
    EventListSerializer,
    EventModelSerializer,
    UserRegistrationSerializer,
)


class EventListAPIView(APIView):
    def get(self, request):
        events = Event.objects.filter(is_published=True).select_related('category', 'organizer').prefetch_related('tags')
        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = EventModelSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(organizer=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class EventListCreateGenericView(generics.ListCreateAPIView):
    queryset = Event.objects.select_related('category', 'organizer').prefetch_related('tags').all()

    def get_serializer_class(self):
        if self.request.method == 'GET':
            return EventListSerializer
        return EventModelSerializer

    def perform_create(self, serializer):
        serializer.save(organizer=self.request.user)


class EventRetrieveUpdateDestroyGenericView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Event.objects.select_related('category', 'organizer').prefetch_related('tags').all()
    serializer_class = EventModelSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOrganizerOrReadOnly]


class PlatformSummaryAPIView(APIView):
    @extend_schema(
        responses=inline_serializer(
            name='PlatformSummary',
            fields={
                'total_published_events': serializers.IntegerField(),
                'upcoming_events_count': serializers.IntegerField(),
                'free_events_count': serializers.IntegerField(),
                'categories_count': serializers.IntegerField(),
                'tags_count': serializers.IntegerField(),
                'average_ticket_price': serializers.FloatField(),
            }
        )
    )
    def get(self, request):
        stats = Event.objects.filter(is_published=True).aggregate(
            total_published_events=Count('id'),
            upcoming_events_count=Count('id', filter=Q(date__gte=timezone.now())),
            free_events_count=Count('id', filter=Q(price=0)),
            average_ticket_price=Avg('price'),
        )
        return Response({
            'total_published_events': stats['total_published_events'],
            'upcoming_events_count': stats['upcoming_events_count'],
            'free_events_count': stats['free_events_count'],
            'categories_count': Category.objects.aggregate(total=Count('id'))['total'],
            'tags_count': Tag.objects.aggregate(total=Count('id'))['total'],
            'average_ticket_price': round(float(stats['average_ticket_price'] or 0), 2),
        }, status=status.HTTP_200_OK)


class UserRegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]


class CurrentUserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = CurrentUserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        OrganizerProfile.objects.get_or_create(user=self.request.user)
        return self.request.user


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ChangePasswordSerializer,
        responses=inline_serializer(name='ChangePasswordResult', fields={'message': serializers.CharField()})
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save()
        return Response({"message": "The password has been changed successfully."}, status=status.HTTP_200_OK)
