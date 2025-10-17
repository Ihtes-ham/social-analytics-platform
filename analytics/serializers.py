from rest_framework import serializers
from .models import Dataset, AnalysisResult, SocialAccount, Post, ScheduledPost


class DatasetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dataset
        fields = "__all__"
        read_only_fields = ['uploaded_at']


class AnalysisResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnalysisResult
        fields = "__all__"
        read_only_fields = ['created_at']


class SocialAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = SocialAccount
        fields = ['id', 'platform', 'account_name', 'created_at']
        read_only_fields = ['created_at']


class PostSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source='account.account_name', read_only=True)
    platform = serializers.CharField(source='account.platform', read_only=True)
    total_engagement = serializers.SerializerMethodField(read_only=True)
    engagement_rate = serializers.FloatField(read_only=True)
    ctr = serializers.FloatField(read_only=True)

    class Meta:
        model = Post
        fields = [
            'id', 'account', 'account_name', 'platform', 'title', 'content',
            'created_at', 'likes', 'comments', 'shares', 'total_engagement',
            'impressions', 'reach', 'saves', 'followers_at_post', 'campaign',
            'post_type', 'engagement_rate', 'ctr', 'scheduled_time'
        ]
        read_only_fields = ['created_at', 'engagement_rate', 'ctr', 'total_engagement']

    def get_total_engagement(self, obj):
        """Calculate total engagement from likes, comments, and shares"""
        return obj.likes + obj.comments + obj.shares


class ScheduledPostSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source='account.account_name', read_only=True)
    platform = serializers.CharField(source='account.platform', read_only=True)
    is_due = serializers.BooleanField(read_only=True)

    class Meta:
        model = ScheduledPost
        fields = [
            'id', 'account', 'account_name', 'platform', 'title', 'content',
            'scheduled_time', 'status', 'created_at', 'posted_at',
            'error_message', 'is_due'
        ]
        read_only_fields = ['created_at', 'posted_at', 'error_message', 'status']