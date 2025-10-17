from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.http import HttpResponse
import pandas as pd
import json
import base64
import io
from .models import Dataset, AnalysisResult, Post  # FIXED: Dataset instead of Datasets
from .serializers import DatasetSerializer, AnalysisResultSerializer  # FIXED: DatasetSerializer
from .utils import generate_all_charts, get_user_post_dataframe
import logging

logger = logging.getLogger(__name__)


class DatasetUploadViewSet(viewsets.ViewSet):
    """Handle dataset upload and analysis - matches required API structure"""
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=['post'])
    def upload(self, request):
        """POST /api/upload/ - Upload dataset"""
        try:
            if 'file' not in request.FILES:
                return Response(
                    {"error": "No file provided"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            file = request.FILES['file']

            # Validate file type
            if not file.name.endswith(('.csv', '.xlsx')):
                return Response(
                    {"error": "Only CSV and Excel files are supported"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Create dataset record
            dataset = Dataset.objects.create(  # FIXED: Dataset instead of Datasets
                user=request.user,
                file=file
            )

            return Response({
                "id": dataset.id,
                "message": "File uploaded successfully",
                "filename": file.name,
                "uploaded_at": dataset.uploaded_at
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            logger.error(f"Error in dataset upload: {e}")
            return Response(
                {"error": f"Upload failed: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=False, methods=['post'])
    def analyze(self, request):
        """POST /api/analyze/ - Trigger analysis on dataset"""
        try:
            dataset_id = request.data.get('dataset_id')
            if not dataset_id:
                return Response(
                    {"error": "dataset_id is required"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Get dataset - FIXED: Dataset instead of Datasets
            dataset = Dataset.objects.get(id=dataset_id, user=request.user)

            # Read and process data
            if dataset.file.name.endswith('.csv'):
                df = pd.read_csv(dataset.file.path)
            else:
                df = pd.read_excel(dataset.file.path)

            # Perform comprehensive analysis using utils functions
            from .utils import basic_stats, correlation_analysis, hypothesis_test

            analysis_results = {
                "basic_stats": basic_stats(),
                "correlation_analysis": correlation_analysis(),
                "hypothesis_test": hypothesis_test(),
                "total_records": len(df),
                "columns_analyzed": list(df.columns),
                "charts_generated": list(generate_all_charts(df).keys()) if not df.empty else []
            }

            # Create analysis result
            analysis = AnalysisResult.objects.create(
                dataset=dataset,
                metrics=analysis_results
            )

            return Response({
                "analysis_id": analysis.id,
                "message": "Analysis completed successfully",
                "results_available": True,
                "charts_available": len(analysis_results["charts_generated"])
            })

        except Dataset.DoesNotExist:  # FIXED: Dataset instead of Datasets
            return Response(
                {"error": "Dataset not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f"Error in dataset analysis: {e}")
            return Response(
                {"error": f"Analysis failed: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST
            )


class AnalysisResultsViewSet(viewsets.ViewSet):
    """Handle analysis results retrieval"""
    permission_classes = [IsAuthenticated]

    def retrieve(self, request, pk=None):
        """GET /api/analysis/{id}/ - Get JSON results"""
        try:
            analysis = AnalysisResult.objects.get(id=pk, dataset__user=request.user)

            return Response({
                "analysis_id": analysis.id,
                "dataset": analysis.dataset.file.name,
                "analyzed_at": analysis.created_at,
                "metrics": analysis.metrics
            })

        except AnalysisResult.DoesNotExist:
            return Response(
                {"error": "Analysis result not found"},
                status=status.HTTP_404_NOT_FOUND
            )

    @action(detail=True, methods=['get'])
    def charts(self, request, pk=None):
        """GET /api/analysis/{id}/charts/ - Get chart image"""
        try:
            chart_type = request.query_params.get('chart', 'trend')
            analysis = AnalysisResult.objects.get(id=pk, dataset__user=request.user)

            # Regenerate chart
            dataset = analysis.dataset

            if dataset.file.name.endswith('.csv'):
                df = pd.read_csv(dataset.file.path)
            else:
                df = pd.read_excel(dataset.file.path)

            charts = generate_all_charts(df)

            if chart_type in charts and charts[chart_type]:
                # Return chart as image
                chart_data = charts[chart_type]

                # Ensure we have clean base64 data
                if isinstance(chart_data, str) and chart_data.startswith('data:image/png;base64,'):
                    chart_data = chart_data.replace('data:image/png;base64,', '')

                try:
                    image_data = base64.b64decode(chart_data)
                    response = HttpResponse(image_data, content_type='image/png')
                    response['Content-Disposition'] = f'attachment; filename="{chart_type}_chart.png"'
                    return response
                except Exception as decode_error:
                    logger.error(f"Error decoding chart data: {decode_error}")
                    return Response(
                        {"error": "Invalid chart data"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )
            else:
                return Response(
                    {"error": f"Chart type '{chart_type}' not available. Available charts: {list(charts.keys())}"},
                    status=status.HTTP_404_NOT_FOUND
                )

        except AnalysisResult.DoesNotExist:
            return Response(
                {"error": "Analysis result not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f"Error generating chart: {e}")
            return Response(
                {"error": f"Chart generation failed: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# Additional API endpoints for social media analytics
class SocialAnalyticsViewSet(viewsets.ViewSet):
    """Social media analytics API endpoints"""
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=['get'])
    def user_insights(self, request):
        """GET /api/social-analytics/user-insights/ - Get user-specific insights"""
        try:
            df = get_user_post_dataframe(request.user)

            if df.empty:
                return Response({
                    "message": "No post data available for analysis",
                    "has_data": False
                })

            from .utils import generate_ai_insight, basic_stats

            stats = basic_stats()
            ai_insight = generate_ai_insight(stats)

            # Calculate additional insights
            total_engagement = df['engagement'].sum() if 'engagement' in df.columns else 0
            avg_engagement = df['engagement'].mean() if 'engagement' in df.columns else 0
            best_performing_post = df.loc[
                df['engagement'].idxmax()] if not df.empty and 'engagement' in df.columns else None

            insights = {
                "has_data": True,
                "total_posts": len(df),
                "total_engagement": int(total_engagement),
                "average_engagement": float(round(avg_engagement, 2)),
                "ai_insight": ai_insight,
                "best_performing_post": {
                    "engagement": int(best_performing_post['engagement']) if best_performing_post is not None else 0,
                    "likes": int(best_performing_post['likes']) if best_performing_post is not None else 0,
                    "comments": int(best_performing_post['comments']) if best_performing_post is not None else 0,
                    "shares": int(best_performing_post['shares']) if best_performing_post is not None else 0,
                } if best_performing_post is not None else None
            }

            return Response(insights)

        except Exception as e:
            logger.error(f"Error in user insights: {e}")
            return Response(
                {"error": f"Failed to generate insights: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'])
    def engagement_metrics(self, request):
        """GET /api/social-analytics/engagement-metrics/ - Get engagement metrics"""
        try:
            df = get_user_post_dataframe(request.user)

            if df.empty:
                return Response({
                    "message": "No data available",
                    "has_data": False
                })

            metrics = {
                "has_data": True,
                "total_likes": int(df['likes'].sum()),
                "total_comments": int(df['comments'].sum()),
                "total_shares": int(df['shares'].sum()),
                "average_likes": float(round(df['likes'].mean(), 2)),
                "average_comments": float(round(df['comments'].mean(), 2)),
                "average_shares": float(round(df['shares'].mean(), 2)),
                "posts_analyzed": len(df),
                "date_range": {
                    "start": df['created_at'].min().strftime('%Y-%m-%d') if not df.empty else None,
                    "end": df['created_at'].max().strftime('%Y-%m-%d') if not df.empty else None
                }
            }

            return Response(metrics)

        except Exception as e:
            logger.error(f"Error in engagement metrics: {e}")
            return Response(
                {"error": f"Failed to calculate metrics: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )