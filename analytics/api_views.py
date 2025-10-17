from rest_framework import generics, permissions
from .models import SocialAccount, Post
from .serializers import SocialAccountSerializer, PostSerializer

# Social Accounts API
class SocialAccountListCreate(generics.ListCreateAPIView):
    serializer_class = SocialAccountSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return SocialAccount.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


# Posts API
class PostListCreate(generics.ListCreateAPIView):
    serializer_class = PostSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Post.objects.filter(account__user=self.request.user)

    def perform_create(self, serializer):
        account = serializer.validated_data['account']
        if account.user != self.request.user:
            raise permissions.PermissionDenied("You don’t own this account.")
        serializer.save()
