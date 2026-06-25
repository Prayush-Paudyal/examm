"""
exams/api_views.py

Read-only REST API for subjects/exams/results/leaderboard.
Used by the PWA / future mobile clients. Write operations (taking an
exam) intentionally stay on the session-authenticated HTML views
since they depend on strict server-side sequencing that a generic
API client should not be able to bypass.
"""
from rest_framework import generics, permissions
from .models import Subject, Exam, Result, Leaderboard
from .serializers import SubjectSerializer, ExamSerializer, ResultSerializer, LeaderboardSerializer


class SubjectListAPI(generics.ListAPIView):
    queryset = Subject.objects.prefetch_related('chapters')
    serializer_class = SubjectSerializer
    permission_classes = [permissions.IsAuthenticated]


class ExamListAPI(generics.ListAPIView):
    queryset = Exam.objects.filter(is_published=True)
    serializer_class = ExamSerializer
    permission_classes = [permissions.IsAuthenticated]


class MyResultsAPI(generics.ListAPIView):
    serializer_class = ResultSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Result.objects.filter(student=self.request.user).select_related('exam')


class LeaderboardAPI(generics.ListAPIView):
    serializer_class = LeaderboardSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        period = self.request.query_params.get('period', 'weekly')
        return Leaderboard.objects.filter(period=period).select_related('student')[:50]
