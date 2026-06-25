"""
exams/serializers.py
"""
from rest_framework import serializers
from .models import Subject, Chapter, Question, Option, Exam, Result, Leaderboard


class OptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        fields = ['id', 'label', 'text']  # is_correct intentionally excluded from API output


class QuestionSerializer(serializers.ModelSerializer):
    options = OptionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = ['id', 'text', 'difficulty', 'marks', 'options']


class ChapterSerializer(serializers.ModelSerializer):
    class Meta:
        model = Chapter
        fields = ['id', 'name', 'order']


class SubjectSerializer(serializers.ModelSerializer):
    chapters = ChapterSerializer(many=True, read_only=True)

    class Meta:
        model = Subject
        fields = ['id', 'name', 'slug', 'icon_class', 'description', 'chapters']


class ExamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exam
        fields = [
            'id', 'title', 'description', 'total_questions',
            'duration_minutes', 'total_marks', 'is_mixed_entrance',
        ]


class ResultSerializer(serializers.ModelSerializer):
    exam_title = serializers.CharField(source='exam.title', read_only=True)

    class Meta:
        model = Result
        fields = [
            'id', 'exam_title', 'total_questions', 'correct_count',
            'wrong_count', 'skipped_count', 'total_marks_obtained',
            'percentage', 'rank', 'created_at',
        ]


class LeaderboardSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.get_full_name', read_only=True)

    class Meta:
        model = Leaderboard
        fields = ['rank', 'student_name', 'score', 'period', 'period_start', 'period_end']
