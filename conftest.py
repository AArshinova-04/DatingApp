import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from db import Base, SessionLocal
from config import DB_URI
import os

# Переопределяем DB_URI для тестов (in-memory SQLite)
TEST_DB_URI = "sqlite:///:memory:"

@pytest.fixture(scope="function")
def db_session():
    """Создаёт временную БД для каждого теста."""
    engine = create_engine(TEST_DB_URI)
    Base.metadata.create_all(engine)
    connection = engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection)()
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def mock_vk_client(mocker):
    """Мок для VKClient."""
    mock = mocker.Mock()
    # Значения по умолчанию можно переопределить в тестах
    mock.get_user_info.return_value = {
        'vk_id': 12345,
        'first_name': 'Test',
        'last_name': 'User',
        'age': 25,
        'city': 'Moscow',
        'sex': 2
    }
    mock.get_candidates.return_value = [
        {'id': 111, 'first_name': 'Anna', 'last_name': 'Smith'},
        {'id': 222, 'first_name': 'John', 'last_name': 'Doe'}
    ]
    mock.get_photos.return_value = ['photo111_123', 'photo111_456']
    return mock