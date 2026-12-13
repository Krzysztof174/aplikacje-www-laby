from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views, api_views, cbv_views
from .viewsets import CategoryViewSet, EventReviewViewSet, EventViewSet, TagViewSet, TicketViewSet

app_name = 'events'

router = DefaultRouter()
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'events', EventViewSet, basename='event')
router.register(r'tags', TagViewSet, basename='tag')
router.register(r'tickets', TicketViewSet, basename='ticket')
router.register(r'reviews', EventReviewViewSet, basename='review')

urlpatterns = [
    path('', views.event_list, name='event-list'),
    path('about/', views.about_view, name='about'),
    path('event/<slug:slug>/', views.event_detail, name='event-detail'),
    path('category/<slug:category_slug>/', views.events_by_category, name='events-by-category'),

    path('api/events/', api_views.event_list_create_api, name='api-event-list-create'),
    path('api/events/<int:pk>/', api_views.event_detail_api, name='api-event-detail'),
    path('api/categories/', api_views.category_list_api, name='api-category-list'),
    path('api/categories/<int:pk>/', api_views.category_detail_api, name='api-category-detail'),
    path('api/tags/', api_views.tag_list_create_api, name='api-tag-list-create'),

    path('api/register/', cbv_views.UserRegisterView.as_view(), name='api-register'),
    path('api/me/', cbv_views.CurrentUserProfileView.as_view(), name='api-me'),
    path('api/change-password/', cbv_views.ChangePasswordView.as_view(), name='api-change-password'),

    path('api/cbv/events/',cbv_views.EventListCreateGenericView.as_view(), name='generic-event-list'),
    path('api/cbv/events/<int:pk>/', cbv_views.EventRetrieveUpdateDestroyGenericView.as_view(), name='generic-event-detail'),

    path('api/v1/summary/', cbv_views.PlatformSummaryAPIView.as_view(), name='platform-summary'),
    path('api/v1/', include(router.urls)),
]
