from background_task import background
from django.utils import timezone
from django.db import transaction
import os
import logging
from .models import ScheduledPost, Post

logger = logging.getLogger(__name__)


def publish_to_platform_stub(account, title, content):
    """
    Placeholder for real platform POST logic.
    Return (success_bool, message).
    Replace with actual API integration later.
    """
    logger.info(f"[publish_to_platform_stub] platform={account.platform} title={title}")
    return True, "simulated-post-ok"


def generate_ai_caption_stub(content):
    """Simple fallback caption generator"""
    return f"{content}\n\n#autopost"


def publish_scheduled_post(scheduled_post_id):
    """
    Publish a single scheduled post by creating a new Post with engagement metrics initialized to 0.
    """
    try:
        scheduled_post = ScheduledPost.objects.get(id=scheduled_post_id)

        # Create a new Post with engagement metrics initialized to 0
        Post.objects.create(
            account=scheduled_post.account,
            title=scheduled_post.title,
            content=scheduled_post.content,
            created_at=timezone.now(),
            likes=0,  # ✅ initialize to 0
            comments=0,
            shares=0,
        )

        # Update ScheduledPost status
        scheduled_post.status = 'posted'
        scheduled_post.posted_at = timezone.now()
        scheduled_post.save()

        logger.info(f"✅ Successfully published ScheduledPost id={scheduled_post_id}")

    except Exception as e:
        scheduled_post.status = 'failed'
        scheduled_post.error_message = str(e)
        scheduled_post.save()
        logger.error(f"❌ Failed to publish ScheduledPost id={scheduled_post_id}: {e}")


@background(schedule=60)
def process_scheduled_posts():
    """
    Process scheduled posts that are due to be published.
    This function will run periodically (we register it to repeat).
    It finds pending ScheduledPost entries whose scheduled_time <= now,
    publishes them (creates a Post), and marks ScheduledPost as posted/failed.
    """
    now = timezone.now()
    due_posts = ScheduledPost.objects.filter(status='pending', scheduled_time__lte=now)

    if not due_posts.exists():
        logger.info("No scheduled posts due for publishing")
        return

    for scheduled_post in due_posts:
        try:
            with transaction.atomic():
                # Optionally generate AI caption (env-controlled)
                use_ai = os.getenv("USE_AI_FOR_CAPTIONS", "0") == "1"
                final_content = scheduled_post.content

                if use_ai:
                    try:
                        from .ai_helpers import generate_caption
                        final_content = generate_caption(scheduled_post.content)
                        logger.info(f"Generated AI caption for post {scheduled_post.id}")
                    except Exception as e:
                        logger.warning(f"AI caption generation failed for post {scheduled_post.id}: {e}")
                        final_content = generate_ai_caption_stub(scheduled_post.content)

                # ✅ CORRECT: Create the actual post with engagement metrics initialized to 0
                Post.objects.create(
                    account=scheduled_post.account,
                    title=scheduled_post.title,
                    content=final_content,
                    created_at=timezone.now(),
                    likes=0,  # ✅ initialize to 0
                    comments=0,
                    shares=0,
                )

                # Attempt platform publishing
                try:
                    ok, msg = publish_to_platform_stub(scheduled_post.account, scheduled_post.title, final_content)
                    if not ok:
                        raise Exception(f"platform error: {msg}")
                except Exception as e:
                    # Mark failed with platform info but Post was created
                    scheduled_post.status = 'failed'
                    scheduled_post.error_message = str(e)
                    scheduled_post.save()
                    logger.error(f"Platform error for ScheduledPost id={scheduled_post.id}: {e}")
                    continue

                # Update the scheduled post status to posted
                scheduled_post.status = 'posted'
                scheduled_post.posted_at = timezone.now()
                scheduled_post.save()

                logger.info(f"✅ Successfully posted ScheduledPost id={scheduled_post.id}: {scheduled_post.title}")

        except Exception as e:
            # Mark as failed if there's an error
            scheduled_post.status = 'failed'
            scheduled_post.error_message = str(e)
            scheduled_post.save()
            logger.error(f"❌ Failed to publish ScheduledPost id={scheduled_post.id}: {e}")


# Simple version without AI or platform publishing
@background(schedule=60)
def simple_process_scheduled_posts():
    """
    Simplified version that just creates posts with 0 engagement metrics.
    """
    now = timezone.now()
    due_posts = ScheduledPost.objects.filter(status='pending', scheduled_time__lte=now)

    for scheduled_post in due_posts:
        try:
            # ✅ CORRECT: Simple post creation with 0 engagement metrics
            Post.objects.create(
                account=scheduled_post.account,
                title=scheduled_post.title,
                content=scheduled_post.content,
                created_at=timezone.now(),
                likes=0,  # ✅ initialize to 0
                comments=0,
                shares=0,
            )

            # Update ScheduledPost status
            scheduled_post.status = 'posted'
            scheduled_post.posted_at = timezone.now()
            scheduled_post.save()

            logger.info(f"✅ Published ScheduledPost id={scheduled_post.id}")

        except Exception as e:
            scheduled_post.status = 'failed'
            scheduled_post.error_message = str(e)
            scheduled_post.save()
            logger.error(f"❌ Failed to publish ScheduledPost id={scheduled_post.id}: {e}")


