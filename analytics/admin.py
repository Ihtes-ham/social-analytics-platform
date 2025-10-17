from django.contrib import admin
from .models import SocialAccount, Post, ScheduledPost


@admin.register(SocialAccount)
class SocialAccountAdmin(admin.ModelAdmin):
    list_display = ('user', 'platform', 'account_name', 'created_at')
    search_fields = ('account_name', 'platform', 'user__username')
    list_filter = ('platform', 'created_at')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('account', 'title', 'created_at', 'likes', 'comments', 'shares', 'total_engagement', 'scheduled_time')
    search_fields = ('account__account_name', 'title', 'content')
    list_filter = ('account__platform', 'created_at', 'scheduled_time')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'

    def total_engagement(self, obj):
        return obj.likes + obj.comments + obj.shares
    total_engagement.short_description = 'Total Engagement'


@admin.register(ScheduledPost)
class ScheduledPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'account', 'scheduled_time', 'status', 'created_at', 'is_due')
    list_filter = ('status', 'account__platform', 'scheduled_time')
    search_fields = ('title', 'account__account_name', 'content')
    readonly_fields = ('created_at', 'posted_at', 'error_message')
    date_hierarchy = 'scheduled_time'
    actions = ['mark_as_posted', 'mark_as_failed']

    def is_due(self, obj):
        return obj.is_due()
    is_due.boolean = True
    is_due.short_description = 'Is Due'

    def mark_as_posted(self, request, queryset):
        updated = queryset.update(status='posted')
        self.message_user(request, f'{updated} scheduled posts marked as posted.')
    mark_as_posted.short_description = "Mark selected posts as posted"

    def mark_as_failed(self, request, queryset):
        updated = queryset.update(status='failed')
        self.message_user(request, f'{updated} scheduled posts marked as failed.')
    mark_as_failed.short_description = "Mark selected posts as failed"