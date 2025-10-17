from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .api_views_complete import DatasetUploadViewSet, AnalysisResultsViewSet, SocialAnalyticsViewSet
from .views import (
    stats_view,
    correlation_view,
    hypothesis_view,
    user_stats_view,
    ai_insight_view,
    ScheduledPostListCreateView,
    ScheduledPostDetailView
)

# Create router for complete API
api_router = DefaultRouter()
api_router.register(r'upload', DatasetUploadViewSet, basename='api-upload')
api_router.register(r'analysis', AnalysisResultsViewSet, basename='api-analysis')
api_router.register(r'social-analytics', SocialAnalyticsViewSet, basename='api-social-analytics')

urlpatterns = [
    # Complete API endpoints as per requirements
    path('', include(api_router.urls)),

    # Additional API endpoints
    path('stats/', stats_view, name='api-stats'),
    path('correlation/', correlation_view, name='api-correlation'),
    path('hypothesis/', hypothesis_view, name='api-hypothesis'),
    path('user-stats/', user_stats_view, name='api-user-stats'),
    path('ai-insights/', ai_insight_view, name='api-ai-insights'),

    # Scheduled posts APIs
    path('scheduled-posts/', ScheduledPostListCreateView.as_view(), name='scheduled-posts-list'),
    path('scheduled-posts/<int:pk>/', ScheduledPostDetailView.as_view(), name='scheduled-post-detail'),
]