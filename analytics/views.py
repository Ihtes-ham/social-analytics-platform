from rest_framework import viewsets, status, generics, permissions
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.db.models import Sum, Avg, Count
import pandas as pd
import io
import base64
import matplotlib
import logging

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

from .models import Dataset, AnalysisResult, Post, SocialAccount, ScheduledPost
from .serializers import DatasetSerializer, AnalysisResultSerializer, ScheduledPostSerializer
from .utils import (
    basic_stats, correlation_analysis, hypothesis_test,
    get_user_post_dataframe, generate_engagement_trend,
    generate_likes_comments_bar, generate_pie_chart, generate_ai_insight,
    generate_all_charts, generate_all_charts_cached
)
from .cache_utils import get_cached_analytics_result, cache_analytics_result, clear_analytics_cache
from .performance import PerformanceMonitor, query_debugger
from .cache_utils import QueryCacheManager

# Set up logging
logger = logging.getLogger(__name__)


def home(request):
    """Home page view"""
    return render(request, 'analytics/home.html')


@login_required
@PerformanceMonitor.track_operation("dashboard_load")
def dashboard(request):
    """Main dashboard view with performance optimizations"""
    error = None
    charts = {}

    # Handle CSV file upload
    if request.method == 'POST' and request.FILES.get('file'):
        error = handle_csv_upload(request)
        if not error:
            # Clear cache after new data upload
            clear_analytics_cache(request.user.id)
            return redirect('dashboard')

    # Generate cache key for charts
    cache_params = {
        'view': 'dashboard',
        'filters': request.GET.dict()
    }

    # Try to get cached charts
    cached_charts = get_cached_analytics_result(request.user.id, 'dashboard_charts', cache_params)

    if cached_charts:
        charts = cached_charts
        # Use cached query results for totals
        posts = Post.objects.filter(account__user=request.user).only(
            'likes', 'comments', 'shares', 'created_at', 'account'
        ).order_by('-created_at')
    else:
        # Get user posts with optimized query
        try:
            posts = Post.objects.filter(account__user=request.user).select_related('account').only(
                'likes', 'comments', 'shares', 'created_at', 'account__account_name'
            ).order_by('-created_at')

            df = get_user_post_dataframe(request.user)

            # Generate fresh charts if data exists
            if not df.empty:
                charts = generate_all_charts_cached(df, request.user.id)

        except Exception as e:
            logger.error(f"Error in dashboard view: {e}")
            error = "Error loading dashboard data"
            posts = Post.objects.none()
            charts = {}

    # Use cached analytics for better performance
    try:
        analytics_data = QueryCacheManager.get_user_analytics(request.user.id)

        scheduled_posts = ScheduledPost.objects.filter(
            account__user=request.user
        ).select_related('account').only(
            'title', 'content', 'scheduled_time', 'status'
        ).order_by('-scheduled_time')[:10]

        # Calculate totals from cached data or fallback
        if analytics_data:
            total_likes = analytics_data.get('total_likes', 0)
            total_comments = analytics_data.get('total_comments', 0)
            total_shares = analytics_data.get('total_shares', 0)
            total_engagement = total_likes + total_comments + total_shares
        else:
            # Fallback calculation
            total_likes = sum(post.likes for post in posts)
            total_comments = sum(post.comments for post in posts)
            total_shares = sum(post.shares for post in posts)
            total_engagement = total_likes + total_comments + total_shares

        # Generate AI insights
        stats = {
            "total_likes": total_likes,
            "total_comments": total_comments,
            "total_shares": total_shares,
            "total_engagement": total_engagement,
            "total_posts": posts.count(),
        }
        ai_text = generate_ai_insight(stats)

    except Exception as e:
        logger.error(f"Error calculating dashboard stats: {e}")
        scheduled_posts = ScheduledPost.objects.none()
        ai_text = ""
        total_likes = total_comments = total_shares = total_engagement = 0

    context = {
        'posts': posts,
        'scheduled_posts': scheduled_posts,
        'charts': charts,
        'total_likes': total_likes,
        'total_comments': total_comments,
        'total_shares': total_shares,
        'total_engagement': total_engagement,
        'ai_text': ai_text,
        'error': error,
    }
    return render(request, 'analytics/dashboard.html', context)


