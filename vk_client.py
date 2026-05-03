import requests
import random
from config import VK_USER_TOKEN, SEARCH_AGE_RANGE, PHOTOS_COUNT, OFFSET_STEP, MAX_CANDIDATES

class VKClient:
    API_URL = 'https://api.vk.com/method/'
    VERSION = '5.131'

    def __init__(self, token=VK_USER_TOKEN):
        self.token = token

    def _request(self, method, params):
        params['access_token'] = self.token
        params['v'] = self.VERSION
        response = requests.get(self.API_URL + method, params=params)
        data = response.json()
        if 'error' in data:
            raise Exception(f"VK API error: {data['error']['error_msg']}")
        return data['response']

    def get_user_info(self, user_id):
        """Получить информацию о пользователе по его ID"""
        params = {'user_ids': user_id, 'fields': 'bdate,sex,city'}
        users = self._request('users.get', params)
        if not users:
            return None
        user = users[0]
        age = None
        if 'bdate' in user and user['bdate'].count('.') == 2:
            # приблизительный возраст
            birth_year = int(user['bdate'].split('.')[-1])
            from datetime import datetime
            age = datetime.now().year - birth_year
        city = user.get('city', {}).get('title') if 'city' in user else None
        return {
            'vk_id': user['id'],
            'first_name': user['first_name'],
            'last_name': user['last_name'],
            'age': age,
            'city': city,
            'sex': user.get('sex')
        }

    def search_users(self, age, sex, city, offset=0, count=50):
        """
        Поиск людей для знакомств.
        sex: 1 - девушки, 2 - парни (инвертируем относительно пола пользователя)
        """
        target_sex = 2 if sex == 1 else 1  # ищем противоположный пол
        age_from = max(16, age - SEARCH_AGE_RANGE)
        age_to = age + SEARCH_AGE_RANGE
        params = {
            'count': count,
            'offset': offset,
            'sex': target_sex,
            'age_from': age_from,
            'age_to': age_to,
            'has_photo': 1,
            'city': city if city else '',
            'fields': 'id,first_name,last_name,photo_max,domain',
            'status': '1'  # не в сети? можно убрать
        }
        # Если город не задан, ищем без города
        if not city:
            del params['city']
        return self._request('users.search', params)

    def get_photos(self, owner_id, album_id='profile'):
        """Получить фотографии пользователя с количеством лайков"""
        params = {
            'owner_id': owner_id,
            'album_id': album_id,
            'extended': 1,
            'photo_sizes': 0,
            'count': 50
        }
        photos = self._request('photos.get', params)['items']
        # Сортируем по лайкам (лайки + репосты?) используем likes.count
        sorted_photos = sorted(photos, key=lambda x: x['likes']['count'], reverse=True)
        top_photos = sorted_photos[:PHOTOS_COUNT]
        # Возвращаем список attachment строк: photo{owner_id}_{photo_id}
        attachments = [f"photo{photo['owner_id']}_{photo['id']}" for photo in top_photos]
        return attachments

    def get_candidates(self, user_info, limit=MAX_CANDIDATES):
        """Получить список кандидатов с обходом лимита 1000 через offset"""
        candidates = []
        offset = 0
        while offset < limit:
            resp = self.search_users(user_info['age'], user_info['sex'], user_info['city'], offset=offset, count=min(100, limit-offset))
            items = resp.get('items', [])
            if not items:
                break
            candidates.extend(items)
            offset += len(items)
            if len(candidates) >= limit:
                candidates = candidates[:limit]
                break
        return candidates