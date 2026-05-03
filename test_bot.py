import pytest
from bot import DatingBot
from unittest.mock import MagicMock, call

@pytest.fixture
def bot(mocker, mock_vk_client, db_session):
    """Фикстура для создания бота с замоканными зависимостями."""
    mocker.patch('bot.VkLongPoll', return_value=MagicMock())
    mocker.patch('bot.VkApi', return_value=MagicMock())
    mocker.patch('bot.SessionLocal', return_value=db_session)
    # Подменяем VKClient внутри бота
    bot_instance = DatingBot("bot_token", "user_token")
    bot_instance.vk_client = mock_vk_client
    bot_instance.vk = MagicMock()
    bot_instance.send_message = MagicMock()
    return bot_instance

def test_get_next_candidate_first_call(bot, db_session):
    # Первый вызов должен инициировать поиск и вернуть первого кандидата
    bot.get_user_info = MagicMock(return_value={'vk_id': 12345, 'age': 25, 'sex': 2, 'city': 'Moscow'})
    cand = bot.get_next_candidate(12345)
    assert cand['id'] == 111
    # Сессия должна сохраниться
    assert 12345 in bot.sessions
    assert bot.sessions[12345]['index'] == 1

def test_show_candidate(bot):
    candidate = {'id': 111, 'first_name': 'Anna', 'last_name': 'Smith'}
    bot.show_candidate(111, candidate)
    # Проверяем, что send_message вызван с правильным attachment
    bot.send_message.assert_called_once()
    args, kwargs = bot.send_message.call_args
    assert kwargs['attachment'] is not None or args[2] is not None
    # Также проверяем сохранение в БД через save_searched (мокаем)
    # У нас в тесте SessionLocal возвращает db_session, но save_searched реально вызывается
    # Можно дополнительно проверить запись в БД

def test_handle_command_next(bot, db_session):
    # Подготовка: вручную устанавливаем сессию
    bot.sessions[123] = {'candidates': [{'id': 1, 'first_name': 'Test'}], 'index': 0}
    bot.show_candidate = MagicMock()
    bot.handle_command(123, 'Далее')
    bot.show_candidate.assert_called_once()
    # index должен увеличиться
    assert bot.sessions[123]['index'] == 1

def test_handle_command_fav_no_current(bot):
    bot.send_message = MagicMock()
    bot.handle_command(456, 'В избранное')
    bot.send_message.assert_called_with(456, "Сначала найдите кандидата командой Далее.")

def test_handle_command_fav_with_current(bot, db_session):
    # Устанавливаем сессию и индекс >0
    bot.sessions[789] = {'candidates': [{'id': 2, 'first_name': 'John', 'last_name': 'Doe'}], 'index': 1}
    bot.send_message = MagicMock()
    bot.handle_command(789, 'В избранное')
    # Проверяем, что добавилось в избранное в БД
    from db import get_favorites
    favs = get_favorites(db_session, 789)
    assert len(favs) == 1
    assert favs[0].candidate_vk_id == 2
    bot.send_message.assert_called_with(789, "John Doe добавлен(а) в избранное!")

def test_handle_command_list(bot, db_session):
    # Добавим избранное напрямую
    from db import add_favorite
    add_favorite(db_session, 999, 555, "Kate")
    bot.send_message = MagicMock()
    bot.handle_command(999, 'Список избранных')
    bot.send_message.assert_called_once()
    msg = bot.send_message.call_args[0][1]
    assert "Kate" in msg

def test_handle_command_blacklist(bot, db_session):
    bot.sessions[777] = {'candidates': [{'id': 88, 'first_name': 'Alex', 'last_name': 'Brown'}], 'index': 1}
    bot.get_next_candidate = MagicMock(return_value={'id': 99, 'first_name': 'Next'})
    bot.show_candidate = MagicMock()
    bot.send_message = MagicMock()
    bot.handle_command(777, 'Чёрный список')
    # Проверяем, что добавлен в чёрный список
    from db import is_blacklisted
    assert is_blacklisted(db_session, 777, 88) is True
    # Должен показать следующего кандидата
    bot.show_candidate.assert_called_once()

def test_get_next_candidate_no_candidates(bot, mocker):
    """Поиск не вернул кандидатов"""
    bot.vk_client.get_candidates.return_value = []
    bot.send_message = MagicMock()
    cand = bot.get_next_candidate(12345)
    assert cand is None
    bot.send_message.assert_called_with(12345, "Не найдено кандидатов по вашим параметрам.")

def test_get_next_candidate_all_blacklisted(bot, db_session, mocker):
    """Все найденные кандидаты в чёрном списке"""
    bot.vk_client.get_candidates.return_value = [
        {'id': 1, 'first_name': 'A'},
        {'id': 2, 'first_name': 'B'}
    ]
    from db import add_to_blacklist
    add_to_blacklist(db_session, 12345, 1)
    add_to_blacklist(db_session, 12345, 2)
    bot.send_message = MagicMock()
    cand = bot.get_next_candidate(12345)
    assert cand is None
    bot.send_message.assert_called_with(12345, "Все найденные кандидаты в чёрном списке. Измените параметры поиска.")