def handle_csv_upload(request):
    """Handle CSV file upload and processing"""
    file = request.FILES['file']

    try:
        # Read CSV file
        try:
            df = pd.read_csv(file)
        except Exception as e:
            logger.error(f"Error reading CSV file: {e}")
            return f"Error reading CSV file: {str(e)}"

        # Validate CSV data
        validation_error = validate_csv_data(df)
        if validation_error:
            return validation_error

        # Process and save data
        success_count = process_csv_data(df, request.user)

        if success_count > 0:
            messages.success(request, f'Successfully imported {success_count} posts from CSV!')
            return None
        else:
            return 'No posts were imported. Please check your CSV format.'

    except Exception as e:
        logger.error(f"Error processing CSV file: {e}")
        return f'Error processing file: {str(e)}'


def validate_csv_data(df):
    """Validate uploaded CSV data with new required fields"""
    if df.empty:
        return "The CSV file is empty."

    # Check required columns
    required_columns = ['account_name', 'likes', 'comments', 'shares']
    missing_columns = [col for col in required_columns if col not in df.columns]

    if missing_columns:
        return f'Missing required columns: {", ".join(missing_columns)}. Found columns: {", ".join(df.columns)}'

    # Validate account name
    try:
        account_name = str(df['account_name'].iloc[0]).strip()
        if not account_name:
            return "Account name cannot be empty."
    except (IndexError, KeyError) as e:
        return f"Error reading account data from CSV: {str(e)}"

    # Validate numeric columns
    numeric_columns = ['likes', 'comments', 'shares', 'impressions', 'reach', 'saves', 'followers_at_post']
    for col in numeric_columns:
        if col in df.columns:
            try:
                pd.to_numeric(df[col], errors='coerce')
            except Exception as e:
                logger.error(f"Error validating numeric column {col}: {e}")
                return f'Column {col} contains invalid numeric data'

    return None


def process_csv_data(df, user):
    """Process and save CSV data to database"""
    success_count = 0

    try:
        account_name = str(df['account_name'].iloc[0]).strip()
        platform = 'custom'
        if 'platform' in df.columns:
            platform = str(df['platform'].iloc[0]).strip() if pd.notna(df['platform'].iloc[0]) else 'custom'

        # Get or create social account
        account, created = SocialAccount.objects.get_or_create(
            user=user,
            account_name=account_name,
            platform=platform,
            defaults={}
        )

        # Process each row
        for index, row in df.iterrows():
            try:
                with transaction.atomic():
                    post = create_post_from_row(row, account)
                    if post:
                        success_count += 1

            except Exception as row_error:
                logger.warning(f"Error processing row {index}: {row_error}")
                continue

    except Exception as e:
        logger.error(f"Error in process_csv_data: {e}")
        raise

    return success_count


def create_post_from_row(row, account):
    """Create a Post object from a CSV row with new fields"""
    try:
        # Handle date conversion
        created_at = row.get('created_at', timezone.now())
        if isinstance(created_at, str):
            created_at = pd.to_datetime(created_at, errors='coerce')
        if pd.isna(created_at):
            created_at = timezone.now()

        # Convert numeric values safely
        likes = safe_int_conversion(row.get('likes', 0))
        comments = safe_int_conversion(row.get('comments', 0))
        shares = safe_int_conversion(row.get('shares', 0))
        impressions = safe_int_conversion(row.get('impressions', 0))
        reach = safe_int_conversion(row.get('reach', 0))
        saves = safe_int_conversion(row.get('saves', 0))
        followers_at_post = safe_int_conversion(row.get('followers_at_post', 0))

        # Get content and metadata
        content = str(row.get('content', ''))[:500]
        title = str(row.get('title', content[:50])) if pd.notna(row.get('title')) else content[:50]
        campaign = str(row.get('campaign', ''))[:100] if pd.notna(row.get('campaign', None)) else None

        # Handle post_type with validation
        post_type = str(row.get('post_type', 'text'))[:50]
        valid_post_types = ['image', 'video', 'text', 'carousel', 'story']
        if post_type not in valid_post_types:
            post_type = 'text'

        # Create post with all fields
        post = Post.objects.create(
            account=account,
            title=title,
            content=content,
            created_at=created_at,
            likes=likes,
            comments=comments,
            shares=shares,
            impressions=impressions,
            reach=reach,
            saves=saves,
            followers_at_post=followers_at_post,
            campaign=campaign,
            post_type=post_type
        )

        return post

    except Exception as e:
        logger.error(f"Error creating post from row: {e}")
        return None


