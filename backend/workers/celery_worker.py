from celery import Celery
from sklearn.metrics.pairwise import cosine_similarity
from openai import OpenAI
import redis
import json
import logging
from typing import Dict, List, Tuple, Optional
import numpy as np
from datetime import datetime
import os
from database.models import Theme, Post
from database.sync_session import SessionLocal
from sqlalchemy.orm import Session

# from transformers import AutoTokenizer, AutoModel
# import torch


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('celery_worker')


celery_app = Celery(
    'classification_worker',
    broker='redis://redis:6379/0',
    backend='redis://redis:6379/0'
)


celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,    
    task_soft_time_limit=120,  
)

redis_client = redis.Redis(host='redis', port=6379, db=0)

import time
import os

logger.info("Starting OpenAI API configuration...")

api_key = os.getenv('OPENAI_API_KEY')
if not api_key:
    raise ValueError("OPENAI_API_KEY not configured")

openai_client = OpenAI(api_key=api_key)



"""
# Initialize Sentence Transformer for Arabic text
logger.info("Starting Arabic Sentence Transformer initialization...")
try:
    from sentence_transformers import SentenceTransformer
    arabic_sentence_model = SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', device='cpu')
    arabic_model_available = True
    logger.info("Arabic sentence transformer loaded successfully")
except Exception as e:
    logger.error(f"Failed to load Arabic sentence transformer: {e}")
    arabic_model_available = False
    arabic_sentence_model = None
"""



def get_themes_from_db(session: Session) -> Dict[str, List[str]]:
    themes = {}
    active_themes = Theme.get_all_active_themes(session)
    for theme in active_themes:
        themes[theme.name] = theme.keywords
    return themes


