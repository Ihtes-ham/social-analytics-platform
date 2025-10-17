import os
import zipfile
import tempfile
from django.http import HttpResponse
from django.template.loader import render_to_string
import base64
import io
from .utils import generate_all_charts, get_user_post_dataframe
import logging

logger = logging.getLogger(__name__)


class ReportGenerator:
    def __init__(self, user, filters=None):
        self.user = user
        self.filters = filters or {}
        self.df = get_user_post_dataframe(user)
        self.analytics = None

        # Try to import AdvancedAnalytics if available
        try:
            from .advanced_analytics import AdvancedAnalytics
            if not self.df.empty:
                self.analytics = AdvancedAnalytics(self.df)
        except ImportError:
            logger.warning("AdvancedAnalytics not available, using basic analytics")

    def generate_pdf_report(self):
        """Generate comprehensive PDF report with charts"""
        try:
            # Generate all charts
            charts = generate_all_charts(self.df) if not self.df.empty else {}

            # Prepare context with analytics data
            context = self._prepare_report_context(charts)

            # Render HTML template
            html_string = render_to_string("analytics/pdf_report_enhanced.html", context)

            # Try to generate PDF with WeasyPrint
            try:
                from weasyprint import HTML, CSS
                from weasyprint.text.fonts import FontConfiguration

                font_config = FontConfiguration()
                css = CSS(string='''
                    @page { size: A4; margin: 1cm; }
                    body { font-family: Arial, sans-serif; }
                    .chart { max-width: 100%; height: auto; }
                    .stat-card { border: 1px solid #ddd; padding: 15px; margin: 10px 0; }
                    table { width: 100%; border-collapse: collapse; }
                    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
                ''', font_config=font_config)

                html = HTML(string=html_string)
                pdf_file = html.write_pdf(stylesheets=[css], font_config=font_config)

                return pdf_file

            except ImportError:
                logger.warning("WeasyPrint not available, generating HTML report")
                return self._generate_fallback_report()

        except Exception as e:
            logger.error(f"Error generating PDF report: {e}")
            # Fallback to simple HTML report
            return self._generate_fallback_report()

    def generate_zip_report(self):
        """Generate ZIP file with PDF and chart images"""
        try:
            # Create temporary directory
            with tempfile.TemporaryDirectory() as temp_dir:
                zip_buffer = io.BytesIO()

                # Generate PDF
                pdf_content = self.generate_pdf_report()
                pdf_path = os.path.join(temp_dir, "analytics_report.pdf")
                with open(pdf_path, 'wb') as f:
                    f.write(pdf_content)

                # Generate chart images
                charts = generate_all_charts(self.df) if not self.df.empty else {}
                chart_files = []

                for chart_name, chart_data in charts.items():
                    if chart_data:
                        # Extract base64 image data
                        if isinstance(chart_data, str) and chart_data.startswith('data:image/png;base64,'):
                            chart_data = chart_data.replace('data:image/png;base64,', '')

                        try:
                            image_data = base64.b64decode(chart_data)
                            chart_path = os.path.join(temp_dir, f"{chart_name}_chart.png")

                            with open(chart_path, 'wb') as f:
                                f.write(image_data)
                            chart_files.append(chart_path)
                        except Exception as e:
                            logger.error(f"Error processing chart {chart_name}: {e}")
                            continue

                # Create ZIP file
                with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                    # Add PDF
                    zip_file.write(pdf_path, "analytics_report.pdf")

                    # Add charts
                    for chart_file in chart_files:
                        zip_file.write(chart_file, f"charts/{os.path.basename(chart_file)}")

                zip_buffer.seek(0)
                return zip_buffer.getvalue()

        except Exception as e:
            logger.error(f"Error generating ZIP report: {e}")
            return None

    def _prepare_report_context(self, charts):
        """Prepare context data for report generation"""
        from django.utils import timezone
        from django.db.models import Sum, Avg, Count
        from .models import Post

        # Basic statistics - filter posts based on user and filters
        posts = Post.objects.filter(account__user=self.user)

        if self.filters.get('account'):
            posts = posts.filter(account_id=self.filters['account'])
        if self.filters.get('start_date') and self.filters.get('end_date'):
            posts = posts.filter(created_at__range=[self.filters['start_date'], self.filters['end_date']])

        stats = posts.aggregate(
            total_posts=Count('id'),
            total_likes=Sum('likes') or 0,
            total_comments=Sum('comments') or 0,
            total_shares=Sum('shares') or 0,
            total_impressions=Sum('impressions') or 0,
            total_reach=Sum('reach') or 0,
            total_saves=Sum('saves') or 0,
        )

        # Calculate engagement rate
        total_engagement = (stats['total_likes'] + stats['total_comments'] + stats['total_shares'])
        if stats['total_impressions'] > 0:
            stats['engagement_rate'] = round((total_engagement / stats['total_impressions']) * 100, 2)
        else:
            stats['engagement_rate'] = 0

        # Calculate average engagement per post
        if stats['total_posts'] > 0:
            stats['avg_engagement'] = round(total_engagement / stats['total_posts'], 2)
        else:
            stats['avg_engagement'] = 0

        # Advanced analytics
        advanced_stats = {}
        if self.analytics:
            try:
                advanced_stats = {
                    'best_times': self.analytics.best_posting_times(),
                    'growth': self.analytics.growth_analysis(),
                    'campaign_comparison': self.analytics.campaign_comparison(),
                    'segmentation': self.analytics.engagement_segmentation(),
                }
            except Exception as e:
                logger.error(f"Error in advanced analytics: {e}")
                advanced_stats = {'error': 'Advanced analytics unavailable'}

        # Top performing posts (by engagement)
        top_posts = posts.annotate(
            total_engagement=Sum('likes') + Sum('comments') + Sum('shares')
        ).order_by('-total_engagement')[:10]

        # Platform performance
        platform_stats = posts.values('account__platform').annotate(
            total_posts=Count('id'),
            total_likes=Sum('likes') or 0,
            total_comments=Sum('comments') or 0,
            total_shares=Sum('shares') or 0,
            total_engagement=Sum('likes') + Sum('comments') + Sum('shares')
        ).order_by('-total_engagement')

        # Campaign performance
        campaign_stats = posts.exclude(campaign__isnull=True).exclude(campaign='').values('campaign').annotate(
            total_posts=Count('id'),
            total_engagement=Sum('likes') + Sum('comments') + Sum('shares'),
            avg_engagement=Avg('likes') + Avg('comments') + Avg('shares')
        ).order_by('-total_engagement')

        return {
            'user': self.user,
            'stats': stats,
            'advanced_stats': advanced_stats,
            'top_posts': top_posts,
            'platform_stats': platform_stats,
            'campaign_stats': campaign_stats,
            'charts': charts,
            'generated_date': timezone.now(),
            'filters': self.filters,
            'total_engagement': total_engagement,
        }

    def _generate_fallback_report(self):
        """Generate fallback HTML report if PDF generation fails"""
        charts = generate_all_charts(self.df) if not self.df.empty else {}
        context = self._prepare_report_context(charts)
        html_string = render_to_string("analytics/pdf_report_fallback.html", context)
        return html_string.encode('utf-8')

    def generate_simple_report(self):
        """Generate a simple text-based report"""
        context = self._prepare_report_context({})

        report_lines = [
            f"Social Media Analytics Report",
            f"Generated: {context['generated_date'].strftime('%Y-%m-%d %H:%M')}",
            f"User: {self.user.username}",
            "",
            "=== SUMMARY ===",
            f"Total Posts: {context['stats']['total_posts']}",
            f"Total Likes: {context['stats']['total_likes']}",
            f"Total Comments: {context['stats']['total_comments']}",
            f"Total Shares: {context['stats']['total_shares']}",
            f"Total Engagement: {context['total_engagement']}",
            f"Engagement Rate: {context['stats']['engagement_rate']}%",
            "",
            "=== PLATFORM PERFORMANCE ===",
        ]

        for platform in context['platform_stats']:
            report_lines.append(
                f"{platform['account__platform']}: "
                f"{platform['total_posts']} posts, "
                f"{platform['total_engagement']} engagement"
            )

        report_lines.extend([
            "",
            "=== TOP POSTS ===",
        ])

        for i, post in enumerate(context['top_posts'][:5], 1):
            report_lines.append(
                f"{i}. {post.title[:50]}... - {post.total_engagement} engagement"
            )

        return "\n".join(report_lines).encode('utf-8')


