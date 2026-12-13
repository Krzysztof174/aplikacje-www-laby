from datetime import timedelta
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from events.models import Category, Tag, Event, Ticket


class EventHubAPITestCase(APITestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username='organizer', password='SafePassword123!')
        self.attendee = User.objects.create_user(username='attendee', password='SafePassword123!')

        self.category = Category.objects.create(name="Technology", slug="technology")
        self.tag = Tag.objects.create(name="Python", slug="python")

        self.event = Event.objects.create(
            title="Django 6 Workshops",
            slug="django-6-workshops",
            category=self.category,
            organizer=self.organizer,
            description="An intensive workshop on backend architecture in Python.",
            location="Olsztyn, Sloneczna 54",
            date=timezone.now() + timedelta(days=7),
            capacity=2,
            price=100.00,
            is_published=True
        )
        self.event.tags.add(self.tag)

    def test_get_event_list_anonymous(self):
        response = self.client.get('/events/api/v1/events/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['title'], "Django 6 Workshops")

    def test_create_event_unauthorized(self):
        payload = {
            "title": "Unauthorized Meetup",
            "slug": "unauthorized-meetup",
            "category": self.category.id,
            "description": "A detailed event description longer than twenty characters.",
            "location": "Warsaw",
            "date": (timezone.now() + timedelta(days=5)).isoformat(),
            "capacity": 20,
            "price": "0.00"
        }
        response = self.client.post('/events/api/v1/events/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_book_ticket_flow_and_overbooking_protection(self):
        book_url = f'/events/api/v1/events/{self.event.id}/book/'

        self.client.force_authenticate(user=self.attendee)
        res1 = self.client.post(book_url)
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)

        res2 = self.client.post(book_url)
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

        user2 = User.objects.create_user(username='user2', password='SafePassword123!')
        self.client.force_authenticate(user=user2)
        res3 = self.client.post(book_url)
        self.assertEqual(res3.status_code, status.HTTP_201_CREATED)

        user3 = User.objects.create_user(username='user3', password='SafePassword123!')
        self.client.force_authenticate(user=user3)
        res4 = self.client.post(book_url)
        self.assertEqual(res4.status_code, status.HTTP_409_CONFLICT)

    def test_update_event_by_non_organizer_returns_403(self):
        self.client.force_authenticate(user=self.attendee)
        response = self.client.patch(
            f'/events/api/v1/events/{self.event.id}/',
            {"price": "1.00"},
            format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.event.refresh_from_db()
        self.assertEqual(self.event.price, 100)

    def test_filter_events_by_price_range_and_available_seats(self):
        Event.objects.create(
            title="Expensive Conference",
            slug="expensive-conference",
            category=self.category,
            organizer=self.organizer,
            description="A premium conference with a high ticket price.",
            location="Krakow",
            date=timezone.now() + timedelta(days=10),
            capacity=100,
            price=500.00,
            is_published=True
        )
        sold_out = Event.objects.create(
            title="Sold Out Meetup",
            slug="sold-out-meetup",
            category=self.category,
            organizer=self.organizer,
            description="A small meetup that is already fully booked.",
            location="Gdansk",
            date=timezone.now() + timedelta(days=3),
            capacity=1,
            price=80.00,
            is_published=True
        )
        Ticket.objects.create(event=sold_out, user=self.attendee, status='confirmed')

        response = self.client.get('/events/api/v1/events/?min_price=50&max_price=150')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {item['slug'] for item in response.data['results']},
            {"django-6-workshops", "sold-out-meetup"}
        )

        response = self.client.get('/events/api/v1/events/?min_price=50&max_price=150&has_available_seats=true')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([item['slug'] for item in response.data['results']], ["django-6-workshops"])

        response = self.client.get('/events/api/v1/events/?has_available_seats=false')
        self.assertEqual([item['slug'] for item in response.data['results']], ["sold-out-meetup"])

    def test_review_event_requires_confirmed_ticket(self):
        payload = {"event": self.event.id, "rating": 5, "comment": "Great workshop!"}
        self.client.force_authenticate(user=self.attendee)

        response = self.client.post('/events/api/v1/reviews/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        booking = self.client.post(f'/events/api/v1/events/{self.event.id}/book/')
        self.assertEqual(booking.status_code, status.HTTP_201_CREATED)

        response = self.client.post('/events/api/v1/reviews/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['user_username'], 'attendee')

        response = self.client.post('/events/api/v1/reviews/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cancel_ticket_less_than_24h_before_event_fails(self):
        soon_event = Event.objects.create(
            title="Last Minute Talk",
            slug="last-minute-talk",
            category=self.category,
            organizer=self.organizer,
            description="A talk that starts in twelve hours from now.",
            location="Olsztyn",
            date=timezone.now() + timedelta(hours=12),
            capacity=10,
            price=0,
            is_published=True
        )
        self.client.force_authenticate(user=self.attendee)
        booking = self.client.post(f'/events/api/v1/events/{soon_event.id}/book/')
        self.assertEqual(booking.status_code, status.HTTP_201_CREATED)
        ticket_id = booking.data['ticket']['id']

        response = self.client.post(f'/events/api/v1/tickets/{ticket_id}/cancel/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Ticket.objects.get(pk=ticket_id).status, 'confirmed')