def safe_int_conversion(value, default=0):
    """Safely convert value to integer"""
    try:
        if pd.isna(value):
            return default
        return int(float(value))
    except (ValueError, TypeError):
        return default


@login_required
def upload_csv_view(request):
    """Dedicated CSV upload view"""
    if request.method == 'POST':
        csv_file = request.FILES.get('csv_file')

        if not csv_file:
            messages.error(request, "Please select a CSV file.")
            return redirect('upload_csv')

        try:
            # Read and validate CSV
            df = pd.read_csv(csv_file)

            if df.empty:
                messages.error(request, "The CSV file is empty.")
                return redirect('upload_csv')

            # Validate required columns
            required_cols = ['account_name', 'likes', 'comments', 'shares']
            missing_cols = [col for col in required_cols if col not in df.columns]
            if missing_cols:
                messages.error(request, f"Missing required columns: {', '.join(missing_cols)}")
                return redirect('upload_csv')

            # Process data
            success_count = process_csv_data(df, request.user)

            if success_count > 0:
                messages.success(request, f"Successfully imported {success_count} posts from CSV!")
                return redirect('dashboard')
            else:
                messages.error(request, "No posts were imported. Please check your CSV format.")
                return redirect('upload_csv')

        except Exception as e:
            logger.error(f"Error in upload_csv_view: {e}")
            messages.error(request, f"Error processing file: {str(e)}")
            return redirect('upload_csv')

    return render(request, 'analytics/upload_csv.html')


