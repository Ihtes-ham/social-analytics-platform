from django.shortcuts import render
from django.db.models import Sum, F
from django.db import models
from .models import Post
from .utils import get_post_dataframe, get_user_post_dataframe  # Import from utils


def analytics_dashboard(request):
    """Main analytics dashboard view"""
    # Get all posts ordered by creation date
    posts = Post.objects.all().order_by('-created_at')

    # Basic counts
    total_posts = posts.count()

    # Enhanced aggregation with new fields
    aggregation = posts.aggregate(
        total_likes=Sum('likes') or 0,
        total_comments=Sum('comments') or 0,
        total_shares=Sum('shares') or 0,
        total_impressions=Sum('impressions') or 0,
        total_reach=Sum('reach') or 0,
        total_saves=Sum('saves') or 0
    )

    total_likes = aggregation['total_likes'] or 0
    total_comments = aggregation['total_comments'] or 0
    total_shares = aggregation['total_shares'] or 0
    total_impressions = aggregation['total_impressions'] or 0
    total_reach = aggregation['total_reach'] or 0
    total_saves = aggregation['total_saves'] or 0

    # Calculate engagement rate
    if total_impressions > 0:
        engagement_rate = ((total_likes + total_comments + total_shares) / total_impressions) * 100
    else:
        engagement_rate = 0

    # Calculate average engagement safely
    if total_posts > 0:
        avg_engagement = (total_likes + total_comments + total_shares) / total_posts
        avg_engagement = round(avg_engagement, 2)
    else:
        avg_engagement = 0

    # Advanced analytics
    df = get_post_dataframe()
    advanced_analytics = {}

    # Check if AdvancedAnalytics class exists before using it
    try:
        from .advanced_analytics import AdvancedAnalytics
        if not df.empty:
            analytics_engine = AdvancedAnalytics(df)
            advanced_analytics = {
                'best_times': analytics_engine.best_posting_times(),
                'growth': analytics_engine.growth_analysis(),
                'segmentation': analytics_engine.engagement_segmentation(),
            }
    except ImportError:
        # Fallback if AdvancedAnalytics is not available
        advanced_analytics = {
            'best_times': {'message': 'Advanced analytics not available'},
            'growth': {'message': 'Advanced analytics not available'},
            'segmentation': {'message': 'Advanced analytics not available'},
        }

    # Top 5 most engaged posts
    top_posts = posts.annotate(
        engagement_score=F('likes') + F('comments') + F('shares')
    ).order_by('-engagement_score')[:5]

    context = {
        'total_posts': total_posts,
        'total_likes': total_likes,
        'total_comments': total_comments,
        'total_shares': total_shares,
        'total_impressions': total_impressions,
        'total_reach': total_reach,
        'total_saves': total_saves,
        'engagement_rate': round(engagement_rate, 2),
        'avg_engagement': avg_engagement,
        'top_posts': top_posts,
        'advanced_analytics': advanced_analytics,
    }

    return render(request, 'analytics/dashboard.html', context)


def user_analytics_dashboard(request):
    """User-specific analytics dashboard"""
    if not request.user.is_authenticated:
        return render(request, 'analytics/dashboard.html', {'error': 'Authentication required'})

    # Get user's posts
    posts = Post.objects.filter(account__user=request.user).order_by('-created_at')
    total_posts = posts.count()

    # Enhanced aggregation with new fields
    aggregation = posts.aggregate(
        total_likes=Sum('likes') or 0,
        total_comments=Sum('comments') or 0,
        total_shares=Sum('shares') or 0,
        total_impressions=Sum('impressions') or 0,
        total_reach=Sum('reach') or 0,
        total_saves=Sum('saves') or 0
    )

    total_likes = aggregation['total_likes'] or 0
    total_comments = aggregation['total_comments'] or 0
    total_shares = aggregation['total_shares'] or 0
    total_impressions = aggregation['total_impressions'] or 0
    total_reach = aggregation['total_reach'] or 0
    total_saves = aggregation['total_saves'] or 0

    # Calculate engagement rate
    if total_impressions > 0:
        engagement_rate = ((total_likes + total_comments + total_shares) / total_impressions) * 100
    else:
        engagement_rate = 0

    # Calculate average engagement
    if total_posts > 0:
        avg_engagement = (total_likes + total_comments + total_shares) / total_posts
        avg_engagement = round(avg_engagement, 2)
    else:
        avg_engagement = 0

    # User-specific advanced analytics
    df = get_user_post_dataframe(request.user)
    user_advanced_analytics = {}

    try:
        from .advanced_analytics import AdvancedAnalytics
        if not df.empty:
            analytics_engine = AdvancedAnalytics(df)
            user_advanced_analytics = {
                'best_times': analytics_engine.best_posting_times(),
                'growth': analytics_engine.growth_analysis(),
                'segmentation': analytics_engine.engagement_segmentation(),
            }
    except ImportError:
        user_advanced_analytics = {
            'best_times': {'message': 'Advanced analytics not available'},
            'growth': {'message': 'Advanced analytics not available'},
            'segmentation': {'message': 'Advanced analytics not available'},
        }

    # Top posts for this user
    top_posts = posts.annotate(
        engagement_score=F('likes') + F('comments') + F('shares')
    ).order_by('-engagement_score')[:5]

    # Campaign performance if available
    campaigns = posts.exclude(campaign__isnull=True).exclude(campaign='').values('campaign').annotate(
        campaign_engagement=Sum(F('likes') + F('comments') + F('shares')),
        campaign_posts=Count('id')
    ).order_by('-campaign_engagement')

    context = {
        'total_posts': total_posts,
        'total_likes': total_likes,
        'total_comments': total_comments,
        'total_shares': total_shares,
        'total_impressions': total_impressions,
        'total_reach': total_reach,
        'total_saves': total_saves,
        'engagement_rate': round(engagement_rate, 2),
        'avg_engagement': avg_engagement,
        'top_posts': top_posts,
        'advanced_analytics': user_advanced_analytics,
        'campaigns': campaigns,
        'is_user_dashboard': True,
    }

    return render(request, 'analytics/dashboard.html', context)