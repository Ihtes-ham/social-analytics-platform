from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

# Create a router and register our viewsets
router = DefaultRouter()
router.register(r'datasets', views.DatasetViewSet, basename='dataset')

urlpatterns = [
    # Home page
    path('', views.home, name='home'),

    # Dashboard views
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard/advanced/', views.dashboard_advanced, name='dashboard_advanced'),

    # CSV upload
    path('upload-csv/', views.upload_csv_view, name='upload_csv'),

    # Post management
    path('posts/add/', views.add_post, name='add_post'),
    path('posts/create/', views.create_post, name='create_post'),
    path('posts/<int:post_id>/edit/', views.edit_post, name='edit_post'),
    path('posts/<int:post_id>/delete/', views.delete_post, name='delete_post'),

    # API endpoints
    path('api/', include(router.urls)),
    path('api/stats/', views.stats_view, name='api_stats'),
    path('api/correlation/', views.correlation_view, name='api_correlation'),
    path('api/hypothesis/', views.hypothesis_view, name='api_hypothesis'),
    path('api/user-stats/', views.user_stats_view, name='api_user_stats'),
    path('api/ai-insights/', views.ai_insight_view, name='api_ai_insights'),

    # Scheduled Posts API
    path('api/scheduled-posts/', views.ScheduledPostListCreateView.as_view(), name='scheduled-post-list'),
    path('api/scheduled-posts/<int:pk>/', views.ScheduledPostDetailView.as_view(), name='scheduled-post-detail'),

    # Export functionality
    path('export/pdf/', views.export_pdf, name='export_pdf'),
    path('export/zip/', views.export_zip, name='export_zip'),
]