from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List, Optional, Dict
from pydantic import BaseModel, field_validator
import uuid
from database.sync_session import sync_engine, Base, get_sync_db
from database.models import Theme, Post
from database.redis_client import redis_client
from workers.celery_worker import celery_app
from celery.result import AsyncResult
import json
from datetime import datetime

router = APIRouter()

class ThemeCreate(BaseModel):
    name: str
    description: Optional[str] = None
    keywords: List[str]

class ThemeResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    keywords: List[str]
    is_active: bool

    class Config:
        from_attributes = True

class PostCreate(BaseModel):
    text: str

class BatchPostCreate(BaseModel):
    posts: List[PostCreate]

class BatchClassificationTaskResponse(BaseModel):
    task_id: str
    status: str
    post_count: int
    message: str

class ClassificationTaskResponse(BaseModel):
    task_id: str
    status: str
    post_id: str
    message: str

@router.post("/themes/", response_model=ThemeResponse)
def create_theme(theme: ThemeCreate, db: Session = Depends(get_sync_db)):
    db_theme = Theme.create_theme(
        session=db,
        name=theme.name,
        keywords=theme.keywords,
        description=theme.description
    )
    return db_theme

@router.post("/posts/", response_model=Dict)
def create_post(post: PostCreate, db: Session = Depends(get_sync_db)):
    db_post = Post.create_post(
        session=db,
        text=post.text
    )
    return db_post

@router.post('/predict-theme/', response_model=BatchClassificationTaskResponse)
def predict_theme(batch: BatchPostCreate, db: Session = Depends(get_sync_db)):
    created_posts = []
    for post_data in batch.posts:
        created_post = Post.create_post(
            session=db,
            text=post_data.text
        )
        created_posts.append(created_post)

    post_ids = [post['post_id'] for post in created_posts]
    task = celery_app.send_task(
        'classify_batch',
        args=[{
            'post_ids': post_ids
        }]
    )

    task_key = f"task:{task.id}"
    redis_client.set(
        task_key,
        json.dumps({
            'post_ids': post_ids,
            'task_id': task.id,
            'status': 'PENDING'
        }),
        ex=3600
    )

    return BatchClassificationTaskResponse(
        task_id=task.id,
        status='PENDING',
        post_count=len(created_posts),
        message='Batch classification task started'
    )

@router.get("/themes/", response_model=List[ThemeResponse])
def get_all_themes(db: Session = Depends(get_sync_db)):
    themes = Theme.get_all_active_themes(db)
    return themes

@router.get("/posts/")
def get_posts(db: Session = Depends(get_sync_db)):
    return Post.get_all_posts(db)