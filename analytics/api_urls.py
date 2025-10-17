from django.urls import path, include

urlpatterns = [
    # Include the complete API structure (versioned)
    path('v1/', include('analytics.api_urls_complete')),

    # Legacy endpoints for backward compatibility (point to v1)
    path('upload/', include('analytics.api_urls_complete')),
    path('analysis/', include('analytics.api_urls_complete')),
    path('stats/', include('analytics.api_urls_complete')),
    path('correlation/', include('analytics.api_urls_complete')),
    path('hypothesis/', include('analytics.api_urls_complete')),
    path('user-stats/', include('analytics.api_urls_complete')),
    path('ai-insights/', include('analytics.api_urls_complete')),
    path('scheduled-posts/', include('analytics.api_urls_complete')),
]