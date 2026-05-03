from sqlalchemy import create_engine, Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
from config import DB_URI

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    vk_id = Column(Integer, unique=True, nullable=False)
    first_name = Column(String)
    last_name = Column(String)
    age = Column(Integer)
    city = Column(String)
    sex = Column(Integer)          # 1 - жен, 2 - муж
    registered_at = Column(DateTime, default=datetime.utcnow)

class Favorite(Base):
    __tablename__ = 'favorites'
    id = Column(Integer, primary_key=True)
    user_vk_id = Column(Integer, ForeignKey('users.vk_id'), nullable=False)
    candidate_vk_id = Column(Integer, nullable=False)
    candidate_name = Column(String)
    added_at = Column(DateTime, default=datetime.utcnow)

class Blacklist(Base):
    __tablename__ = 'blacklist'
    id = Column(Integer, primary_key=True)
    user_vk_id = Column(Integer, ForeignKey('users.vk_id'), nullable=False)
    candidate_vk_id = Column(Integer, nullable=False)
    added_at = Column(DateTime, default=datetime.utcnow)

# Дополнительная таблица для кеша результатов поиска
class SearchedProfile(Base):
    __tablename__ = 'searched_profiles'
    id = Column(Integer, primary_key=True)
    user_vk_id = Column(Integer, ForeignKey('users.vk_id'), nullable=False)
    candidate_vk_id = Column(Integer, nullable=False)
    candidate_data = Column(String)   # JSON строка с информацией
    shown_at = Column(DateTime, default=datetime.utcnow)

engine = create_engine(DB_URI)
SessionLocal = sessionmaker(bind=engine)

def init_db():
    Base.metadata.create_all(engine)

def get_user(session, vk_id):
    user = session.query(User).filter_by(vk_id=vk_id).first()
    if not user:
        # Автоматически добавляем пользователя
        user = User(vk_id=vk_id)
        session.add(user)
        session.commit()
    return user

def add_favorite(session, user_vk_id, candidate_vk_id, candidate_name):
    exists = session.query(Favorite).filter_by(
        user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id
    ).first()
    if not exists:
        fav = Favorite(user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id, candidate_name=candidate_name)
        session.add(fav)
        session.commit()
        return True
    return False

def remove_favorite(session, user_vk_id, candidate_vk_id):
    session.query(Favorite).filter_by(user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id).delete()
    session.commit()

def get_favorites(session, user_vk_id):
    return session.query(Favorite).filter_by(user_vk_id=user_vk_id).all()

def add_to_blacklist(session, user_vk_id, candidate_vk_id):
    exists = session.query(Blacklist).filter_by(
        user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id
    ).first()
    if not exists:
        bl = Blacklist(user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id)
        session.add(bl)
        session.commit()
        return True
    return False

def is_blacklisted(session, user_vk_id, candidate_vk_id):
    return session.query(Blacklist).filter_by(
        user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id
    ).first() is not None

def save_searched(session, user_vk_id, candidate_vk_id, candidate_data):
    # Удаляем старые записи этого же кандидата (кеш обновляется)
    session.query(SearchedProfile).filter_by(
        user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id
    ).delete()
    sp = SearchedProfile(user_vk_id=user_vk_id, candidate_vk_id=candidate_vk_id, candidate_data=candidate_data)
    session.add(sp)
    session.commit()