from db import (
    get_user, add_favorite, remove_favorite, get_favorites,
    add_to_blacklist, is_blacklisted, save_searched
)
import json

def test_get_user_creates_new(db_session):
    user = get_user(db_session, 100500)
    assert user.vk_id == 100500
    assert user.id is not None

def test_add_favorite(db_session):
    user_vk = 100
    cand_vk = 200
    result = add_favorite(db_session, user_vk, cand_vk, "Jane Doe")
    assert result is True
    favs = get_favorites(db_session, user_vk)
    assert len(favs) == 1
    assert favs[0].candidate_vk_id == 200

def test_add_favorite_duplicate(db_session):
    add_favorite(db_session, 1, 2, "Test")
    result = add_favorite(db_session, 1, 2, "Test")
    assert result is False

def test_remove_favorite(db_session):
    add_favorite(db_session, 1, 2, "Test")
    remove_favorite(db_session, 1, 2)
    favs = get_favorites(db_session, 1)
    assert len(favs) == 0

def test_blacklist(db_session):
    assert is_blacklisted(db_session, 1, 99) is False
    add_to_blacklist(db_session, 1, 99)
    assert is_blacklisted(db_session, 1, 99) is True
    # повторное добавление не должно вызвать ошибку
    add_to_blacklist(db_session, 1, 99)  # просто вернёт False

def test_save_searched(db_session):
    data = json.dumps({'name': 'Test'})
    save_searched(db_session, 1, 999, data)
    from db import SearchedProfile
    record = db_session.query(SearchedProfile).filter_by(user_vk_id=1, candidate_vk_id=999).first()
    assert record is not None
    assert record.candidate_data == data