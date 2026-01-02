from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone # [추가] 시간 계산용

# 1. 폴더 (카테고리)
class Category(models.Model):
    name = models.CharField(max_length=50)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='children')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    
    # 이 속성들은 DB 필드가 아니라 계산용으로 나중에 붙여질 것입니다.
    # total_q = 0
    # pct_progress = 0

    def __str__(self):
        return self.name

# 2. 단어장 (Wordbook) - 엑셀 파일 하나에 해당
class Wordbook(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='wordbooks')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

# 3. 문제 (Question)
class Question(models.Model):
    wordbook = models.ForeignKey(Wordbook, on_delete=models.CASCADE, related_name='questions')
    
    question_text = models.CharField(max_length=200)  # 단어
    answer_text = models.CharField(max_length=200)    # 뜻 (정답 텍스트)
    additional_info = models.TextField(blank=True)    # 추가 정보 (품사 등)
    
    option1 = models.CharField(max_length=200)
    option2 = models.CharField(max_length=200)
    option3 = models.CharField(max_length=200)
    option4 = models.CharField(max_length=200)
    
    answer = models.IntegerField()  # 정답 번호 (1~4)
    explanation = models.TextField(blank=True) # 해설

    def __str__(self):
        return self.question_text

# 4. 학습 기록 (StudyLog) - 유저별 정답/오답 기록
class StudyLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    streak = models.IntegerField(default=0)      # 연속 정답 횟수 (이제는 레벨 역할)
    wrong_count = models.IntegerField(default=0) # 틀린 횟수
    last_reviewed = models.DateTimeField(auto_now=True)
    
    # [NEW] 다음 복습 예정 시간 (이 시간이 지나야 문제로 출제됨)
    next_review_time = models.DateTimeField(default=timezone.now) 

    def __str__(self):
        return f"{self.user.username} - {self.question.question_text} (Lv.{self.streak})"
    
# 5. 시험 결과 (ExamResult) - 총점 기록
class ExamResult(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    score = models.IntegerField()
    total = models.IntegerField()
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.score}/{self.total} ({self.date})"

# 6. [NEW] 시험 상세 내역 (ExamDetail) - 어떤 문제를 어떻게 풀었는지 저장
class ExamDetail(models.Model):
    exam_result = models.ForeignKey(ExamResult, on_delete=models.CASCADE, related_name='details')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    user_answer = models.IntegerField()  # 유저가 고른 보기 번호
    is_correct = models.BooleanField()   # 정답 여부

    def __str__(self):
        return f"{self.exam_result} - {self.question.question_text}"