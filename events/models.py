import uuid
from decimal import Decimal

from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="Category name")
    slug = models.SlugField(max_length=120, unique=True, verbose_name="Slug (URL)")
    description = models.TextField(blank=True, verbose_name="Category description")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Created at")

    class Meta:
        verbose_name = "Category"
        verbose_name_plural = "Categories"
        ordering = ['name']

    def __str__(self):
        return self.name


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True, verbose_name="Tag name")
    slug = models.SlugField(max_length=60, unique=True, verbose_name="Tag slug")

    class Meta:
        verbose_name = "Tag"
        verbose_name_plural = "Tags"
        ordering = ['name']

    def __str__(self):
        return f"#{self.name}"


class Event(models.Model):
    title = models.CharField(max_length=200, verbose_name="Event title")
    slug = models.SlugField(max_length=220, unique=True, verbose_name="Slug (URL)")
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="events",
        verbose_name="Category"
    )
    organizer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="organized_events",
        verbose_name="Organizer"
    )
    tags = models.ManyToManyField(
        Tag,
        related_name="events",
        blank=True,
        verbose_name="Topic tags"
    )
    description = models.TextField(verbose_name="Detailed description")
    location = models.CharField(max_length=255, verbose_name="Venue / Address / Online link")
    date = models.DateTimeField(verbose_name="Start date and time")
    capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name="Maximum number of attendees"
    )
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0.00,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name="Ticket price (PLN)"
    )
    is_published = models.BooleanField(default=True, verbose_name="Published")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Created at")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Last updated")

    class Meta:
        verbose_name = "Event"
        verbose_name_plural = "Events"
        ordering = ['date']

    def __str__(self):
        return f"{self.title} ({self.date.strftime('%Y-%m-%d %H:%M')})"


class OrganizerProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="User"
    )
    company_name = models.CharField(max_length=150, blank=True, verbose_name="Company / organization name")
    bio = models.TextField(blank=True, verbose_name="About the organizer")
    website = models.URLField(blank=True, verbose_name="Website")
    is_verified = models.BooleanField(default=False, verbose_name="Verified organizer")

    class Meta:
        verbose_name = "Organizer profile"
        verbose_name_plural = "Organizer profiles"

    def __str__(self):
        return f"Profile: {self.user.username} ({self.company_name or 'Private person'})"


class Ticket(models.Model):
    STATUS_CHOICES = (
        ('reserved', 'Reserved'),
        ('confirmed', 'Paid and confirmed'),
        ('used', 'Used at the entrance'),
        ('cancelled', 'Cancelled'),
    )

    ticket_code = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        unique=True,
        verbose_name="Unique ticket code (UUID)"
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='tickets',
        verbose_name="Event"
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='my_tickets',
        verbose_name="Attendee"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='confirmed', verbose_name="Status")
    purchased_at = models.DateTimeField(auto_now_add=True, verbose_name="Purchased at")

    class Meta:
        verbose_name = "Ticket"
        verbose_name_plural = "Tickets"
        ordering = ['-purchased_at']
        constraints = [
            models.UniqueConstraint(
                fields=['event', 'user'],
                name='unique_event_user_ticket'
            )
        ]

    def __str__(self):
        return f"Ticket {self.ticket_code} -> {self.event.title} ({self.user.username})"


class EventReview(models.Model):
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='reviews',
        verbose_name="Event"
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='event_reviews',
        verbose_name="Review author"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Rating (1-5)"
    )
    comment = models.TextField(verbose_name="Review text")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Created at")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Edited at")

    class Meta:
        verbose_name = "Event review"
        verbose_name_plural = "Event reviews"
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['event', 'user'],
                name='unique_event_user_review'
            )
        ]

    def __str__(self):
        return f"Rating {self.rating}/5 for '{self.event.title}' by {self.user.username}"
