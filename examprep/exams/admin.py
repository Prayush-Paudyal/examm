"""
exams/admin.py

Admin-facing question bank & exam management, including:
 - inline Option editing
 - bulk CSV/Excel question import
 - exam publish/unpublish actions
 - student-attempt reset action
 - CSV result export
"""
import csv
import io
from django import forms
from django.contrib import admin, messages
from django.http import HttpResponse
from django.urls import path
from django.shortcuts import render, redirect

from .models import (
    Subject, Chapter, Question, Option, Exam, ExamAttempt,
    ExamQuestion, StudentAnswer, Result, Leaderboard, ActivityLog,
)


class ChapterInline(admin.TabularInline):
    model = Chapter
    extra = 1


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'order', 'chapter_count')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ChapterInline]

    def chapter_count(self, obj):
        return obj.chapters.count()


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = ('name', 'subject', 'order')
    list_filter = ('subject',)
    search_fields = ('name',)


class OptionInline(admin.TabularInline):
    model = Option
    extra = 4
    max_num = 4


class CSVImportForm(forms.Form):
    csv_file = forms.FileField(
        help_text="Columns: subject,chapter,question,option_a,option_b,option_c,"
                   "option_d,correct_answer,difficulty,marks,explanation"
    )


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('short_text', 'subject', 'chapter', 'difficulty', 'marks', 'is_active')
    list_filter = ('subject', 'chapter', 'difficulty', 'is_active')
    search_fields = ('text',)
    inlines = [OptionInline]
    actions = ['activate_questions', 'deactivate_questions']
    change_list_template = 'admin/exams/question_changelist.html'

    def short_text(self, obj):
        return obj.text[:80]

    @admin.action(description="Mark selected questions active")
    def activate_questions(self, request, queryset):
        queryset.update(is_active=True)

    @admin.action(description="Mark selected questions inactive")
    def deactivate_questions(self, request, queryset):
        queryset.update(is_active=False)

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path('import-csv/', self.admin_site.admin_view(self.import_csv), name='exams_question_import_csv'),
        ]
        return custom + urls

    def import_csv(self, request):
        """Bulk-upload questions via CSV (Excel exported as CSV also works)."""
        if request.method == 'POST':
            form = CSVImportForm(request.POST, request.FILES)
            if form.is_valid():
                csv_file = form.cleaned_data['csv_file']
                decoded = csv_file.read().decode('utf-8-sig')
                reader = csv.DictReader(io.StringIO(decoded))
                created, errors = 0, []

                for row_num, row in enumerate(reader, start=2):
                    try:
                        subject, _ = Subject.objects.get_or_create(
                            name=row['subject'].strip(),
                            defaults={'slug': row['subject'].strip().lower().replace(' ', '-')},
                        )
                        chapter, _ = Chapter.objects.get_or_create(
                            subject=subject, name=row['chapter'].strip()
                        )
                        question = Question.objects.create(
                            subject=subject,
                            chapter=chapter,
                            text=row['question'].strip(),
                            difficulty=row.get('difficulty', 'medium').strip().lower() or 'medium',
                            marks=int(row.get('marks') or 1),
                            explanation=row.get('explanation', '').strip(),
                            created_by=request.user,
                        )
                        options_map = {
                            'A': row['option_a'], 'B': row['option_b'],
                            'C': row['option_c'], 'D': row['option_d'],
                        }
                        correct_label = row['correct_answer'].strip().upper()
                        for label, text in options_map.items():
                            Option.objects.create(
                                question=question, label=label, text=text.strip(),
                                is_correct=(label == correct_label),
                            )
                        created += 1
                    except Exception as e:
                        errors.append(f"Row {row_num}: {e}")

                messages.success(request, f"Imported {created} questions.")
                if errors:
                    messages.warning(request, f"{len(errors)} rows failed: " + "; ".join(errors[:5]))
                return redirect('..')
        else:
            form = CSVImportForm()

        return render(request, 'admin/exams/csv_import_form.html', {'form': form, 'title': 'Bulk Import Questions'})


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'duration_minutes', 'total_questions', 'total_marks',
        'is_published', 'attempt_count',
    )
    list_filter = ('is_published', 'is_mixed_entrance')
    filter_horizontal = ('subjects', 'chapters')
    actions = ['publish_exams', 'unpublish_exams']

    def attempt_count(self, obj):
        return obj.attempts.count()

    @admin.action(description="Publish selected exams")
    def publish_exams(self, request, queryset):
        queryset.update(is_published=True)

    @admin.action(description="Unpublish selected exams")
    def unpublish_exams(self, request, queryset):
        queryset.update(is_published=False)


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = ('student', 'exam', 'status', 'started_at', 'violation_count')
    list_filter = ('status', 'exam')
    search_fields = ('student__username', 'student__email')
    actions = ['reset_attempt']

    @admin.action(description="Reset selected attempts (allow student to retake)")
    def reset_attempt(self, request, queryset):
        count = queryset.count()
        queryset.delete()
        messages.success(request, f"Reset {count} attempt(s). Students may now retake those exams.")


@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ('student', 'exam', 'percentage', 'rank', 'created_at')
    list_filter = ('exam',)
    search_fields = ('student__username', 'student__email')
    actions = ['export_csv']

    @admin.action(description="Export selected results to CSV")
    def export_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="results_export.csv"'
        writer = csv.writer(response)
        writer.writerow(['Student', 'Email', 'Exam', 'Correct', 'Wrong', 'Skipped', 'Marks', 'Percentage', 'Rank'])
        for r in queryset.select_related('student', 'exam'):
            writer.writerow([
                r.student.get_full_name() or r.student.username, r.student.email, r.exam.title,
                r.correct_count, r.wrong_count, r.skipped_count,
                r.total_marks_obtained, r.percentage, r.rank,
            ])
        return response


@admin.register(Leaderboard)
class LeaderboardAdmin(admin.ModelAdmin):
    list_display = ('period', 'rank', 'student', 'score', 'period_start', 'period_end')
    list_filter = ('period',)


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'detail', 'ip_address')
    list_filter = ('action',)
    search_fields = ('user__username', 'detail')
    readonly_fields = [f.name for f in ActivityLog._meta.fields]
