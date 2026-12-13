from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import permissions, status
from django.shortcuts import get_object_or_404
from .models import Event, Category, Tag
from .permissions import IsAdminOrReadOnly
from .serializers import EventModelSerializer, EventListSerializer, CategorySerializer, TagSerializer


@extend_schema(
    methods=['GET'],
    parameters=[
        OpenApiParameter('category', int),
        OpenApiParameter('tag', str),
        OpenApiParameter('free', bool),
    ],
    responses=EventListSerializer(many=True)
)
@extend_schema(methods=['POST'], request=EventModelSerializer, responses={201: EventModelSerializer})
@api_view(['GET', 'POST'])
def event_list_create_api(request):
    if request.method == 'GET':
        events = Event.objects.select_related('category', 'organizer').prefetch_related('tags').all()

        category_id = request.query_params.get('category')
        if category_id:
            events = events.filter(category_id=category_id)

        tag_slug = request.query_params.get('tag')
        if tag_slug:
            events = events.filter(tags__slug=tag_slug)

        if request.query_params.get('free', '').lower() == 'true':
            events = events.filter(price=0)

        serializer = EventListSerializer(events, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'POST':
        serializer = EventModelSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(organizer=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=EventModelSerializer, responses=EventModelSerializer)
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
def event_detail_api(request, pk):
    queryset = Event.objects.select_related('category', 'organizer').prefetch_related('tags')
    event = get_object_or_404(queryset, pk=pk)

    if request.method not in permissions.SAFE_METHODS and not (event.organizer == request.user or request.user.is_staff):
        return Response(
            {"detail": "You are not the organizer of this event. You are not allowed to modify it."},
            status=status.HTTP_403_FORBIDDEN
        )

    if request.method == 'GET':
        serializer = EventModelSerializer(event)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'PUT':
        serializer = EventModelSerializer(event, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'PATCH':
        serializer = EventModelSerializer(event, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'DELETE':
        event.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=CategorySerializer, responses=CategorySerializer(many=True))
@api_view(['GET', 'POST'])
@permission_classes([IsAdminOrReadOnly])
def category_list_api(request):
    if request.method == 'GET':
        categories = Category.objects.all()
        serializer = CategorySerializer(categories, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'POST':
        serializer = CategorySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=CategorySerializer, responses=CategorySerializer)
@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAdminOrReadOnly])
def category_detail_api(request, pk):
    category = get_object_or_404(Category, pk=pk)

    if request.method == 'GET':
        serializer = CategorySerializer(category)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method in ('PUT', 'PATCH'):
        serializer = CategorySerializer(category, data=request.data, partial=request.method == 'PATCH')
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'DELETE':
        if category.events.exists():
            return Response(
                {"error": "Cannot delete a category that has events assigned to it."},
                status=status.HTTP_400_BAD_REQUEST
            )
        category.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=TagSerializer, responses=TagSerializer(many=True))
@api_view(['GET', 'POST'])
@permission_classes([IsAdminOrReadOnly])
def tag_list_create_api(request):
    if request.method == 'GET':
        tags = Tag.objects.order_by('name')
        serializer = TagSerializer(tags, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'POST':
        serializer = TagSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