class HybridClassifier:
    def __init__(self):
        self.high_confidence_threshold = 0.72
        self.medium_confidence_threshold = 0.55

    def get_theme_embeddings(self, themes: Dict[str, List[str]]) -> Dict[str, np.ndarray]:
        theme_embeddings = {}

        logger.info("Starting get_theme_embeddings with OpenAI API")


        try:
            theme_texts = []
            theme_names = []

            for theme, keywords in themes.items():
                theme_text = " ".join(keywords[:10])  
                theme_texts.append(theme_text)
                theme_names.append(theme)
                logger.info(f"Processing theme '{theme}' with text: '{theme_text[:100]}...'")

            logger.info(f"Calling OpenAI API for {len(theme_texts)} theme embeddings...")
            api_start = time.time()

            response = openai_client.embeddings.create(
                model="text-embedding-ada-002",
                input=theme_texts
            )

            api_time = time.time() - api_start
            logger.info(f"OpenAI API call completed in {api_time:.3f} seconds")

            for i, theme in enumerate(theme_names):
                embedding = np.array(response.data[i].embedding)
                theme_embeddings[theme] = embedding
                logger.info(f"Successfully computed OpenAI embedding for theme '{theme}'")

        except Exception as e:
            logger.error(f"ERROR in OpenAI embedding computation: {e}")
            logger.error(f"ERROR type: {type(e)}")
            import traceback
            logger.error(f"ERROR traceback: {traceback.format_exc()}")


        logger.info(f"Returning {len(theme_embeddings)} theme embeddings")
        return theme_embeddings

    def classify_local(self, post_text: str, session: Session) -> Tuple[Optional[str], float]:
        """Local classification using simple keyword matching (fallback from sentence transformers)"""
        try:
            logger.info(f"Starting local classification for post: '{post_text[:50]}...'")

            themes = get_themes_from_db(session)
            logger.info(f"Found {len(themes)} active themes: {list(themes.keys())}")

            if not themes:
                logger.warning("No active themes found in database")
                return None, 0.0

            logger.info("Starting sentence transformer classification...")

            theme_key = "theme_embeddings:global"
            cached_embeddings = redis_client.get(theme_key)

            if cached_embeddings:
                logger.info("Using cached theme embeddings")
                theme_embeddings = json.loads(cached_embeddings)
                for theme in theme_embeddings:
                    theme_embeddings[theme] = np.array(theme_embeddings[theme])
            else:
                logger.info("Computing new theme embeddings and caching them")
                theme_embeddings = self.get_theme_embeddings(themes)
                cache_data = {k: v.tolist() for k, v in theme_embeddings.items()}
                redis_client.set(theme_key, json.dumps(cache_data), ex=86400)  
                logger.info(f"Cached embeddings for {len(theme_embeddings)} themes")

            logger.info("Encoding post text with OpenAI API...")
            encode_start = time.time()

            response = openai_client.embeddings.create(
                model="text-embedding-ada-002",
                input=[post_text]
            )
            post_embedding = np.array(response.data[0].embedding)

            encode_time = time.time() - encode_start
            logger.info(f"Post encoded in {encode_time:.3f} seconds, shape: {post_embedding.shape}")

            logger.info("Calculating similarities...")
            similarities = {}
            for theme, theme_embedding in theme_embeddings.items():
                similarity = cosine_similarity([post_embedding], [theme_embedding])[0][0]
                similarities[theme] = similarity

            best_theme = max(similarities, key=similarities.get)
            best_confidence = similarities[best_theme]

            logger.info(f"OpenAI API result: theme='{best_theme}', confidence={best_confidence:.4f}")
            return best_theme, best_confidence

        except Exception as e:
            logger.error(f"Local classification error: {e}")
            return None, 0.0

    def classify_with_openai(self, post_text: str, session: Session) -> Optional[str]:
        """Fallback to OpenAI API for low confidence cases"""
        try:
            logger.info(f"Attempting OpenAI API classification for post: '{post_text[:50]}...'")



            themes = list(get_themes_from_db(session).keys())
            logger.info(f"Available themes for API classification: {themes}")

            if not themes:
                logger.warning("No themes available for API classification")
                return None

            prompt = f"""
            Classify the following Arabic post into one of these themes: {', '.join(themes)}

            Post: {post_text}

            If the post doesn't match any of the available themes, return null.

            Return your response in this JSON format:
            {{
                "theme": "theme_name_or_null",
                "confidence": 0.0
            }}
            """

            logger.info("Calling OpenAI API with gpt-3.5-turbo model")
            response = openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a text classification expert specializing in Arabic content. Return responses in valid JSON format with 'theme' and 'confidence' fields. Return null for theme if no match found."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=100,
                temperature=0.1
            )

            api_result = response.choices[0].message.content.strip()
            logger.info(f"OpenAI API result: '{api_result}' (using {response.usage.total_tokens} tokens)")

            try:
                api_response = json.loads(api_result)
                predicted_theme = api_response.get('theme')
                confidence = api_response.get('confidence', 0.0)
                logger.info(f"Parsed API response - theme: '{predicted_theme}', confidence: {confidence}")
                return predicted_theme
            except json.JSONDecodeError:
                logger.warning(f"API returned non-JSON response: '{api_result}'")
                if api_result.lower() == 'null' or api_result == '':
                    return None
                return api_result

        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return None

# Initialize classifier
classifier = HybridClassifier()