# Async processing functions with proper error handling
try:
    from celery import shared_task
    from django.core.cache import cache
    import pandas as pd
    import time

    @shared_task
    def process_large_dataset_async(dataset_id, user_id):
        """Process large datasets asynchronously"""
        try:
            from .models import Dataset, AnalysisResult  # Fixed: Dataset instead of Datasets

            dataset = Dataset.objects.get(id=dataset_id)

            # Update cache to show processing status
            cache_key = f"dataset_processing_{dataset_id}"
            cache.set(cache_key, {'status': 'processing', 'progress': 10}, 3600)

            # Read dataset in chunks for large files
            chunk_size = 10000
            chunks = []

            if dataset.file.name.endswith('.csv'):
                for chunk in pd.read_csv(dataset.file.path, chunksize=chunk_size):
                    chunks.append(chunk)
                    # Update progress
                    progress = min(50, len(chunks) * 5)
                    cache.set(cache_key, {'status': 'processing', 'progress': progress}, 3600)
            else:
                df = pd.read_excel(dataset.file.path)
                chunks = [df]

            # Combine chunks
            if chunks:
                df = pd.concat(chunks, ignore_index=True)
            else:
                df = pd.DataFrame()

            cache.set(cache_key, {'status': 'processing', 'progress': 60}, 3600)

            # Perform analysis using basic utils (fallback if AdvancedAnalytics not available)
            try:
                from .advanced_analytics import AdvancedAnalytics
                analytics = AdvancedAnalytics(df)
                analysis_results = {
                    "basic_stats": len(df),
                    "best_posting_times": analytics.best_posting_times(),
                    "growth_analysis": analytics.growth_analysis(),
                    "processed_rows": len(df),
                    "processing_time": time.time()
                }
            except ImportError:
                # Fallback to basic analysis
                from .utils import basic_stats, correlation_analysis
                analysis_results = {
                    "basic_stats": basic_stats(),
                    "correlation_analysis": correlation_analysis(),
                    "processed_rows": len(df),
                    "processing_time": time.time(),
                    "note": "Used basic analytics (AdvancedAnalytics not available)"
                }

            cache.set(cache_key, {'status': 'processing', 'progress': 90}, 3600)

            # Save results
            analysis = AnalysisResult.objects.create(
                dataset=dataset,
                metrics=analysis_results
            )

            cache.set(cache_key, {
                'status': 'completed',
                'progress': 100,
                'analysis_id': analysis.id,
                'message': f'Processed {len(df)} rows successfully'
            }, 3600)

            return analysis.id

        except Exception as e:
            cache_key = f"dataset_processing_{dataset_id}"
            cache.set(cache_key, {
                'status': 'error',
                'progress': 100,
                'error': str(e)
            }, 3600)
            logger.error(f"Error in async dataset processing: {e}")
            raise e

    @shared_task
    def generate_report_async(user_id, filters, report_type='pdf'):
        """Generate reports asynchronously"""
        try:
            from django.contrib.auth.models import User
            from .reporting import ReportGenerator

            user = User.objects.get(id=user_id)
            report_gen = ReportGenerator(user, filters)

            if report_type == 'pdf':
                return report_gen.generate_pdf_report()
            elif report_type == 'zip':
                return report_gen.generate_zip_report()
            else:
                raise ValueError(f"Unsupported report type: {report_type}")

        except Exception as e:
            logger.error(f"Error in async report generation: {e}")
            raise e

except ImportError:
    # Celery not available - define placeholder functions
    logger.warning("Celery not available - async tasks will be disabled")

    def process_large_dataset_async(dataset_id, user_id):
        """Placeholder function when Celery is not available"""
        logger.error("Celery not available - cannot process dataset asynchronously")
        raise ImportError("Celery is required for async dataset processing")

    def generate_report_async(user_id, filters, report_type='pdf'):
        """Placeholder function when Celery is not available"""
        logger.error("Celery not available - cannot generate report asynchronously")
        raise ImportError("Celery is required for async report generation")


# Additional utility tasks
@background(schedule=300)  # Run every 5 minutes
def cleanup_old_data():
    """Clean up old data and temporary files"""
    try:
        from django.utils import timezone
        from datetime import timedelta

        # Delete scheduled posts older than 30 days that are either posted or failed
        old_date = timezone.now() - timedelta(days=30)
        deleted_count = ScheduledPost.objects.filter(
            created_at__lt=old_date
        ).exclude(status='pending').delete()[0]

        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} old scheduled posts")

        # You can add more cleanup tasks here
        # - Temporary files
        # - Old analysis results
        # - Expired cache entries

    except Exception as e:
        logger.error(f"Error in data cleanup task: {e}")


@background(schedule=3600)  # Run every hour
def update_engagement_metrics():
    """Update engagement metrics for recent posts"""
    try:
        from django.utils import timezone
        from datetime import timedelta
        import random

        # Get posts from the last 24 hours to simulate engagement updates
        recent_posts = Post.objects.filter(
            created_at__gte=timezone.now() - timedelta(hours=24)
        )

        updated_count = 0
        for post in recent_posts:
            # Simulate some engagement growth
            if random.random() < 0.3:  # 30% chance to update
                post.likes += random.randint(1, 5)
                post.comments += random.randint(0, 2)
                post.shares += random.randint(0, 1)
                post.save()
                updated_count += 1

        if updated_count > 0:
            logger.info(f"Updated engagement metrics for {updated_count} posts")

    except Exception as e:
        logger.error(f"Error updating engagement metrics: {e}")


# Task registration function
def register_background_tasks():
    """
    Register all background tasks when the app starts.
    Call this from apps.py or __init__.py
    """
    try:
        # Ensure scheduled posts are processed regularly
        process_scheduled_posts()
        cleanup_old_data()
        update_engagement_metrics()
        logger.info("Background tasks registered successfully")
    except Exception as e:
        logger.error(f"Failed to register background tasks: {e}")