class DatasetViewSet(viewsets.ModelViewSet):
    """ViewSet for managing datasets"""
    queryset = Dataset.objects.all()
    serializer_class = DatasetSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Return only user's datasets"""
        return self.queryset.filter(user=self.request.user)

    def perform_create(self, serializer):
        """Assign the current user to the dataset"""
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'])
    def analyze(self, request, pk=None):
        """Analyze dataset and create analysis results"""
        try:
            dataset = self.get_object()

            # Verify ownership
            if dataset.user != request.user:
                return Response(
                    {"error": "You don't have permission to analyze this dataset"},
                    status=status.HTTP_403_FORBIDDEN
                )

            df = pd.read_csv(dataset.file.path)

            if df.empty:
                return Response(
                    {"error": "Dataset file is empty"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Calculate comprehensive metrics
            metrics = calculate_dataset_metrics(df)

            # Create analysis result
            analysis = AnalysisResult.objects.create(
                dataset=dataset,
                metrics=metrics
            )

            return Response(AnalysisResultSerializer(analysis).data)

        except Exception as e:
            logger.error(f"Error in dataset analysis: {e}")
            return Response(
                {"error": f"Analysis failed: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST
            )


def calculate_dataset_metrics(df):
    """Calculate comprehensive metrics for dataset analysis"""
    metrics = {
        "total_posts": len(df),
        "total_engagement": 0,
    }

    # Calculate metrics for each engagement type
    for column in ['likes', 'comments', 'shares']:
        if column in df.columns:
            series = pd.to_numeric(df[column], errors='coerce').fillna(0)
            metrics.update({
                f"average_{column}": float(round(series.mean(), 2)),
                f"total_{column}": int(series.sum()),
                f"max_{column}": float(round(series.max(), 2)),
                f"min_{column}": float(round(series.min(), 2)),
            })
            metrics["total_engagement"] += int(series.sum())

    metrics["average_engagement"] = float(round(metrics["total_engagement"] / metrics["total_posts"], 2)) if metrics[
                                                                                                                 "total_posts"] > 0 else 0

    return metrics


# API Views for analytics
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def stats_view(request):
    """API endpoint for basic statistics with caching"""
    try:
        # Generate cache key based on request parameters
        cache_params = {
            'endpoint': 'stats',
            'filters': request.GET.dict()
        }

        # Try to get cached result
        cached_result = get_cached_analytics_result(request.user.id, 'basic_stats', cache_params)
        if cached_result:
            return Response(cached_result)

        # Generate fresh result
        stats = basic_stats()

        # Cache the result
        cache_analytics_result(request.user.id, 'basic_stats', cache_params, stats)

        return Response(stats)

    except Exception as e:
        logger.error(f"Error in stats_view: {e}")
        return Response(
            {"error": "Error calculating statistics"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def correlation_view(request):
    """API endpoint for correlation analysis"""
    try:
        correlation_data = correlation_analysis()
        return Response(correlation_data)
    except Exception as e:
        logger.error(f"Error in correlation_view: {e}")
        return Response(
            {"error": "Error calculating correlations"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def hypothesis_view(request):
    """API endpoint for hypothesis testing"""
    try:
        hypothesis_data = hypothesis_test()
        return Response(hypothesis_data)
    except Exception as e:
        logger.error(f"Error in hypothesis_view: {e}")
        return Response(
            {"error": "Error performing hypothesis test"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def user_stats_view(request):
    """API endpoint for user-specific statistics"""
    try:
        df = get_user_post_dataframe(request.user)
        if df.empty:
            return Response(
                {"message": "No data available for this user"},
                status=status.HTTP_404_NOT_FOUND
            )

        stats = calculate_user_stats(df)
        return Response(stats)

    except Exception as e:
        logger.error(f"Error in user_stats_view: {e}")
        return Response(
            {"error": str(e)},
            status=status.HTTP_400_BAD_REQUEST
        )


def calculate_user_stats(df):
    """Calculate comprehensive user statistics"""
    if df.empty:
        return {
            "total_posts": 0,
            "avg_likes": 0,
            "avg_comments": 0,
            "avg_shares": 0,
            "total_engagement": 0,
            "avg_engagement": 0,
            "max_likes": 0,
            "max_comments": 0,
            "max_shares": 0,
            "most_engaged_post": {}
        }

    # Calculate engagement if not present
    if 'engagement' not in df.columns:
        df['engagement'] = df['likes'] + df['comments'] + df['shares']

    # Find most engaged post
    most_engaged_idx = df["engagement"].idxmax()
    most_engaged_post_data = df.loc[most_engaged_idx]

    return {
        "total_posts": len(df),
        "avg_likes": float(round(df["likes"].mean(), 2)),
        "avg_comments": float(round(df["comments"].mean(), 2)),
        "avg_shares": float(round(df["shares"].mean(), 2)),
        "total_engagement": int(df["engagement"].sum()),
        "avg_engagement": float(round(df["engagement"].mean(), 2)),
        "max_likes": int(df["likes"].max()),
        "max_comments": int(df["comments"].max()),
        "max_shares": int(df["shares"].max()),
        "most_engaged_post": {
            "engagement": int(most_engaged_post_data["engagement"]),
            "likes": int(most_engaged_post_data["likes"]),
            "comments": int(most_engaged_post_data["comments"]),
            "shares": int(most_engaged_post_data["shares"]),
        }
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def ai_insight_view(request):
    """API endpoint for AI-generated insights"""
    try:
        stats = basic_stats()
        insight = generate_ai_insight(stats)
        return Response({"stats": stats, "ai_insight": insight})
    except Exception as e:
        logger.error(f"Error in ai_insight_view: {e}")
        return Response(
            {"error": "Error generating insights"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@login_required
@PerformanceMonitor.track_operation("advanced_dashboard_load")
def dashboard_advanced(request):
    """Advanced dashboard view with filtering options"""
    account_id = request.GET.get("account")
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    # Start with user's posts
    posts = Post.objects.filter(account__user=request.user)

    # Apply filters
    if account_id:
        posts = posts.filter(account__id=account_id)
    if start_date and end_date:
        posts = posts.filter(created_at__date__range=[start_date, end_date])

    # Calculate statistics with optimized queries
    aggregation = posts.aggregate(
        likes_sum=Sum("likes") or 0,
        comments_sum=Sum("comments") or 0,
        shares_sum=Sum("shares") or 0,
        total_posts=Count("id")
    )

    likes_sum = aggregation['likes_sum']
    comments_sum = aggregation['comments_sum']
    shares_sum = aggregation['shares_sum']
    total_posts = aggregation['total_posts']

    stats = {
        "total_likes": likes_sum,
        "total_comments": comments_sum,
        "total_shares": shares_sum,
        "total_posts": total_posts,
        "average_engagement": round((likes_sum + comments_sum + shares_sum) / total_posts, 2) if total_posts > 0 else 0,
    }

    # Generate AI insights
    ai_text = generate_ai_insight(stats)

    # Get user's accounts for filter dropdown
    accounts = SocialAccount.objects.filter(user=request.user).only('id', 'account_name', 'platform')

    return render(request, "analytics/dashboard_advanced.html", {
        "stats": stats,
        "ai_text": ai_text,
        "accounts": accounts,
        "posts": posts.select_related('account').only(
            'account__account_name', 'content', 'created_at', 'likes', 'comments', 'shares'
        ).order_by('-created_at')[:50]  # Limit posts for display
    })


class ScheduledPostListCreateView(generics.ListCreateAPIView):
    serializer_class = ScheduledPostSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Return only user's scheduled posts"""
        return ScheduledPost.objects.filter(account__user=self.request.user).select_related('account').order_by(
            '-scheduled_time')

    def perform_create(self, serializer):
        """Ensure the scheduled post belongs to the user's account"""
        account = serializer.validated_data['account']
        if account.user != self.request.user:
            raise permissions.PermissionDenied("You can only schedule posts for your own accounts")
        serializer.save()


class ScheduledPostDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ScheduledPostSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Return only user's scheduled posts"""
        return ScheduledPost.objects.filter(account__user=self.request.user)


# Post management views
@login_required
def add_post(request):
    """View to add a new post"""
    if request.method == 'POST':
        try:
            account_id = request.POST.get('account')
            title = request.POST.get('title')
            content = request.POST.get('content')
            likes = request.POST.get('likes', 0)
            comments = request.POST.get('comments', 0)
            shares = request.POST.get('shares', 0)

            account = get_object_or_404(SocialAccount, id=account_id, user=request.user)

            Post.objects.create(
                account=account,
                title=title,
                content=content,
                created_at=timezone.now(),
                likes=likes,
                comments=comments,
                shares=shares
            )

            messages.success(request, 'Post created successfully!')
            return redirect('dashboard')

        except Exception as e:
            logger.error(f"Error creating post: {e}")
            messages.error(request, 'Error creating post. Please try again.')

    accounts = SocialAccount.objects.filter(user=request.user)
    return render(request, 'analytics/add_post.html', {'accounts': accounts})


@login_required
def edit_post(request, post_id):
    """View to edit an existing post"""
    post = get_object_or_404(Post, id=post_id, account__user=request.user)

    if request.method == 'POST':
        try:
            post.title = request.POST.get('title')
            post.content = request.POST.get('content')
            post.likes = int(request.POST.get('likes', 0))
            post.comments = int(request.POST.get('comments', 0))
            post.shares = int(request.POST.get('shares', 0))
            post.save()

            messages.success(request, 'Post updated successfully!')
            return redirect('dashboard')
        except Exception as e:
            logger.error(f"Error updating post: {e}")
            messages.error(request, 'Error updating post. Please try again.')

    accounts = SocialAccount.objects.filter(user=request.user)
    return render(request, 'analytics/edit_post.html', {'post': post, 'accounts': accounts})


@login_required
def delete_post(request, post_id):
    """View to delete a post"""
    post = get_object_or_404(Post, id=post_id, account__user=request.user)

    if request.method == 'POST':
        post.delete()
        messages.success(request, 'Post deleted successfully!')
        return redirect('dashboard')

    return render(request, 'analytics/delete_post.html', {'post': post})


@login_required
def create_post(request):
    """View to create a new post or schedule it for later"""
    accounts = SocialAccount.objects.filter(user=request.user)

    if request.method == 'POST':
        account_id = request.POST.get('account')
        title = request.POST.get('title', '').strip()
        content = request.POST.get('content', '').strip()
        scheduled_time = request.POST.get('scheduled_time')
        likes = request.POST.get('likes', 0)
        comments = request.POST.get('comments', 0)
        shares = request.POST.get('shares', 0)

        # Validate required fields
        if not account_id:
            messages.error(request, 'Please select an account.')
            return render(request, 'analytics/create_post.html', {'accounts': accounts})

        if not content:
            messages.error(request, 'Post content is required.')
            return render(request, 'analytics/create_post.html', {'accounts': accounts})

        try:
            # Get account and verify ownership
            account = get_object_or_404(SocialAccount, id=account_id, user=request.user)

            if scheduled_time:  # Schedule the post
                try:
                    scheduled_datetime = timezone.datetime.fromisoformat(scheduled_time)
                    if scheduled_datetime <= timezone.now():
                        messages.error(request, 'Scheduled time must be in the future.')
                        return render(request, 'analytics/create_post.html', {'accounts': accounts})

                    ScheduledPost.objects.create(
                        account=account,
                        title=title,
                        content=content,
                        scheduled_time=scheduled_datetime,
                        status='pending'
                    )
                    messages.success(request, 'Post scheduled successfully!')

                except ValueError:
                    messages.error(request, 'Invalid date format for scheduled time.')
                    return render(request, 'analytics/create_post.html', {'accounts': accounts})

            else:  # Post immediately
                Post.objects.create(
                    account=account,
                    title=title,
                    content=content,
                    created_at=timezone.now(),
                    likes=likes or 0,
                    comments=comments or 0,
                    shares=shares or 0
                )
                messages.success(request, 'Post created successfully!')

            return redirect('dashboard')

        except Exception as e:
            logger.error(f"Error in create_post: {e}")
            messages.error(request, 'An error occurred while creating the post. Please try again.')
            return render(request, 'analytics/create_post.html', {'accounts': accounts})

    # GET request - show the form
    return render(request, 'analytics/create_post.html', {'accounts': accounts})


# Export functions
@login_required
def export_pdf(request):
    """Export PDF report for user's posts"""
    try:
        # Get filter parameters
        account_id = request.GET.get("account")
        start_date = request.GET.get("start_date")
        end_date = request.GET.get("end_date")

        # Filter posts based on parameters
        posts = Post.objects.filter(account__user=request.user)

        if account_id:
            posts = posts.filter(account__id=account_id)
        if start_date and end_date:
            posts = posts.filter(created_at__date__range=[start_date, end_date])

        # Calculate stats for PDF
        total_posts = posts.count()
        total_likes = posts.aggregate(Sum("likes"))["likes__sum"] or 0
        total_comments = posts.aggregate(Sum("comments"))["comments__sum"] or 0
        total_shares = posts.aggregate(Sum("shares"))["shares__sum"] or 0
        total_engagement = total_likes + total_comments + total_shares

        context = {
            "posts": posts.order_by('-created_at'),
            "total_posts": total_posts,
            "total_likes": total_likes,
            "total_comments": total_comments,
            "total_shares": total_shares,
            "total_engagement": total_engagement,
            "generated_date": timezone.now(),
        }

        html_string = render_to_string("analytics/pdf_report.html", context)

        # Try to import WeasyPrint, fallback to simple PDF
        try:
            from weasyprint import HTML
            html = HTML(string=html_string)
            response = HttpResponse(content_type='application/pdf')
            response['Content-Disposition'] = 'attachment; filename="analytics_report.pdf"'
            html.write_pdf(response)
            return response
        except ImportError:
            # Fallback: return HTML that user can print
            messages.warning(request, "PDF generation not available. Showing printable version.")
            return HttpResponse(html_string)

    except Exception as e:
        logger.error(f"Error generating PDF: {e}")
        messages.error(request, "Error generating PDF report.")
        return redirect('dashboard_advanced')


@login_required
def export_zip(request):
    """Export ZIP file (fallback - not available)"""
    messages.error(request, "ZIP export not available. Please use PDF export instead.")
    return redirect('dashboard_advanced')