@celery_app.task(name='classify_batch', bind=True)
def classify_batch(self, batch_data: Dict):
    try:
        post_ids = batch_data.get('post_ids', [])
        logger.info(f"Starting batch classification for {len(post_ids)} posts: {post_ids}")

        results = []

        db = SessionLocal()

        try:
            for i, post_id in enumerate(post_ids):
                logger.info(f"Processing post {i+1}/{len(post_ids)}: {post_id}")

                post = Post.get_by_post_id(db, post_id)
                if not post:
                    logger.error(f"Post {post_id} not found in database")
                    results.append({
                        'post_id': post_id,
                        'status': 'error',
                        'error': f'Post {post_id} not found in database',
                        'timestamp': datetime.utcnow().isoformat()
                    })
                    continue

                logger.info(f"Retrieved post {post_id} from database, text length: {len(post.text)} characters")

                self.update_state(
                    state='PROGRESS',
                    meta={
                        'current': i + 1,
                        'total': len(post_ids),
                        'post_id': post_id,
                        'stage': 'local_classification'
                    }
                )

                result = classify_single_post(post_id, post.text, db)
                results.append(result)

                logger.info(f"Completed classification for post {post_id}: {result.get('method', 'unknown')} method, status: {result.get('status')}")

            logger.info(f"Batch classification completed. Processed {len(results)} posts successfully")
            return {
                'batch_results': results,
                'total_posts': len(post_ids),
                'timestamp': datetime.utcnow().isoformat(),
                'status': 'completed'
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Batch classification error: {e}")
        error_result = {
            'status': 'error',
            'error': str(e),
            'timestamp': datetime.utcnow().isoformat()
        }
        return error_result

def classify_single_post(post_id: str, post_text: str, db: Session) -> Dict:
    """Classify a single post using the hybrid approach"""
    try:
        logger.info(f"Starting classification for post {post_id} (text: '{post_text[:100]}...')")

        predicted_theme, confidence = classifier.classify_local(post_text, db)

        high_threshold = classifier.high_confidence_threshold
        medium_threshold = classifier.medium_confidence_threshold

        logger.info(f"Classification decision for post {post_id}:")
        logger.info(f"  - Local confidence: {confidence:.4f}")
        logger.info(f"  - High threshold: {high_threshold}")
        logger.info(f"  - Medium threshold: {medium_threshold}")
        logger.info(f"  - Predicted theme: '{predicted_theme}'")

        if confidence >= high_threshold:
            logger.info(f"HIGH CONFIDENCE: Using local classification result (confidence >= {high_threshold})")

            theme = Theme.get_by_name(db, predicted_theme)
            theme_id = theme.id if theme else None
            logger.info(f"Retrieved theme ID: {theme_id} for theme '{predicted_theme}'")

            Post.update_classification_result(
                db, post_id, predicted_theme, confidence, 'local', theme_id
            )
            logger.info(f"Updated database with local classification result for post {post_id}")

            result = {
                'post_id': post_id,
                'text': post_text,
                'timestamp': datetime.utcnow().isoformat(),
                'method': 'local',
                'confidence': confidence,
                'predicted_theme': predicted_theme,
                'status': 'completed'
            }
            logger.info(f"Local classification completed for post {post_id}")

        elif confidence >= medium_threshold:
            logger.info(f"🟡 MEDIUM CONFIDENCE: Using OpenAI API fallback (confidence >= {medium_threshold})")

            api_prediction = classifier.classify_with_openai(post_text, db)
            if api_prediction:
                logger.info(f"API SUCCESS: Got prediction '{api_prediction}' from OpenAI API")

                theme = Theme.get_by_name(db, api_prediction)
                theme_id = theme.id if theme else None
                logger.info(f"Retrieved theme ID: {theme_id} for API theme '{api_prediction}'")

                Post.update_classification_result(
                    db, post_id, api_prediction, confidence, 'api', theme_id
                )
                logger.info(f"Updated database with API classification result for post {post_id}")

                result = {
                    'post_id': post_id,
                    'text': post_text,
                    'timestamp': datetime.utcnow().isoformat(),
                    'method': 'api',
                    'confidence': confidence,
                    'predicted_theme': api_prediction,
                    'status': 'completed'
                }
                logger.info(f"API classification completed for post {post_id}")
            else:
                logger.warning(f"API FAILED: OpenAI API returned no result for post {post_id}")

                Post.mark_for_human_review(db, post_id, 'api_failure')
                enqueue_human_review({
                    'post_id': post_id,
                    'text': post_text,
                    'timestamp': datetime.utcnow().isoformat(),
                    'status': 'human_review',
                    'reason': 'api_failure'
                })

                result = {
                    'post_id': post_id,
                    'text': post_text,
                    'timestamp': datetime.utcnow().isoformat(),
                    'status': 'human_review',
                    'reason': 'api_failure'
                }
                logger.info(f"Sent post {post_id} to human review queue due to API failure")

        else:
            logger.warning(f"🔴 LOW CONFIDENCE: Using OpenAI API for final classification (confidence < {medium_threshold})")

            api_prediction = classifier.classify_with_openai(post_text, db)
            if api_prediction:
                logger.info(f"API SUCCESS: Got prediction '{api_prediction}' from OpenAI API for low confidence case")

                theme = Theme.get_by_name(db, api_prediction)
                theme_id = theme.id if theme else None
                logger.info(f"Retrieved theme ID: {theme_id} for API theme '{api_prediction}'")

                Post.update_classification_result(
                    db, post_id, api_prediction, confidence, 'api', theme_id
                )
                logger.info(f"Updated database with API classification result for low confidence post {post_id}")

                result = {
                    'post_id': post_id,
                    'text': post_text,
                    'timestamp': datetime.utcnow().isoformat(),
                    'method': 'api',
                    'confidence': confidence,
                    'predicted_theme': api_prediction,
                    'status': 'completed'
                }
                logger.info(f"API classification completed for low confidence post {post_id}")
            else:
                logger.warning(f"API FAILED: OpenAI API returned no result for low confidence post {post_id}")

                Post.update_classification_result(
                    db, post_id, None, confidence, 'api', None
                )
                logger.info(f"Updated database with null theme for failed API classification on post {post_id}")

                result = {
                    'post_id': post_id,
                    'text': post_text,
                    'timestamp': datetime.utcnow().isoformat(),
                    'method': 'api',
                    'confidence': confidence,
                    'predicted_theme': None,
                    'status': 'completed'
                }
                logger.info(f"Marked post {post_id} as completed with null theme due to API failure")

        return result

    except Exception as e:
        logger.error(f"CLASSIFICATION ERROR for post {post_id}: {e}")

        Post.mark_failed(db, post_id, str(e))

        error_result = {
            'post_id': post_id,
            'status': 'error',
            'error': str(e),
            'timestamp': datetime.utcnow().isoformat()
        }
        return error_result


def enqueue_human_review(result: Dict):

    logger.info(f"Enqueueing post {result.get('post_id')} for human review (reason: {result.get('reason', 'unknown')})")

    redis_client.lpush(
        'human_review_queue',
        json.dumps(result, ensure_ascii=False)
    )
    logger.info(f"Post {result.get('post_id')} added to human review queue")

def store_classification_result(result: Dict):

    post_id = result['post_id']
    result_key = f"classification:{post_id}"

    logger.info(f"Storing classification result for post {post_id} in Redis (status: {result.get('status')})")

    redis_client.set(
        result_key,
        json.dumps(result, ensure_ascii=False),
        ex=86400 * 7  
    )


    stats_key = f"daily_stats:{datetime.utcnow().strftime('%Y-%m-%d')}"
    logger.info(f"Updating daily statistics for {stats_key}")

    redis_client.hincrby(stats_key, 'total_posts', 1)

    if result['status'] == 'completed':
        logger.info(f"Completed post {post_id} using {result.get('method')} method, theme: {result.get('predicted_theme')}")
        redis_client.hincrby(stats_key, 'classified_posts', 1)
        redis_client.hincrby(stats_key, f"method_{result['method']}", 1)
        if result['predicted_theme']:
            redis_client.hincrby(stats_key, f"theme_{result['predicted_theme']}", 1)
    elif result['status'] == 'human_review':
        logger.info(f"Post {post_id} sent to human review")
        redis_client.hincrby(stats_key, 'human_review', 1)

@celery_app.task
def get_daily_stats(date: str = None):
    if not date:
        date = datetime.utcnow().strftime('%Y-%m-%d')

    logger.info(f"Fetching daily statistics for {date}")
    stats_key = f"daily_stats:{date}"
    stats = redis_client.hgetall(stats_key)

    if stats:
        logger.info(f"Retrieved stats for {date}: {stats}")
    else:
        logger.warning(f"No statistics found for {date}")

    return stats

@celery_app.task
def get_human_review_queue(limit: int = 10):
    logger.info(f"Fetching up to {limit} items from human review queue")

    items = []
    for i in range(limit):
        item = redis_client.rpop('human_review_queue')
        if item:
            item_data = json.loads(item)
            items.append(item_data)
            logger.info(f"Retrieved item {i+1}: post {item_data.get('post_id')} (reason: {item_data.get('reason')})")
        else:
            logger.info(f"Queue empty after retrieving {len(items)} items")
            break

    logger.info(f"Total items retrieved from human review queue: {len(items)}")
    return items

@celery_app.task
def clear_theme_cache():
    logger.info("Clearing theme embeddings cache")

    theme_key = "theme_embeddings:global"
    deleted_count = redis_client.delete(theme_key)

    if deleted_count > 0:
        logger.info(f"Successfully cleared theme embeddings cache (deleted {deleted_count} keys)")
    else:
        logger.info("No cached theme embeddings found to clear")

    return {"status": "cache_cleared", "deleted_keys": deleted_count}