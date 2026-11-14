# EventSerializer – shell test

All commands were run in `python manage.py shell` against the EventHub development database.

## 1. Serialization (Model → Python dict → JSON)

```python
import io
from events.models import Event
from events.serializers import EventSerializer
from rest_framework.renderers import JSONRenderer

event = Event.objects.first()
serializer = EventSerializer(event)
print(serializer.data)
json_bytes = JSONRenderer().render(serializer.data)
print(json_bytes)
```

Output:

```text
{'id': 2, 'title': 'Django Meetup', 'slug': 'django-meetup', 'category_id': 1, 'organizer_id': 1, 'description': 'Evening meetup for Django developers', 'location': 'Krakow, Hub:Raum', 'date': '2026-11-05T17:00:00Z', 'capacity': 40, 'price': '0.00', 'is_published': False, 'created_at': '2026-10-18T16:21:13.067743Z'}
b'{"id":2,"title":"Django Meetup","slug":"django-meetup","category_id":1,"organizer_id":1,"description":"Evening meetup for Django developers","location":"Krakow, Hub:Raum","date":"2026-11-05T17:00:00Z","capacity":40,"price":"0.00","is_published":false,"created_at":"2026-10-18T16:21:13.067743Z"}'
```

## 2. Deserialization with a new object saved to the database (JSON → dict → Model)

```python
from rest_framework.parsers import JSONParser

stream = io.BytesIO(json_bytes)
data = JSONParser().parse(stream)
data['title'] = "New Python Workshops"
data['slug'] = "new-python-workshops"

deserializer = EventSerializer(data=data)
if deserializer.is_valid():
    print("Data is valid!")
    print(deserializer.validated_data)
    new_event = deserializer.save()
    print(f"Created event with id={new_event.id}")
else:
    print("Validation errors:", deserializer.errors)
```

Output:

```text
Data is valid!
{'title': 'New Python Workshops', 'slug': 'new-python-workshops', 'category': <Category: Technology>, 'organizer': <User: superuser>, 'description': 'Evening meetup for Django developers', 'location': 'Krakow, Hub:Raum', 'date': datetime.datetime(2026, 11, 5, 17, 0, tzinfo=zoneinfo.ZoneInfo(key='UTC')), 'capacity': 40, 'price': Decimal('0.00'), 'is_published': False}
Created event with id=6
```

The read-only fields `id` and `created_at` from the input are ignored, and `category_id` / `organizer_id` are resolved into `Category` and `User` instances through `source=`.

## 3. Deserialization with invalid data

### 3a. Empty title and negative capacity

```python
bad_serializer = EventSerializer(data={'title': '', 'capacity': -5})
print("Is valid?", bad_serializer.is_valid())
print("Errors:", bad_serializer.errors)
```

Output:

```text
Is valid? False
Errors: {'title': [ErrorDetail(string='This field may not be blank.', code='blank')], 'slug': [ErrorDetail(string='This field is required.', code='required')], 'category_id': [ErrorDetail(string='This field is required.', code='required')], 'organizer_id': [ErrorDetail(string='This field is required.', code='required')], 'description': [ErrorDetail(string='This field is required.', code='required')], 'location': [ErrorDetail(string='This field is required.', code='required')], 'date': [ErrorDetail(string='This field is required.', code='required')], 'capacity': [ErrorDetail(string='Ensure this value is greater than or equal to 1.', code='min_value')]}
```

### 3b. Missing category, wrong date format and non-existent organizer

```python
invalid = dict(data)
invalid['slug'] = "broken-event"
invalid.pop('category_id')
invalid['date'] = "14.11.2026 18:00"
invalid['organizer_id'] = 9999

bad_serializer = EventSerializer(data=invalid)
print("Is valid?", bad_serializer.is_valid())
print("Errors:", bad_serializer.errors)
```

Output:

```text
Is valid? False
Errors: {'category_id': [ErrorDetail(string='This field is required.', code='required')], 'organizer_id': [ErrorDetail(string='Invalid pk "9999" - object does not exist.', code='does_not_exist')], 'date': [ErrorDetail(string='Datetime has wrong format. Use one of these formats instead: YYYY-MM-DDThh:mm[:ss[.uuuuuu]][+HH:MM|-HH:MM|Z].', code='invalid')]}
```
