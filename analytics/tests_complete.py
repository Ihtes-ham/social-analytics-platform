from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from .models import SocialAccount, Post, Dataset, AnalysisResult, ScheduledPost
import pandas as pd
import numpy as np
import json
import tempfile
import os


class AnalyticsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.client.login(username='testuser', password='testpass123')

        # Create test social account
        self.account = SocialAccount.objects.create(
            user=self.user,
            platform='twitter',
            account_name='test_account'
        )

        # Create test posts
        self.post1 = Post.objects.create(
            account=self.account,
            title='Test Post 1',
            content='This is a test post',
            likes=100,
            comments=20,
            shares=10,
            impressions=1000,
            reach=800,
            saves=5,
            followers_at_post=10000
        )

        self.post2 = Post.objects.create(
            account=self.account,
            title='Test Post 2',
            content='Another test post',
            likes=150,
            comments=25,
            shares=15,
            impressions=1200,
            reach=950,
            saves=8,
            followers_at_post=10500
        )

    def test_home_page(self):
        """Test home page is accessible"""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

    def test_dashboard_access(self):
        """Test dashboard is accessible"""
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dashboard')  # Adjust based on your actual template content

    def test_dashboard_advanced_access(self):
        """Test advanced dashboard is accessible"""
        response = self.client.get('/dashboard/advanced/')
        self.assertEqual(response.status_code, 200)

    def test_csv_upload(self):
        """Test CSV upload functionality"""
        csv_content = """account_name,likes,comments,shares,impressions,reach,content,created_at,platform
test_account,100,20,10,1000,800,"Test content",2024-01-15 14:30:00,twitter
test_account,150,25,15,1200,950,"Another test",2024-01-16 10:00:00,twitter"""

        csv_file = SimpleUploadedFile(
            "test_data.csv",
            csv_content.encode('utf-8'),
            content_type="text/csv"
        )

        response = self.client.post('/upload-csv/', {'csv_file': csv_file})
        # Should redirect after success (302) or show success message (200)
        self.assertIn(response.status_code, [200, 302])

        # Verify posts were created (2 existing + 2 new = 4 total)
        self.assertEqual(Post.objects.count(), 4)

    def test_api_stats_endpoint(self):
        """Test stats API endpoint"""
        response = self.client.get('/api/stats/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('total_posts', data)

    def test_api_correlation_endpoint(self):
        """Test correlation API endpoint"""
        response = self.client.get('/api/correlation/')
        self.assertEqual(response.status_code, 200)

    def test_api_ai_insights_endpoint(self):
        """Test AI insights API endpoint"""
        response = self.client.get('/api/ai-insights/')
        self.assertEqual(response.status_code, 200)

    def test_api_user_stats_endpoint(self):
        """Test user stats API endpoint"""
        response = self.client.get('/api/user-stats/')
        self.assertEqual(response.status_code, 200)

    def test_api_hypothesis_endpoint(self):
        """Test hypothesis testing API endpoint"""
        response = self.client.get('/api/hypothesis/')
        self.assertEqual(response.status_code, 200)

    def test_post_creation(self):
        """Test creating a new post"""
        response = self.client.post('/create-post/', {
            'account': self.account.id,
            'title': 'New Test Post',
            'content': 'This is a new test post',
            'likes': 200,
            'comments': 30,
            'shares': 20
        })
        self.assertIn(response.status_code, [200, 302])

        # Verify post was created
        self.assertEqual(Post.objects.count(), 3)
        new_post = Post.objects.get(title='New Test Post')
        self.assertEqual(new_post.likes, 200)

    def test_post_editing(self):
        """Test editing an existing post"""
        response = self.client.post(f'/posts/edit/{self.post1.id}/', {
            'account': self.account.id,
            'title': 'Updated Post Title',
            'content': 'Updated content',
            'likes': 300,
            'comments': 40,
            'shares': 25
        })
        self.assertIn(response.status_code, [200, 302])

        # Verify post was updated
        self.post1.refresh_from_db()
        self.assertEqual(self.post1.title, 'Updated Post Title')
        self.assertEqual(self.post1.likes, 300)

    def test_post_deletion(self):
        """Test deleting a post"""
        initial_count = Post.objects.count()
        response = self.client.post(f'/posts/delete/{self.post1.id}/')
        self.assertIn(response.status_code, [200, 302])

        # Verify post was deleted
        self.assertEqual(Post.objects.count(), initial_count - 1)

    def test_export_pdf(self):
        """Test PDF export functionality"""
        response = self.client.get('/export-pdf/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(response['Content-Type'], ['application/pdf', 'text/html'])

    def test_export_zip(self):
        """Test ZIP export functionality"""
        response = self.client.get('/export-zip/')
        self.assertIn(response.status_code, [200, 302])

    def test_social_accounts_api(self):
        """Test social accounts API"""
        response = self.client.get('/api/social-accounts/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsInstance(data, list)

    def test_posts_api(self):
        """Test posts API"""
        response = self.client.get('/api/posts/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsInstance(data, list)

    def test_scheduled_posts_api(self):
        """Test scheduled posts API"""
        response = self.client.get('/api/scheduled-posts/')
        self.assertEqual(response.status_code, 200)

    def test_unauthorized_access(self):
        """Test that unauthorized users are redirected"""
        self.client.logout()
        response = self.client.get('/dashboard/')
        self.assertIn(response.status_code, [302, 403])  # Redirect to login or forbidden


class AdvancedAnalyticsTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='analyticstest',
            password='testpass123'
        )
        self.account = SocialAccount.objects.create(
            user=self.user,
            platform='instagram',
            account_name='test_instagram'
        )

    def test_advanced_analytics_functionality(self):
        """Test advanced analytics functionality"""
        try:
            from .advanced_analytics import AdvancedAnalytics

            # Create test dataframe
            data = {
                'created_at': pd.date_range('2024-01-01', periods=10, freq='D'),
                'likes': [100, 150, 200, 180, 220, 250, 230, 210, 240, 260],
                'comments': [10, 15, 20, 18, 22, 25, 23, 21, 24, 26],
                'shares': [5, 8, 10, 9, 11, 12, 10, 9, 11, 13],
                'impressions': [1000, 1200, 1500, 1400, 1600, 1800, 1700, 1600, 1750, 1900],
                'campaign': ['A', 'A', 'B', 'B', 'A', 'A', 'B', 'B', 'A', 'A']
            }
            df = pd.DataFrame(data)
            df['engagement'] = df['likes'] + df['comments'] + df['shares']

            analytics = AdvancedAnalytics(df)

            # Test best posting times
            result = analytics.best_posting_times()
            self.assertIsNotNone(result)

            # Test campaign comparison
            result = analytics.campaign_comparison()
            self.assertIsNotNone(result)

            # Test growth analysis
            result = analytics.growth_analysis()
            self.assertIsNotNone(result)

        except ImportError:
            # Skip if advanced_analytics module doesn't exist
            self.skipTest("advanced_analytics module not available")

    def test_performance_large_dataset(self):
        """Test performance with larger dataset"""
        try:
            from .advanced_analytics import AdvancedAnalytics

            # Create larger test dataset
            np.random.seed(42)  # For reproducible results
            large_data = {
                'created_at': pd.date_range('2024-01-01', periods=1000, freq='H'),
                'likes': np.random.randint(0, 500, 1000),
                'comments': np.random.randint(0, 50, 1000),
                'shares': np.random.randint(0, 100, 1000),
                'impressions': np.random.randint(1000, 10000, 1000),
            }
            df = pd.DataFrame(large_data)

            # Test processing time
            import time
            start_time = time.time()

            analytics = AdvancedAnalytics(df)
            result = analytics.best_posting_times()

            end_time = time.time()
            processing_time = end_time - start_time

            # Should process 1000 rows in reasonable time
            self.assertLess(processing_time, 10)  # Less than 10 seconds
            self.assertIsNotNone(result)

        except ImportError:
            self.skipTest("advanced_analytics module not available")


class DatasetModelTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='datasettest',
            password='testpass123'
        )

    def test_dataset_creation(self):
        """Test dataset model creation"""
        dataset = Dataset.objects.create(
            user=self.user,
            name='Test Dataset',
            description='Test dataset description'
        )
        self.assertEqual(dataset.name, 'Test Dataset')
        self.assertEqual(dataset.user, self.user)


class AnalysisResultTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='analysistest',
            password='testpass123'
        )
        self.dataset = Dataset.objects.create(
            user=self.user,
            name='Test Dataset for Analysis'
        )

    def test_analysis_result_creation(self):
        """Test analysis result model creation"""
        analysis_result = AnalysisResult.objects.create(
            dataset=self.dataset,
            metrics={'total_posts': 10, 'avg_likes': 150.5}
        )
        self.assertEqual(analysis_result.dataset, self.dataset)
        self.assertIn('total_posts', analysis_result.metrics)


class ScheduledPostTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='scheduletest',
            password='testpass123'
        )
        self.account = SocialAccount.objects.create(
            user=self.user,
            platform='facebook',
            account_name='test_facebook'
        )

    def test_scheduled_post_creation(self):
        """Test scheduled post model creation"""
        from django.utils import timezone
        import datetime

        scheduled_time = timezone.now() + datetime.timedelta(days=1)
        scheduled_post = ScheduledPost.objects.create(
            account=self.account,
            title='Scheduled Post',
            content='This is a scheduled post',
            scheduled_time=scheduled_time,
            status='pending'
        )
        self.assertEqual(scheduled_post.title, 'Scheduled Post')
        self.assertEqual(scheduled_post.status, 'pending')


