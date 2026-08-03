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
    order = models.IntegerField(default=0)

    def __str__(self):
        return self.title

# 3. 문제 (Question)
class Question(models.Model):
    wordbook = models.ForeignKey(Wordbook, on_delete=models.CASCADE, related_name='questions')
    
    # [NEW] 이미지 문제 지원
    image = models.ImageField(upload_to='questions/', blank=True, null=True)
    explanation_image = models.ImageField(upload_to='explanations/', blank=True, null=True)
    
    question_text = models.CharField(max_length=200, blank=True)  # 단어/질문 (이미지가 있으면 비워도 됨)
    answer_text = models.CharField(max_length=200, blank=True)    # 뜻 (정답 텍스트)
    additional_info = models.TextField(blank=True)    # 추가 정보 (품사 등)
    
    option1 = models.CharField(max_length=200, blank=True)
    option2 = models.CharField(max_length=200, blank=True)
    option3 = models.CharField(max_length=200, blank=True)
    option4 = models.CharField(max_length=200, blank=True)
    option5 = models.CharField(max_length=200, blank=True) # [NEW] 5지선다 지원
    
    answer = models.IntegerField(default=1)  # 정답 번호 (1~5)
    explanation = models.TextField(blank=True) # 해설

    def __str__(self):
        return self.question_text if self.question_text else f"이미지 문제 {self.id}"

# [NEW] BookmarkFolder 모델
class BookmarkFolder(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bookmark_folders')
    name = models.CharField(max_length=50)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.name}"

# [NEW] Bookmark 모델 (문제 분류/저장용)
class Bookmark(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bookmarks')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='bookmarked_by')
    folder = models.ForeignKey(BookmarkFolder, on_delete=models.CASCADE, related_name='bookmarks', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'question', 'folder')

    def __str__(self):
        return f"{self.user.username} - {self.folder.name if self.folder else 'None'} - {self.question.id}"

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
    title = models.CharField(max_length=200, default="시험 기록")
    score = models.IntegerField()
    total = models.IntegerField()
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.score}/{self.total} ({self.date})"

# 6. [NEW] 시험 상세 내역 (ExamDetail) - 어떤 문제를 어떻게 풀었는지 저장
class ExamDetail(models.Model):
    exam_result = models.ForeignKey(ExamResult, on_delete=models.CASCADE, related_name='details')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    user_answer = models.CharField(max_length=255)
    is_correct = models.BooleanField()   # 정답 여부

    def __str__(self):
        return f"{self.exam_result} - {self.question.question_text}"