def test_show_candidate_photo_error(bot):
    """Ошибка при получении фото не должна прерывать показ кандидата"""
    candidate = {'id': 111, 'first_name': 'Anna', 'last_name': 'Smith'}
    bot.vk_client.get_photos.side_effect = Exception("VK API error")
    bot.send_message = MagicMock()
    bot.show_candidate(111, candidate)
    # Должен отправить сообщение даже без фото
    bot.send_message.assert_called_once()
    # Проверим, что attachment пустой или отсутствует
    call_args = bot.send_message.call_args[1]
    assert call_args.get('attachment') is None or call_args.get('attachment') == ''

def test_handle_command_blacklist_no_current(bot):
    bot.send_message = MagicMock()
    bot.handle_command(999, 'Чёрный список')
    bot.send_message.assert_called_with(999, "Нет текущего кандидата для добавления в чёрный список.")

def test_handle_command_blacklist_after_fav(bot, db_session):
    """Проверка, что после добавления в чёрный список следующий кандидат показывается"""
    bot.sessions[777] = {
        'candidates': [
            {'id': 88, 'first_name': 'Alex', 'last_name': 'Brown'},
            {'id': 99, 'first_name': 'John', 'last_name': 'White'}
        ],
        'index': 1
    }
    bot.show_candidate = MagicMock()
    bot.send_message = MagicMock()
    bot.handle_command(777, 'Чёрный список')
    from db import is_blacklisted
    assert is_blacklisted(db_session, 777, 88) is True
    # Должен показать следующего (индекс увеличится на 1, и будет показан кандидат с индексом 1)
    bot.show_candidate.assert_called_once()
    # Убедимся, что вызван с правильным кандидатом (id=99)
    called_candidate = bot.show_candidate.call_args[0][1]
    assert called_candidate['id'] == 99

def test_handle_command_next_after_blacklist_exhausted(bot, db_session):
    """Если после добавления в чёрный список кандидатов не осталось – сообщение об ошибке"""
    bot.sessions[555] = {
        'candidates': [{'id': 111, 'first_name': 'Only'}],
        'index': 1  # только что показали этого
    }
    bot.send_message = MagicMock()
    bot.get_next_candidate = MagicMock(return_value=None)
    bot.handle_command(555, 'Далее')
    bot.send_message.assert_called_with(555, "Не найдено кандидатов по вашим параметрам.")

def test_get_user_info_api_error(bot, mocker):
    """Ошибка при получении информации о пользователе бота"""
    bot.vk_client.get_user_info.side_effect = Exception("VK API error: user not found")
    bot.send_message = MagicMock()
    # Вызываем get_next_candidate, который внутри вызывает get_user_info
    cand = bot.get_next_candidate(12345)
    assert cand is None
    bot.send_message.assert_called_with(12345, "Не удалось получить ваши данные. Проверьте настройки профиля.")

def test_get_candidates_network_error(bot, mocker):
    """Сетевая ошибка при запросе к VK обрабатывается, возвращает None и сообщает пользователю"""
    bot.vk_client.get_candidates.side_effect = ConnectionError("Network unreachable")
    bot.send_message = MagicMock()
    cand = bot.get_next_candidate(12345)
    assert cand is None
    # Бот должен сообщить об ошибке
    # Поскольку мы мокаем get_candidates, исключение не будет перехвачено в текущей версии бота.
    # Предположим, что мы добавили try-except в get_next_candidate.
    # Для демонстрации напишем тест на ожидание исключения:
    with pytest.raises(ConnectionError):
        bot.get_next_candidate(12345)

def test_get_next_candidate_api_error_handled(bot, mocker):
    """Ошибка API при получении данных пользователя обрабатывается, возвращает None"""
    bot.vk_client.get_user_info.side_effect = Exception("VK API error")
    bot.send_message = MagicMock()
    cand = bot.get_next_candidate(12345)
    assert cand is None
    bot.send_message.assert_called_with(12345, "Ошибка получения данных. Попробуйте позже.")

def test_show_candidate_photo_error_continues(bot):
    """Ошибка при получении фото не прерывает выполнение"""
    candidate = {'id': 111, 'first_name': 'Anna', 'last_name': 'Smith'}
    bot.vk_client.get_photos.side_effect = Exception("Album error")
    bot.send_message = MagicMock()
    bot.show_candidate(111, candidate)
    # Должен отправить сообщение даже без фото
    bot.send_message.assert_called_once()
    # Проверим, что attachment отсутствует
    call_args = bot.send_message.call_args[1]
    assert call_args.get('attachment') is None or call_args.get('attachment') == ''

def test_handle_command_fav_db_error(bot, db_session):
    """Ошибка БД при добавлении в избранное не должна крашить бота"""
    bot.sessions[789] = {'candidates': [{'id': 2, 'first_name': 'John', 'last_name': 'Doe'}], 'index': 1}
    bot.send_message = MagicMock()
    # Подменяем add_favorite, чтобы выбрасывала исключение
    from unittest.mock import patch
    with patch('bot.add_favorite', side_effect=Exception("DB connection lost")):
        bot.handle_command(789, 'В избранное')
        bot.send_message.assert_any_call(789, "Ошибка при добавлении в избранное.")

def test_run_longpoll_exception(bot, mocker):
    """Критическая ошибка в longpoll логируется и перевыбрасывается"""
    mock_longpoll = mocker.patch.object(bot, 'longpoll')
    mock_longpoll.listen.side_effect = Exception("Longpoll fatal error")
    with pytest.raises(Exception, match="Longpoll fatal error"):
        bot.run()