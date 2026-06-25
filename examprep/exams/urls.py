"""
exams/urls.py
"""
from django.urls import path
from . import views

app_name = 'exams'

urlpatterns = [
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('subjects/', views.subject_list_view, name='subjects'),
    path('list/', views.exam_list_view, name='exam_list'),

    path('<int:exam_id>/start/', views.exam_start_view, name='exam_start'),
    path('attempt/<int:attempt_id>/', views.take_exam_view, name='take_exam'),
    path('attempt/<int:attempt_id>/submit-answer/', views.submit_answer_view, name='submit_answer'),
    path('attempt/<int:attempt_id>/violation/', views.report_violation_view, name='report_violation'),
    path('attempt/<int:attempt_id>/result/', views.result_detail_view, name='result_detail'),

    path('my-results/', views.my_results_view, name='my_results'),
    path('leaderboard/', views.leaderboard_view, name='leaderboard'),
    path('bookmark/<int:question_id>/', views.toggle_bookmark_view, name='toggle_bookmark'),
]
