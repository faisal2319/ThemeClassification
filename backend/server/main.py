from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Optional
from database.sync_session import sync_engine, Base, get_sync_db
from server.routes import router
import uvicorn
from database.models import Theme, Post

Base.metadata.create_all(bind=sync_engine)

# Sample themes and posts data
SAMPLE_THEMES = [
    {
        "name": "التمويل العقاري",
        "description": "تمويل لشراء العقارات والمنازل",
        "keywords": ["عقار", "منزل", "شقة", "تمويل", "رهن", "قرض عقاري", "شراء عقار", "تملك", "استثمار عقاري"]
    },
    {
        "name": "التمويل الشخصي",
        "description": "تمويل شخصي للاحتياجات الفردية",
        "keywords": ["شخصي", "تمويل", "قرض", "نقد", "سيولة", "تمويل فردي", "قرض شخصي", "احتياجات شخصية"]
    },
    {
        "name": "بطاقات الائتمان",
        "description": "بطاقات ائتمان وخدمات الدفع",
        "keywords": ["بطاقة", "ائتمان", "فيزا", "ماستركارد", "دفع", "شراء", "نقاط", "مكافآت"]
    },
    {
        "name": "التعليم الأهلي",
        "description": "التعليم الخاص والأهلي",
        "keywords": ["مدرسة", "أهلي", "خاص", "تعليم", "طلاب", "مدارس", "رسوم", "قبول", "تسجيل"]
    },
    {
        "name": "التعليم العالي",
        "description": "التعليم الجامعي والعالي",
        "keywords": ["جامعة", "كلية", "بكالوريوس", "ماجستير", "دكتوراه", "دراسة", "طالب جامعي", "تخصص"]
    },
    {
        "name": "التدريب المهني",
        "description": "الدورات التدريبية وبرامج المهارات",
        "keywords": ["دورة", "تدريب", "شهادة", "مهارة", "برنامج", "محترف", "دبلومة", "تطوير مهارات"]
    },
    {
        "name": "الأزياء والموضة",
        "description": "ملابس وإكسسوارات الموضة",
        "keywords": ["ملابس", "أزياء", "فساتين", "أحذية", "إكسسوارات", "موضة", "تسوق", "ماركات"]
    },
    {
        "name": "الإلكترونيات",
        "description": "الأجهزة الإلكترونية والهواتف",
        "keywords": ["هاتف", "كمبيوتر", "لابتوب", "تلفزيون", "إلكترونيات", "أجهزة", "تقنية", "أجهزة منزلية"]
    },
    {
        "name": "المنتجات الغذائية",
        "description": "المنتجات الغذائية والمشروبات",
        "keywords": ["طعام", "مشروبات", "مأكولات", "منتجات غذائية", "عضوي", "صحي", "مطعم", "توصيل"]
    }
]

SAMPLE_POSTS = [

]

def initialize_sample_data():
    """Initialize sample data if it doesn't already exist"""
    db = next(get_sync_db())

    try:
        # Check if sample data already exists by looking for themes
        existing_themes = db.query(Theme).count()
        existing_posts = db.query(Post).count()

        if existing_themes > 0 or existing_posts > 0:
            print(f"Sample data already exists ({existing_themes} themes, {existing_posts} posts). Skipping initialization.")
            return

        print("Initializing sample data...")

        # Create sample themes
        for theme_data in SAMPLE_THEMES:
            theme = Theme.create_theme(
                session=db,
                name=theme_data["name"],
                keywords=theme_data["keywords"],
                description=theme_data["description"]
            )
            print(f"Created theme: {theme.name}")

        # Create sample posts
        for i, post_text in enumerate(SAMPLE_POSTS):
            post = Post.create_post(
                session=db,
                post_id=f"sample_post_{i+1}",
                text=post_text
            )
            print(f"Created post {i+1}: {post.text[:50]}...")

        print(f"Sample data initialization completed. Created {len(SAMPLE_THEMES)} themes and {len(SAMPLE_POSTS)} posts.")

    except Exception as e:
        print(f"Error initializing sample data: {e}")
        db.rollback()
    finally:
        db.close()

# Initialize sample data on startup
initialize_sample_data()

app = FastAPI(
    title="Theme Classification API",
    description="API for managing themes and classifying posts",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")

@app.get("/")
def read_root():
    return {"message": "Theme Classification API is running"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)