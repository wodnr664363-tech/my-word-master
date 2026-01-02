from django.contrib import admin
from .models import Category, Wordbook, Question, StudyLog, ExamResult

# 1. 폴더 관리
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'parent', 'user']
    list_filter = ['user']

# 2. [NEW] 단어장 관리 (새로 추가)
@admin.register(Wordbook)
class WordbookAdmin(admin.ModelAdmin):
    list_display = ['id', 'title', 'category', 'user', 'created_at']
    list_filter = ['category', 'user']
    search_fields = ['title']

# 3. 문제 관리 (수정됨)
@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    # category -> wordbook으로 변경
    list_display = ['id', 'question_text', 'wordbook', 'answer']
    # 필터도 category -> wordbook으로 변경
    list_filter = ['wordbook']
    search_fields = ['question_text', 'answer_text']

# 4. 학습 기록 (수정됨)
@admin.register(StudyLog)
class StudyLogAdmin(admin.ModelAdmin):
    # next_review 필드는 삭제했으므로 여기서도 뺍니다.
    list_display = ['user', 'question', 'streak', 'wrong_count', 'last_reviewed']
    list_filter = ['user']

# 5. 시험 결과
@admin.register(ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    list_display = ['user', 'score', 'total', 'date']