# View functions for report generation
def generate_pdf_report_view(request):
    """View function to generate and download PDF report"""
    try:
        report_generator = ReportGenerator(request.user, request.GET)
        pdf_content = report_generator.generate_pdf_report()

        response = HttpResponse(pdf_content, content_type='application/pdf')
        response['Content-Disposition'] = 'attachment; filename="analytics_report.pdf"'
        return response

    except Exception as e:
        logger.error(f"Error in PDF report view: {e}")
        return HttpResponse("Error generating report", status=500)


def generate_zip_report_view(request):
    """View function to generate and download ZIP report"""
    try:
        report_generator = ReportGenerator(request.user, request.GET)
        zip_content = report_generator.generate_zip_report()

        if zip_content:
            response = HttpResponse(zip_content, content_type='application/zip')
            response['Content-Disposition'] = 'attachment; filename="analytics_report.zip"'
            return response
        else:
            return HttpResponse("Error generating ZIP report", status=500)

    except Exception as e:
        logger.error(f"Error in ZIP report view: {e}")
        return HttpResponse("Error generating report", status=500)


def generate_text_report_view(request):
    """View function to generate and download text report"""
    try:
        report_generator = ReportGenerator(request.user, request.GET)
        text_content = report_generator.generate_simple_report()

        response = HttpResponse(text_content, content_type='text/plain')
        response['Content-Disposition'] = 'attachment; filename="analytics_report.txt"'
        return response

    except Exception as e:
        logger.error(f"Error in text report view: {e}")
        return HttpResponse("Error generating report", status=500)