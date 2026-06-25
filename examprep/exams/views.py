"""
exams/views.py
"""
import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.db.models import Avg
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect

from accounts.models import StudentProfile
from .models import (
    Subject, Chapter, Exam, ExamAttempt, ExamQuestion,
    StudentAnswer, Result, Leaderboard, ActivityLog, Question,
)


def is_admin(user):
    return user.is_authenticated and (user.is_exam_admin)


# ---------------------------------------------------------------------
# STUDENT DASHBOARD
# ---------------------------------------------------------------------
@login_required
def dashboard_view(request):
    profile, _ = StudentProfile.objects.get_or_create(user=request.user)
    profile.recalculate()

    recent_results = Result.objects.filter(student=request.user).select_related('exam')[:5]
    subjects = Subject.objects.all()

    # subject-wise average performance for the dashboard chart
    subject_performance = []
    for subj in subjects:
        results = Result.objects.filter(student=request.user, exam__subjects=subj)
        avg_score = results.aggregate(avg=Avg('percentage'))['avg'] or 0
        subject_performance.append({
            'subject': subj.name,
            'attempts': results.count(),
            'average': round(avg_score, 1),
        })

    exams = Exam.objects.filter(is_published=True)
    taken_exam_ids = set(
        ExamAttempt.objects.filter(student=request.user).values_list('exam_id', flat=True)
    )

    context = {
        'profile': profile,
        'recent_results': recent_results,
        'subjects': subjects,
        'subject_performance': subject_performance,
        'exams': exams,
        'taken_exam_ids': taken_exam_ids,
    }
    return render(request, 'exams/dashboard.html', context)


# ---------------------------------------------------------------------
# SUBJECT / CHAPTER BROWSE
# ---------------------------------------------------------------------
@login_required
def subject_list_view(request):
    subjects = Subject.objects.prefetch_related('chapters')
    return render(request, 'exams/subjects.html', {'subjects': subjects})


@login_required
def exam_list_view(request):
    exams = Exam.objects.filter(is_published=True)
    taken_exam_ids = set(
        ExamAttempt.objects.filter(student=request.user).values_list('exam_id', flat=True)
    )
    return render(request, 'exams/exam_list.html', {
        'exams': exams, 'taken_exam_ids': taken_exam_ids,
    })


# ---------------------------------------------------------------------
# EXAM TAKING FLOW
# ---------------------------------------------------------------------
@login_required
def exam_start_view(request, exam_id):
    """
    Creates (or resumes) an ExamAttempt then redirects into the
    one-question-per-page flow. A student can only have one attempt
    per exam unless an admin explicitly clears it.
    """
    exam = get_object_or_404(Exam, id=exam_id, is_published=True)

    existing = ExamAttempt.objects.filter(exam=exam, student=request.user).first()
    if existing:
        if existing.status == 'in_progress' and existing.is_active:
            return redirect('exams:take_exam', attempt_id=existing.id)
        if not exam.allow_reattempt:
            messages.error(request, "You have already attempted this exam. Re-attempts are not permitted.")
            return redirect('exams:exam_list')

    with transaction.atomic():
        # if reattempt is allowed, remove the old attempt and its data
        if existing and exam.allow_reattempt:
            existing.delete()

        pool = list(exam.question_pool())
        if exam.shuffle_questions:
            import random
            random.shuffle(pool)
        selected = pool[: exam.total_questions]

        if len(selected) < 1:
            messages.error(request, "This exam has no questions configured yet.")
            return redirect('exams:exam_list')

        attempt = ExamAttempt.objects.create(
            exam=exam,
            student=request.user,
            ends_at=timezone.now() + timezone.timedelta(minutes=exam.duration_minutes),
        )
        ExamQuestion.objects.bulk_create([
            ExamQuestion(attempt=attempt, question=q, order=i)
            for i, q in enumerate(selected)
        ])

    ActivityLog.objects.create(user=request.user, action='exam_start', detail=exam.title)
    return redirect('exams:take_exam', attempt_id=attempt.id)


