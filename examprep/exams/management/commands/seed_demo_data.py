"""
exams/management/commands/seed_demo_data.py

Usage:
    python manage.py seed_demo_data

Creates a handful of subjects, chapters, sample MCQs, and one
published exam so you can log in and try the full exam flow
immediately after migrating.
"""
from django.core.management.base import BaseCommand
from exams.models import Subject, Chapter, Question, Option, Exam


class Command(BaseCommand):
    help = "Seed demo subjects, chapters, questions and one exam."

    def handle(self, *args, **options):
        data = {
            'Physics': {
                'chapters': ['Mechanics', 'Heat and Thermodynamics', 'Electricity'],
            },
            'Chemistry': {
                'chapters': ['Organic Chemistry', 'Chemical Bonding'],
            },
            'Mathematics': {
                'chapters': ['Algebra', 'Trigonometry'],
            },
            'Biology': {
                'chapters': ['Cell Biology', 'Genetics'],
            },
        }

        sample_questions = [
            ("What is the SI unit of force?", ['Newton', 'Joule', 'Pascal', 'Watt'], 'A'),
            ("Which gas is most abundant in Earth's atmosphere?", ['Oxygen', 'Nitrogen', 'Carbon Dioxide', 'Argon'], 'B'),
            ("What is the value of sin(90 degrees)?", ['0', '1', '0.5', 'Undefined'], 'B'),
            ("DNA stands for?", ['Deoxyribonucleic Acid', 'Diribonucleic Acid', 'Dioxinucleic Acid', 'None'], 'A'),
        ]

        for subj_name, info in data.items():
            subject, created = Subject.objects.get_or_create(
                name=subj_name, defaults={'slug': subj_name.lower()}
            )
            if created:
                self.stdout.write(f"Created subject: {subj_name}")
            chapters = []
            for ch_name in info['chapters']:
                chapter, _ = Chapter.objects.get_or_create(subject=subject, name=ch_name)
                chapters.append(chapter)

            for i, (text, options, correct) in enumerate(sample_questions):
                q_text = f"[{subj_name}] {text}"
                if Question.objects.filter(text=q_text).exists():
                    continue
                question = Question.objects.create(
                    subject=subject,
                    chapter=chapters[i % len(chapters)],
                    text=q_text,
                    marks=1,
                    difficulty='medium',
                )
                for label, opt_text in zip(['A', 'B', 'C', 'D'], options):
                    Option.objects.create(
                        question=question, label=label, text=opt_text,
                        is_correct=(label == correct),
                    )

        exam, created = Exam.objects.get_or_create(
            title="General Science Mixed Practice Set 1",
            defaults={
                'description': 'A short mixed practice exam covering all subjects.',
                'is_mixed_entrance': True,
                'total_questions': 10,
                'duration_minutes': 15,
                'total_marks': 10,
                'is_published': True,
            },
        )
        self.stdout.write(self.style.SUCCESS(
            "Demo data ready. Log in as a student and try: " + exam.title
        ))
