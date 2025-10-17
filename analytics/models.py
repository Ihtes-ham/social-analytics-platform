from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Dataset(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    file = models.FileField(upload_to='datasets/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.file.name} uploaded by {self.user.username}"


class AnalysisResult(models.Model):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE)
    metrics = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Analysis for {self.dataset.file.name}"


class SocialAccount(models.Model):
    PLATFORM_CHOICES = [
        ('twitter', 'Twitter'),
        ('facebook', 'Facebook'),
        ('linkedin', 'LinkedIn'),
        ('instagram', 'Instagram'),
        ('custom', 'Custom'),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    platform = models.CharField(max_length=20, choices=PLATFORM_CHOICES, default='custom')
    account_name = models.CharField(max_length=100)
    api_key = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'account_name', 'platform']
        indexes = [
            models.Index(fields=['user', 'platform']),
            models.Index(fields=['account_name']),
        ]

    def __str__(self):
        return f"{self.account_name} on {self.platform}"


class Post(models.Model):
    POST_TYPE_CHOICES = [
        ('image', 'Image'),
        ('video', 'Video'),
        ('text', 'Text'),
        ('carousel', 'Carousel'),
        ('story', 'Story')
    ]

    account = models.ForeignKey(SocialAccount, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    # Basic engagement metrics
    likes = models.PositiveIntegerField(default=0)
    comments = models.PositiveIntegerField(default=0)
    shares = models.PositiveIntegerField(default=0)

    # Analytics metrics
    impressions = models.PositiveIntegerField(default=0)
    reach = models.PositiveIntegerField(default=0)
    saves = models.PositiveIntegerField(default=0)
    followers_at_post = models.PositiveIntegerField(default=0)
    campaign = models.CharField(max_length=100, blank=True, null=True)

    # Platform-specific fields
    post_type = models.CharField(
        max_length=50,
        choices=POST_TYPE_CHOICES,
        default='text'
    )

    # Derived metrics (calculated fields)
    engagement_rate = models.FloatField(default=0.0)
    ctr = models.FloatField(default=0.0)  # Click-through rate

    scheduled_time = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['created_at']),
            models.Index(fields=['account', 'created_at']),
            models.Index(fields=['likes']),
            models.Index(fields=['campaign']),
            models.Index(fields=['post_type']),
            models.Index(fields=['account', 'created_at', 'likes']),
        ]

    def __str__(self):
        return f"Post by {self.account.account_name} - {self.created_at.strftime('%Y-%m-%d')}"

    @property
    def total_engagement(self):
        return self.likes + self.comments + self.shares

    def calculate_engagement_rate(self):
        """Calculate engagement rate: (likes + comments + shares) / impressions"""
        if self.impressions > 0:
            return (self.total_engagement / self.impressions) * 100
        return 0.0

    def calculate_ctr(self):
        """Calculate click-through rate if applicable"""
        return 0.0  # Can be customized based on platform

    def save(self, *args, **kwargs):
        # Auto-calculate derived metrics before saving
        self.engagement_rate = self.calculate_engagement_rate()
        self.ctr = self.calculate_ctr()
        super().save(*args, **kwargs)

    def is_scheduled(self):
        return self.scheduled_time is not None


class ScheduledPost(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('posted', 'Posted'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    account = models.ForeignKey(SocialAccount, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    content = models.TextField()
    scheduled_time = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    posted_at = models.DateTimeField(blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['scheduled_time']
        indexes = [
            models.Index(fields=['scheduled_time']),
            models.Index(fields=['status', 'scheduled_time']),
            models.Index(fields=['account', 'scheduled_time']),
        ]

    def is_due(self):
        return self.status == 'pending' and self.scheduled_time <= timezone.now()

    def mark_as_posted(self):
        self.status = 'posted'
        self.posted_at = timezone.now()
        self.save()

    def mark_as_failed(self, error_message=""):
        self.status = 'failed'
        self.error_message = error_message
        self.save()

    def __str__(self):
        return f"{self.title} — {self.status}"