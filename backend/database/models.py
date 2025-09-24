from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, JSON, ForeignKey, Float, func, select
from sqlalchemy.dialects.postgresql import UUID
import uuid
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship, Session
from database.sync_session import Base
from typing import List, Optional, Dict


class Theme(Base):
    __tablename__ = "themes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    keywords = Column(JSON, nullable=False)  
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    posts = relationship("Post", back_populates="theme")

    def __repr__(self):
        return f"<Theme(id={self.id}, name='{self.name}')>"

    @classmethod
    def get_by_id(cls, session: Session, theme_id: int) -> Optional['Theme']:
        
        stmt = select(cls).where(cls.id == theme_id)
        result = session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    def get_by_name(cls, session: Session, name: str) -> Optional['Theme']:
        
        stmt = select(cls).where(cls.name == name, cls.is_active == True)
        result = session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    def get_all_active_themes(cls, session: Session) -> List['Theme']:
        
        stmt = select(cls).where(cls.is_active == True)
        result = session.execute(stmt)
        return result.scalars().all()

    @classmethod
    def create_theme(cls, session: Session, name: str, keywords: List[str], description: str = None) -> 'Theme':
        
        theme = cls(
            name=name,
            description=description,
            keywords=keywords
        )
        session.add(theme)
        session.commit()
        session.refresh(theme)
        return theme

    @classmethod
    def update_theme_keywords(cls, session: Session, theme_id: int, keywords: List[str]) -> Optional['Theme']:
        
        theme = cls.get_by_id(session, theme_id)
        if theme:
            theme.keywords = keywords
            session.commit()
            session.refresh(theme)
        return theme

    @classmethod
    def deactivate_theme(cls, session: Session, theme_id: int) -> bool:
        
        theme = cls.get_by_id(session, theme_id)
        if theme:
            theme.is_active = False
            session.commit()
            return True
        return False


class Post(Base):
    __tablename__ = "posts"

    post_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, unique=True, nullable=False)
    text = Column(Text, nullable=False)
    theme_id = Column(Integer, ForeignKey("themes.id"), nullable=True)  
    predicted_theme = Column(String(100), nullable=True)  # Theme name
    confidence = Column(Float, nullable=True)  # Classification confidence score
    method = Column(String(50), nullable=True)  
    status = Column(String(50), nullable=False, default='pending')  
    error_message = Column(Text, nullable=True)
    review_reason = Column(String(100), nullable=True)  # Reason for human review
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    theme = relationship("Theme", back_populates="posts")

    def __repr__(self):
        return f"<Post(post_id='{self.post_id}', theme='{self.predicted_theme}', status='{self.status}')>"

    @classmethod
    def get_by_post_id(cls, session: Session, post_id: str) -> Optional['Post']:
        import uuid
        stmt = select(cls).where(cls.post_id == uuid.UUID(post_id))
        result = session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    def create_post(cls, session: Session, text: str) -> Dict:

        post = cls(
            text=text,
            status='pending'
        )
        session.add(post)
        session.commit()
        session.refresh(post)

        return {
            'post_id': str(post.post_id),
            'text': post.text,
            'theme_id': post.theme_id,
            'predicted_theme': post.predicted_theme,
            'confidence': post.confidence,
            'method': post.method,
            'status': post.status,
            'error_message': post.error_message,
            'review_reason': post.review_reason,
            'created_at': post.created_at.isoformat() if post.created_at else None,
            'updated_at': post.updated_at.isoformat() if post.updated_at else None
        }

    @classmethod
    def update_classification_result(cls, session: Session, post_id: str, predicted_theme: str,
                                    confidence: float, method: str, theme_id: int = None) -> Optional['Post']:
        
        post = cls.get_by_post_id(session, post_id)
        if post:
            post.predicted_theme = predicted_theme
            post.confidence = confidence
            post.method = method
            post.theme_id = theme_id
            post.status = 'completed'
            session.commit()
            session.refresh(post)
        return post

    @classmethod
    def mark_for_human_review(cls, session: Session, post_id: str, reason: str) -> Optional['Post']:
        
        post = cls.get_by_post_id(session, post_id)
        if post:
            post.status = 'human_review'
            post.review_reason = reason
            session.commit()
            session.refresh(post)
        return post

    @classmethod
    def mark_failed(cls, session: Session, post_id: str, error_message: str) -> Optional['Post']:
        
        post = cls.get_by_post_id(session, post_id)
        if post:
            post.status = 'failed'
            post.error_message = error_message
            session.commit()
            session.refresh(post)
        return post

    @classmethod
    def get_all_posts(cls, session: Session) -> List[Dict]:
        
        stmt = select(cls).order_by(cls.created_at.desc())
        result = session.execute(stmt)
        posts = result.scalars().all()

        
        return [
            {
                'post_id': str(post.post_id),
                'text': post.text,
                'theme_id': post.theme_id,
                'predicted_theme': post.predicted_theme,
                'confidence': post.confidence,
                'method': post.method,
                'status': post.status,
                'error_message': post.error_message,
                'review_reason': post.review_reason,
                'created_at': post.created_at.isoformat() if post.created_at else None,
                'updated_at': post.updated_at.isoformat() if post.updated_at else None
            }
            for post in posts
        ]