@login_required
def take_exam_view(request, attempt_id):
    """
    Renders ONE question at a time. Navigation is strictly forward:
    current_question_index only ever increases, and an answer once
    saved (StudentAnswer row created) can never be changed -- both
    are enforced server-side here, not just hidden in the UI.
    """
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, student=request.user)

    if attempt.status != 'in_progress':
        return redirect('exams:result_detail', attempt_id=attempt.id)

    if not attempt.is_active:
        _finalize_attempt(attempt, status='auto_submitted')
        return redirect('exams:result_detail', attempt_id=attempt.id)

    total_questions = attempt.exam_questions.count()
    idx = attempt.current_question_index

    if idx >= total_questions:
        _finalize_attempt(attempt, status='submitted')
        return redirect('exams:result_detail', attempt_id=attempt.id)

    eq = attempt.exam_questions.select_related('question').prefetch_related('question__options').get(order=idx)
    question = eq.question

    context = {
        'attempt': attempt,
        'question': question,
        'options': question.options.all(),
        'question_number': idx + 1,
        'total_questions': total_questions,
        'time_remaining_seconds': attempt.time_remaining_seconds,
        'warning_thresholds': [600, 300, 60],  # 10min, 5min, 1min in seconds
    }
    return render(request, 'exams/take_exam.html', context)


@login_required
@require_POST
def submit_answer_view(request, attempt_id):
    """
    AJAX endpoint: saves the answer for the CURRENT question only,
    then advances current_question_index. Rejects any attempt to
    answer a question that isn't the current one (anti-replay /
    anti-back-navigation enforcement).
    """
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, student=request.user)
    if attempt.status != 'in_progress':
        return JsonResponse({'error': 'Exam is no longer active.'}, status=400)
    if not attempt.is_active:
        _finalize_attempt(attempt, status='auto_submitted')
        return JsonResponse({'redirect': reverse('exams:result_detail', args=[attempt.id])})

    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid payload'}, status=400)

    question_id = payload.get('question_id')
    option_id = payload.get('option_id')  # may be None if time runs out / skipped
    time_taken = int(payload.get('time_taken_seconds', 0))

    idx = attempt.current_question_index
    total_questions = attempt.exam_questions.count()
    if idx >= total_questions:
        return JsonResponse({'error': 'No more questions.'}, status=400)

    eq = attempt.exam_questions.get(order=idx)
    if eq.question_id != int(question_id):
        # Client is out of sync (e.g. tried to resubmit a previous question)
        return JsonResponse({'error': 'Question mismatch -- cannot revisit a prior question.'}, status=400)

    # Once an answer exists for this question, it can never be overwritten.
    if StudentAnswer.objects.filter(attempt=attempt, question_id=question_id).exists():
        return JsonResponse({'error': 'This question has already been answered.'}, status=400)

    selected_option = None
    is_correct = None
    marks_awarded = 0
    if option_id:
        selected_option = eq.question.options.filter(id=option_id).first()
        if selected_option:
            is_correct = selected_option.is_correct
            marks_awarded = eq.question.marks if is_correct else -eq.question.negative_marks

    StudentAnswer.objects.create(
        attempt=attempt,
        question=eq.question,
        selected_option=selected_option,
        is_correct=is_correct,
        marks_awarded=marks_awarded,
        time_taken_seconds=time_taken,
    )

    attempt.current_question_index += 1
    attempt.save(update_fields=['current_question_index'])

    finished = attempt.current_question_index >= total_questions
    if finished:
        _finalize_attempt(attempt, status='submitted')
        return JsonResponse({
            'finished': True,
            'redirect': reverse('exams:result_detail', args=[attempt.id]),
        })

    return JsonResponse({'finished': False, 'next_index': attempt.current_question_index})


