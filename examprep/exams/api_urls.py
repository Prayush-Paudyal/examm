"""
exams/api_urls.py
"""
from django.urls import path
from . import api_views

urlpatterns = [
    path('subjects/', api_views.SubjectListAPI.as_view(), name='api_subjects'),
    path('exams/', api_views.ExamListAPI.as_view(), name='api_exams'),
    path('my-results/', api_views.MyResultsAPI.as_view(), name='api_my_results'),
    path('leaderboard/', api_views.LeaderboardAPI.as_view(), name='api_leaderboard'),
]