class AuthenticationTestCase(TestCase):
    def test_login_required_views(self):
        """Test that protected views require login"""
        client = Client()

        # Test accessing dashboard without login
        response = client.get('/dashboard/')
        self.assertNotEqual(response.status_code, 200)  # Should not be accessible

        # Test accessing API without login
        response = client.get('/api/stats/')
        self.assertEqual(response.status_code, 403)  # Forbidden for unauthenticated users


class ErrorHandlingTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='errortest',
            password='testpass123'
        )
        self.client.login(username='errortest', password='testpass123')

    def test_invalid_csv_upload(self):
        """Test handling of invalid CSV upload"""
        invalid_csv_content = """invalid,header,columns
1,2,3
4,5,6"""

        csv_file = SimpleUploadedFile(
            "invalid_data.csv",
            invalid_csv_content.encode('utf-8'),
            content_type="text/csv"
        )

        response = self.client.post('/upload-csv/', {'csv_file': csv_file})
        # Should handle error gracefully (not crash)
        self.assertIn(response.status_code, [200, 302])

    def test_nonexistent_post_operations(self):
        """Test operations on non-existent posts"""
        response = self.client.get('/posts/edit/99999/')  # Non-existent ID
        self.assertEqual(response.status_code, 404)

        response = self.client.post('/posts/delete/99999/')
        self.assertEqual(response.status_code, 404)


if __name__ == '__main__':
    import django
    django.setup()
    unittest.main()