@login_required
@require_POST
def report_violation_view(request, attempt_id):
    """
    Anti-cheat hook: JS calls this on tab-switch / fullscreen-exit /
    devtools-detection / paste events. After MAX_TAB_SWITCH_WARNINGS
    the exam is auto-submitted server-side.
    """
    from django.conf import settings as dj_settings

    attempt = get_object_or_404(ExamAttempt, id=attempt_id, student=request.user)
    if attempt.status != 'in_progress':
        return JsonResponse({'status': 'ignored'})

    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        payload = {}
    reason = payload.get('reason', 'unknown')

    attempt.violation_count += 1
    attempt.save(update_fields=['violation_count'])
    ActivityLog.objects.create(
        user=request.user, action='cheat_warning', detail=f"attempt={attempt.id} reason={reason}",
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    max_warnings = getattr(dj_settings, 'MAX_TAB_SWITCH_WARNINGS', 3)
    if attempt.violation_count >= max_warnings:
        _finalize_attempt(attempt, status='terminated')
        ActivityLog.objects.create(
            user=request.user, action='cheat_terminate', detail=f"attempt={attempt.id}",
        )
        return JsonResponse({
            'terminated': True,
            'redirect': reverse('exams:result_detail', args=[attempt.id]),
        })

    return JsonResponse({
        'terminated': False,
        'violation_count': attempt.violation_count,
        'warnings_remaining': max_warnings - attempt.violation_count,
    })


def _finalize_attempt(attempt, status):
    """Scores the attempt and writes the Result row. Idempotent."""
    if hasattr(attempt, 'result'):
        return attempt.result

    with transaction.atomic():
        attempt.status = status
        attempt.submitted_at = timezone.now()
        attempt.save(update_fields=['status', 'submitted_at'])

        answers = attempt.answers.all()
        total_questions = attempt.exam_questions.count()
        correct = answers.filter(is_correct=True).count()
        wrong = answers.filter(is_correct=False).count()
        skipped = total_questions - answers.count()
        total_marks = sum(a.marks_awarded for a in answers)
        percentage = (
            (sum(a.question.marks for a in answers if a.is_correct) / attempt.exam.total_marks * 100)
            if attempt.exam.total_marks else 0
        )

        result = Result.objects.create(
            attempt=attempt,
            student=attempt.student,
            exam=attempt.exam,
            total_questions=total_questions,
            correct_count=correct,
            wrong_count=wrong,
            skipped_count=skipped,
            total_marks_obtained=total_marks,
            percentage=round(percentage, 2),
        )

        # Recompute rank among all results for this exam
        ranked = Result.objects.filter(exam=attempt.exam).order_by('-total_marks_obtained')
        for i, r in enumerate(ranked, start=1):
            if r.rank != i:
                Result.objects.filter(id=r.id).update(rank=i)

        profile, _ = StudentProfile.objects.get_or_create(user=attempt.student)
        profile.recalculate()

    ActivityLog.objects.create(
        user=attempt.student, action='exam_submit',
        detail=f"{attempt.exam.title} - {result.percentage}%",
    )
    return result


@login_required
def result_detail_view(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, student=request.user)
    if not hasattr(attempt, 'result'):
        if attempt.status == 'in_progress':
            return redirect('exams:take_exam', attempt_id=attempt.id)
        _finalize_attempt(attempt, status=attempt.status)

    result = attempt.result
    breakdown = result.subject_wise_breakdown()
    return render(request, 'exams/result_detail.html', {
        'attempt': attempt, 'result': result, 'breakdown': breakdown,
    })


@login_required
def my_results_view(request):
    results = Result.objects.filter(student=request.user).select_related('exam')
    return render(request, 'exams/my_results.html', {'results': results})


# ---------------------------------------------------------------------
# LEADERBOARD
# ---------------------------------------------------------------------
@login_required
def leaderboard_view(request):
    period = request.GET.get('period', 'weekly')
    entries = Leaderboard.objects.filter(period=period).select_related('student')[:50]
    return render(request, 'exams/leaderboard.html', {'entries': entries, 'period': period})


# ---------------------------------------------------------------------
# BOOKMARKS
# ---------------------------------------------------------------------
@login_required
@require_POST
def toggle_bookmark_view(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    profile, _ = StudentProfile.objects.get_or_create(user=request.user)
    if profile.bookmarked_questions.filter(id=question.id).exists():
        profile.bookmarked_questions.remove(question)
        bookmarked = False
    else:
        profile.bookmarked_questions.add(question)
        bookmarked = True
    return JsonResponse({'bookmarked': bookmarked})
