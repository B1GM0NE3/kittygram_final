import datetime as dt
from http import HTTPStatus

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()


class CatsAPITestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='auth_user')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_list_exists(self):
        """Проверка доступности списка котиков."""
        response = self.client.get('/api/cats/')
        self.assertEqual(response.status_code, HTTPStatus.OK)

    def test_list_requires_authentication(self):
        """Анонимный пользователь не может получить список котиков."""
        response = APIClient().get('/api/cats/')
        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_create_cat_with_achievement(self):
        """Авторизованный пользователь может добавить котика."""
        payload = {
            'name': 'Барсик',
            'color': '#FFFFFF',
            'birth_year': 2020,
            'achievements': [
                {'achievement_name': 'Ловец мышей'},
            ],
        }
        response = self.client.post('/api/cats/', payload, format='json')

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        self.assertEqual(response.data['color'], 'white')
        self.assertEqual(response.data['owner'], self.user.id)
        self.assertEqual(
            response.data['age'],
            dt.datetime.now().year - payload['birth_year'],
        )
        achievement_names = [
            item['achievement_name'] for item in response.data['achievements']
        ]
        self.assertEqual(achievement_names, ['Ловец мышей'])
        self.assertIsNone(response.data['image_url'])
