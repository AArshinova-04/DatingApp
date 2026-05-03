import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
import json
import random
import logging
from datetime import datetime
from config import VK_BOT_TOKEN, VK_USER_TOKEN
from db import SessionLocal, get_user, add_favorite, get_favorites, add_to_blacklist, is_blacklisted, save_searched
from vk_client import VKClient

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DatingBot:
    def __init__(self, bot_token, user_token):
        self.bot_token = bot_token
        self.vk_session = vk_api.VkApi(token=bot_token)
        self.longpoll = VkLongPoll(self.vk_session)
        self.vk = self.vk_session.get_api()
        self.vk_client = VKClient(user_token)
        self.sessions = {}  # {user_id: {'candidates': list, 'index': int}}

    def send_message(self, user_id, text, keyboard=None, attachment=None):
        """Отправка сообщения с обработкой ошибок"""
        try:
            params = {
                'user_id': user_id,
                'message': text,
                'random_id': random.randint(1, 2**31)
            }
            if keyboard:
                params['keyboard'] = keyboard.get_keyboard()
            if attachment:
                params['attachment'] = attachment
            self.vk.messages.send(**params)
        except Exception as e:
            logger.error(f"Ошибка отправки сообщения пользователю {user_id}: {e}")

    def create_keyboard(self):
        keyboard = VkKeyboard(one_time=False)
        keyboard.add_button('Далее', color=VkKeyboardColor.PRIMARY)
        keyboard.add_button('В избранное', color=VkKeyboardColor.POSITIVE)
        keyboard.add_line()
        keyboard.add_button('Список избранных', color=VkKeyboardColor.SECONDARY)
        keyboard.add_button('Чёрный список', color=VkKeyboardColor.NEGATIVE)
        return keyboard

    def get_next_candidate(self, user_id):
        """Возвращает следующего кандидата. При ошибках возвращает None."""
        session_db = None
        try:
            session_db = SessionLocal()
            user = get_user(session_db, user_id)

            # Если сессии нет или кандидаты кончились – запускаем поиск
            if user_id not in self.sessions or self.sessions[user_id]['index'] >= len(self.sessions[user_id]['candidates']):
                # Получаем информацию о пользователе бота
                try:
                    user_info = self.vk_client.get_user_info(user_id)
                    if not user_info:
                        self.send_message(user_id, "Не удалось получить ваши данные. Проверьте настройки профиля.")
                        return None

                    if user:
                        # Обновляем базовые поля
                        user.first_name = user_info.get('first_name', user.first_name)
                        user.last_name = user_info.get('last_name', user.last_name)
                        user.sex = user_info.get('sex', user.sex)

                        # Город
                        city_obj = user_info.get('city')
                        if city_obj and 'title' in city_obj:
                            user.city = city_obj['title']

                        # Возраст из даты рождения
                        bdate = user_info.get('bdate')
                        if bdate and bdate.count('.') == 2:  # формат ДД.ММ.ГГГГ
                            try:
                                birth_date = datetime.strptime(bdate, '%d.%m.%Y')
                                today = datetime.now()
                                age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
                                user.age = age
                            except ValueError:
                                pass

                        session_db.commit()  # Сохраняем изменения

                except Exception as e:
                    logger.error(f"Ошибка получения данных пользователя {user_id}: {e}")
                    self.send_message(user_id, "Ошибка получения данных. Попробуйте позже.")
                    return None

                # Ищем кандидатов
                try:
                    candidates = self.vk_client.get_candidates(user_info)
                except Exception as e:
                    logger.error(f"Ошибка поиска кандидатов для {user_id}: {e}")
                    self.send_message(user_id, "Ошибка поиска кандидатов. Попробуйте позже.")
                    return None

                if not candidates:
                    self.send_message(user_id, "Не найдено кандидатов по вашим параметрам.")
                    return None

                # Фильтруем чёрный список
                filtered = []
                for cand in candidates:
                    if not is_blacklisted(session_db, user_id, cand['id']):
                        filtered.append(cand)
                if not filtered:
                    self.send_message(user_id, "Все найденные кандидаты в чёрном списке. Измените параметры поиска.")
                    return None

                random.shuffle(filtered)
                self.sessions[user_id] = {'candidates': filtered, 'index': 0}

            cand = self.sessions[user_id]['candidates'][self.sessions[user_id]['index']]
            self.sessions[user_id]['index'] += 1
            return cand
        except Exception as e:
            logger.error(f"Непредвиденная ошибка в get_next_candidate для {user_id}: {e}")
            self.send_message(user_id, "Произошла внутренняя ошибка. Попробуйте снова.")
            return None
        finally:
            if session_db:
                session_db.close()

    def show_candidate(self, user_id, candidate):
        """Отправить информацию о кандидате и фото"""
        try:
            name = f"{candidate['first_name']} {candidate['last_name']}"
            link = f"https://vk.com/id{candidate['id']}"
            # Получаем фото с обработкой ошибок
            try:
                attachments = self.vk_client.get_photos(candidate['id'])
                if not attachments:
                    attachments = []
            except Exception as e:
                logger.error(f"Ошибка получения фото для {candidate['id']}: {e}")
                attachments = []
            attachment_str = ','.join(attachments) if attachments else ''
            text = f"{name}\n{link}"
            keyboard = self.create_keyboard()
            self.send_message(user_id, text, keyboard=keyboard, attachment=attachment_str)

            # Сохраняем в кеш БД (опционально)
            session_db = SessionLocal()
            try:
                cand_data = json.dumps({'name': name, 'link': link, 'photos': attachments})
                save_searched(session_db, user_id, candidate['id'], cand_data)
            except Exception as e:
                logger.error(f"Ошибка сохранения в searched_profiles: {e}")
            finally:
                session_db.close()
        except Exception as e:
            logger.error(f"Ошибка при показе кандидата {candidate.get('id')} пользователю {user_id}: {e}")
            self.send_message(user_id, "Ошибка отображения кандидата. Попробуйте следующего.")

    def handle_command(self, user_id, text):
        session_db = None
        try:
            session_db = SessionLocal()
            # Обработка команды "Далее" – показать следующего кандидата
            if text == 'Далее' or text == '!next':
                cand = self.get_next_candidate(user_id)
                if cand:
                    self.show_candidate(user_id, cand)
            # Добавление текущего кандидата в избранное
            elif text == 'В избранное' or text == '!fav':
                if user_id in self.sessions and self.sessions[user_id]['index'] > 0:
                    cand = self.sessions[user_id]['candidates'][self.sessions[user_id]['index'] - 1]
                    name = f"{cand['first_name']} {cand['last_name']}"
                    try:
                        if add_favorite(session_db, user_id, cand['id'], name):
                            self.send_message(user_id, f"{name} добавлен(а) в избранное!")
                        else:
                            self.send_message(user_id, f"{name} уже в избранном.")
                    except Exception as e:
                        logger.error(f"Ошибка добавления в избранное: {e}")
                        self.send_message(user_id, "Ошибка при добавлении в избранное.")
                else:
                    self.send_message(user_id, "Сначала найдите кандидата командой Далее.")
            # Показать список избранных
            elif text == 'Список избранных' or text == '!list':
                try:
                    favs = get_favorites(session_db, user_id)
                    if favs:
                        msg = "Ваш список избранных:\n"
                        for fav in favs:
                            msg += f"{fav.candidate_name} - https://vk.com/id{fav.candidate_vk_id}\n"
                        self.send_message(user_id, msg)
                    else:
                        self.send_message(user_id, "Список избранных пуст.")
                except Exception as e:
                    logger.error(f"Ошибка получения списка избранных: {e}")
                    self.send_message(user_id, "Ошибка получения списка избранных.")
            # Добавить текущего кандидата в чёрный список
            elif text == 'Чёрный список' or text == '!blacklist':
                if user_id in self.sessions and self.sessions[user_id]['index'] > 0:
                    cand = self.sessions[user_id]['candidates'][self.sessions[user_id]['index'] - 1]
                    try:
                        add_to_blacklist(session_db, user_id, cand['id'])
                        self.send_message(user_id, f"Кандидат {cand['first_name']} {cand['last_name']} добавлен в чёрный список.")
                        # Показать следующего
                        next_cand = self.get_next_candidate(user_id)
                        if next_cand:
                            self.show_candidate(user_id, next_cand)
                    except Exception as e:
                        logger.error(f"Ошибка добавления в чёрный список: {e}")
                        self.send_message(user_id, "Ошибка при добавлении в чёрный список.")
                else:
                    self.send_message(user_id, "Нет текущего кандидата для добавления в чёрный список.")
            else:
                self.send_message(user_id, "Используйте кнопки или команды:\n!next - следующий\n!fav - в избранное\n!list - список избранных\n!blacklist - в чёрный список")
        except Exception as e:
            logger.error(f"Непредвиденная ошибка в handle_command для {user_id}: {e}")
            self.send_message(user_id, "Произошла ошибка. Попробуйте снова.")
        finally:
            if session_db:
                session_db.close()

    def run(self):
        logger.info("Бот запущен...")
        try:
            for event in self.longpoll.listen():
                if event.type == VkEventType.MESSAGE_NEW and event.to_me:
                    user_id = event.user_id
                    text = event.text.strip()
                    self.handle_command(user_id, text)
        except Exception as e:
            logger.critical(f"Критическая ошибка в основном цикле: {e}")
            raise

if __name__ == '__main__':
    bot = DatingBot(VK_BOT_TOKEN, VK_USER_TOKEN)
    bot.run()