import pytest
from vk_client import VKClient
from unittest.mock import patch

@pytest.fixture
def vk_client():
    return VKClient(token="test_token")

def test_get_user_info_success(vk_client, mocker):
    mock_response = {
        "response": [{
            "id": 1,
            "first_name": "Ivan",
            "last_name": "Ivanov",
            "bdate": "15.03.1990",
            "sex": 2,
            "city": {"title": "Moscow"}
        }]
    }
    mocker.patch.object(vk_client, '_request', return_value=mock_response['response'])
    info = vk_client.get_user_info(1)
    assert info['vk_id'] == 1
    assert info['age'] is not None  # 2026-1990=36
    assert info['city'] == 'Moscow'

def test_search_users(vk_client, mocker):
    mock_response = {"response": {"items": [{"id": 123, "first_name": "Anna"}], "count": 1}}
    mocker.patch.object(vk_client, '_request', return_value=mock_response['response'])
    result = vk_client.search_users(age=25, sex=2, city="Moscow", offset=0, count=10)
    assert result['items'][0]['id'] == 123

def test_get_photos(vk_client, mocker):
    mock_photos = {
        "response": {
            "items": [
                {"id": 1, "owner_id": 111, "likes": {"count": 10}},
                {"id": 2, "owner_id": 111, "likes": {"count": 100}},
                {"id": 3, "owner_id": 111, "likes": {"count": 50}}
            ]
        }
    }
    mocker.patch.object(vk_client, '_request', return_value=mock_photos['response'])
    attachments = vk_client.get_photos(111)
    # Должны вернуть топ-3 (в настройках PHOTOS_COUNT=3, но по факту 3)
    assert len(attachments) == 3
    # Сортировка по убыванию лайков: первый должен быть с id=2 (100 лайков)
    assert attachments[0] == "photo111_2"

def test_get_candidates_handles_offset(vk_client, mocker):
    # Имитируем два запроса с offset, чтобы собрать 150 кандидатов
    def mock_search_side_effect(age, sex, city, offset, count):
        if offset == 0:
            return {"items": [{"id": i} for i in range(100)]}
        elif offset == 100:
            return {"items": [{"id": i} for i in range(100, 150)]}
        else:
            return {"items": []}
    mocker.patch.object(vk_client, 'search_users', side_effect=mock_search_side_effect)
    user_info = {'age': 25, 'sex': 2, 'city': 'Moscow'}
    candidates = vk_client.get_candidates(user_info, limit=150)
    assert len(candidates) == 150

def test_api_error_handling(vk_client, mocker):
    """Тест обработки ошибки VK API (например, неверный токен)"""
    def mock_request_error(method, params):
        raise Exception("VK API error: Access denied")
    mocker.patch.object(vk_client, '_request', side_effect=mock_request_error)
    
    with pytest.raises(Exception, match="VK API error"):
        vk_client.get_user_info(1)

def test_search_users_empty_result(vk_client, mocker):
    """Поиск не дал результатов"""
    mock_empty = {"response": {"items": [], "count": 0}}
    mocker.patch.object(vk_client, '_request', return_value=mock_empty['response'])
    result = vk_client.search_users(25, 2, "Moscow", 0, 10)
    assert result['items'] == []
    assert result['count'] == 0

def test_get_photos_no_photos(vk_client, mocker):
    """У пользователя нет фотографий"""
    mock_no_photos = {"response": {"items": []}}
    mocker.patch.object(vk_client, '_request', return_value=mock_no_photos['response'])
    attachments = vk_client.get_photos(12345)
    assert attachments == []

def test_get_photos_private_album(vk_client, mocker):
    """Альбом закрыт – VK возвращает ошибку"""
    def mock_private_album(*args, **kwargs):
        raise Exception("VK API error: Access denied to album")
    mocker.patch.object(vk_client, '_request', side_effect=mock_private_album)
    with pytest.raises(Exception):
        vk_client.get_photos(12345)

def test_get_candidates_empty_list(vk_client, mocker):
    """Поиск кандидатов не дал ни одного"""
    def mock_search_empty(age, sex, city, offset, count):
        return {"items": []}
    mocker.patch.object(vk_client, 'search_users', side_effect=mock_search_empty)
    user_info = {'age': 30, 'sex': 1, 'city': 'SPb'}
    candidates = vk_client.get_candidates(user_info, limit=100)
    assert candidates == []

def test_get_candidates_api_error_during_pagination(vk_client, mocker):
    """Ошибка API во время пагинации (например, первый запрос успешен, второй падает)"""
    def mock_search_partial(age, sex, city, offset, count):
        if offset == 0:
            return {"items": [{"id": i} for i in range(100)]}
        else:
            raise Exception("VK API error: Too many requests")
    mocker.patch.object(vk_client, 'search_users', side_effect=mock_search_partial)
    user_info = {'age': 25, 'sex': 2, 'city': 'Moscow'}
    with pytest.raises(Exception, match="Too many requests"):
        vk_client.get_candidates(user_info, limit=200)    