import pandas as pd
import random
import os
from datetime import timedelta
from collections import Counter

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.utils import timezone
from django.http import JsonResponse

from .models import Question, StudyLog, ExamResult, Category, Wordbook, ExamDetail, Bookmark
from .forms import CategoryForm, WordbookForm


# =========================================================
#  [Helper Functions] 보조 함수들
# =========================================================

def calculate_progress(items, user, is_wordbook=False):
    """ 진행률 계산기 """
    for item in items:
        if is_wordbook:
            qs = item.questions.all()
        else:
            qs = Question.objects.filter(wordbook__category=item)
            
        total = qs.count()
        item.total_q = total
        
        if total > 0:
            logs = StudyLog.objects.filter(user=user, question__in=qs)
            attempted = logs.values('question').distinct().count()
            item.pct_progress = int((attempted / total) * 100)
        else:
            item.pct_progress = 0

def get_next_review_delta(level):
    """ SRS(망각 곡선) 레벨별 다음 복습 시간 계산 """
    if level == 0: return timedelta(minutes=0)
    if level == 1: return timedelta(hours=1)
    if level == 2: return timedelta(hours=6)
    if level == 3: return timedelta(hours=24)
    if level == 4: return timedelta(days=3)
    if level == 5: return timedelta(days=7)
    if level == 6: return timedelta(days=14)
    return timedelta(days=30)


# =========================================================
#  1. Main Dashboard (메인 화면)
# =========================================================

def index(request):
    """ 앱 진입 화면: 대시보드 정보 계산 """
    if not request.user.is_authenticated:
        return redirect('common:login')
    
    user = request.user
    now = timezone.now()

    # 1. 마지막 학습 경과 시간
    last_log = StudyLog.objects.filter(user=user).order_by('-last_reviewed').first()
    time_msg = "아직 학습 기록이 없습니다. 😅"
    
    if last_log:
        diff = now - last_log.last_reviewed
        days, seconds = diff.days, diff.seconds
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60

        if days > 0:
            time_msg = f"마지막 학습 후 <strong>{days}일 {hours}시간</strong> 지났어요!"
        elif hours > 0:
            time_msg = f"마지막 학습 후 <strong>{hours}시간 {minutes}분</strong> 지났어요!"
        else:
            time_msg = f"방금 전(<strong>{minutes}분 전</strong>)에 학습하셨네요!"

    # 2. 복습 대기 중인 단어장 개수 (메인 화면 알림용)
    ready_wordbooks_count = StudyLog.objects.filter(
        user=user, 
        next_review_time__lte=now
    ).values('question__wordbook').distinct().count()

    context = {
        'time_msg': time_msg,
        'ready_count': ready_wordbooks_count
    }
    return render(request, 'quiz/index.html', context)


# =========================================================
#  2. Learning Mode (일반 학습 - 문제 풀기)
# =========================================================

@login_required(login_url='common:login')
def learning_home(request, category_id=None):
    """ 
    [수정됨] 폴더 및 단어장 리스트 보기 
    - 스마트 복습, 오답 노트 로직 제거됨 (순수 단어장 브라우징)
    """
    if category_id:
        current_category = get_object_or_404(Category, id=category_id, user=request.user)
        categories = current_category.children.all()
        wordbooks = current_category.wordbooks.all().order_by('order', 'created_at')
    else:
        current_category = None
        categories = Category.objects.filter(user=request.user, parent=None)
        wordbooks = [] 

    calculate_progress(categories, request.user, is_wordbook=False)
    calculate_progress(wordbooks, request.user, is_wordbook=True)
    
    total_questions = sum([wb.total_q for wb in wordbooks])

    return render(request, 'quiz/home.html', {
        'categories': categories,
        'wordbooks': wordbooks,
        'current_category': current_category,
        'question_count': total_questions
    })

@login_required(login_url='common:login')
def wordbook_detail(request, wordbook_id):
    """ 단어장 상세 보기 (단어 목록) """
    wordbook = get_object_or_404(Wordbook, id=wordbook_id, user=request.user)
    questions = wordbook.questions.all()
    question_data = []
    
    for q in questions:
        status = ""
        try:
            log = StudyLog.objects.get(user=request.user, question=q)
            status = "O" if log.streak > 0 else "X"
        except StudyLog.DoesNotExist: pass
        question_data.append({'q': q, 'status': status})
        
    return render(request, 'quiz/wordbook_detail.html', {'wordbook': wordbook, 'question_data': question_data})


@login_required(login_url='common:login')
def edit_wordbook(request, wordbook_id):
    wordbook = get_object_or_404(Wordbook, id=wordbook_id, user=request.user)
    
    if request.method == "POST":
        # 1. Update Title
        new_title = request.POST.get('wordbook_title', '').strip()
        if new_title:
            wordbook.title = new_title
            wordbook.save()
            
        existing_q_ids = list(wordbook.questions.values_list('id', flat=True))
        submitted_q_ids = set()
        
        idx = 0
        while f'q_text_{idx}' in request.POST:
            q_id_str = request.POST.get(f'question_id_{idx}', '')
            q_text = request.POST.get(f'q_text_{idx}', '')
            opt1 = request.POST.get(f'opt1_{idx}', '')
            opt2 = request.POST.get(f'opt2_{idx}', '')
            opt3 = request.POST.get(f'opt3_{idx}', '')
            opt4 = request.POST.get(f'opt4_{idx}', '')
            opt5 = request.POST.get(f'opt5_{idx}', '')
            ans = request.POST.get(f'answer_{idx}', 1)
            exp = request.POST.get(f'explanation_{idx}', '')
            
            img = request.FILES.get(f'image_{idx}')
            
            if q_id_str:
                # Update existing
                q_id = int(q_id_str)
                submitted_q_ids.add(q_id)
                q = Question.objects.get(id=q_id)
                q.question_text = q_text
                q.option1 = opt1
                q.option2 = opt2
                q.option3 = opt3
                q.option4 = opt4
                q.option5 = opt5
                q.answer = int(ans)
                q.explanation = exp
                if img:
                    q.image = img
                q.save()
            else:
                # Create new
                Question.objects.create(
                    wordbook=wordbook,
                    image=img,
                    question_text=q_text,
                    option1=opt1,
                    option2=opt2,
                    option3=opt3,
                    option4=opt4,
                    option5=opt5,
                    answer=int(ans),
                    explanation=exp
                )
            
            idx += 1
            
        # Delete questions that were removed in UI
        for q_id in existing_q_ids:
            if q_id not in submitted_q_ids:
                Question.objects.filter(id=q_id).delete()
                
        return redirect('quiz:category_view', category_id=wordbook.category.id)
        
    questions = wordbook.questions.all()
    return render(request, 'quiz/edit_wordbook.html', {'wordbook': wordbook, 'questions': questions})


# =========================================================
#  3. Smart Review (스마트 복습 - SRS)
# =========================================================

@login_required(login_url='common:login')
def smart_review(request):
    """ 
    망각 곡선 이론에 따른 복습
    [수정됨] 주관식/객관식 선택 가능하도록 변경
    """
    
    # [POST] 복습 시작
    if request.method == 'POST':
        selected_ids = request.POST.getlist('selected_items')
        exam_type = request.POST.get('exam_type', 'obj') # 버튼 값 (obj/sub)

        target_wordbook_ids = set()

        for item in selected_ids:
            type_, id_ = item.split('_')
            id_ = int(id_)
            
            if type_ == 'wb':
                target_wordbook_ids.add(id_)
            elif type_ == 'cat':
                def get_child_wordbooks(cat_id):
                    cat = Category.objects.get(id=cat_id)
                    wbs = set(cat.wordbooks.values_list('id', flat=True))
                    for child in cat.children.all():
                        wbs.update(get_child_wordbooks(child.id))
                    return wbs
                target_wordbook_ids.update(get_child_wordbooks(id_))

        filters = Q(wordbook__id__in=target_wordbook_ids)
        filters &= Q(studylog__user=request.user)
        filters &= Q(studylog__next_review_time__lte=timezone.now())
        
        questions = list(Question.objects.filter(filters).distinct())
        
        if not questions:
            return render(request, 'quiz/no_questions.html', {'mode': 'review'})

        random.shuffle(questions)

        # [분기] 주관식 vs 객관식
        if exam_type == 'sub':
            return render(request, 'quiz/exam_subjective.html', {
                'category': "⏰ 스마트 SRS 복습 (주관식)", 
                'questions': questions,
                'total_count': len(questions)
            })
        else:
            return render(request, 'quiz/exam.html', {
                'category': "⏰ 스마트 SRS 복습", 
                'questions': questions
            })

    # [GET] 화면 진입
    categories = Category.objects.filter(user=request.user, parent=None)
    
    due_logs = StudyLog.objects.filter(
        user=request.user, 
        next_review_time__lte=timezone.now()
    ).values_list('question__wordbook_id', flat=True)
    
    review_counts = Counter(due_logs)

    def annotate_tree(cats):
        for cat in cats:
            cat_total = 0
            my_wordbooks = list(cat.wordbooks.all())
            
            for wb in my_wordbooks:
                count = review_counts.get(wb.id, 0)
                wb.review_count = count
                cat_total += count
            
            cat.wordbook_list = my_wordbooks 
            children = cat.children.all()
            annotate_tree(children)
            for child in children:
                cat_total += getattr(child, 'review_count', 0)
            cat.review_count = cat_total
            
    annotate_tree(categories)
    return render(request, 'quiz/smart_review.html', {'categories': categories})


# =========================================================
#  4. Review Center (오답 정리 센터 & API)
# =========================================================

@login_required(login_url='common:login')
def get_review_counts(request):
    """ [NEW] 실시간 개수 계산 API (AJAX 요청용) """
    try:
        time_limit = int(request.GET.get('time_limit', 0))
        goal_streak = int(request.GET.get('goal_streak', 1))
    except ValueError:
        time_limit = 0
        goal_streak = 1
        
    filters = Q(user=request.user)
    filters &= Q(streak__lt=goal_streak)
    
    if time_limit > 0:
        limit_time = timezone.now() - timedelta(hours=time_limit)
        filters &= Q(last_reviewed__gte=limit_time)
        
    counts = StudyLog.objects.filter(filters).values('question__wordbook_id').annotate(total=Count('id'))
    data = {item['question__wordbook_id']: item['total'] for item in counts}
    
    return JsonResponse(data)


@login_required(login_url='common:login')
def review_home(request):
    """ 오답 정리 메인 (커스텀 필터링 + 주관식 추가) """
    
    # [POST] 복습 시작
    if request.method == 'POST':
        selected_ids = request.POST.getlist('selected_items')
        exam_type = request.POST.get('exam_type', 'obj') # 버튼 값

        try:
            time_limit = int(request.POST.get('time_limit', 0)) 
            goal_streak = int(request.POST.get('goal_streak', 1))
        except ValueError:
            time_limit = 0
            goal_streak = 1

        target_wordbook_ids = set()
        for item in selected_ids:
            type_, id_ = item.split('_')
            id_ = int(id_)
            if type_ == 'wb':
                target_wordbook_ids.add(id_)
            elif type_ == 'cat':
                def get_child_wordbooks(cat_id):
                    cat = Category.objects.get(id=cat_id)
                    wbs = set(cat.wordbooks.values_list('id', flat=True))
                    for child in cat.children.all():
                        wbs.update(get_child_wordbooks(child.id))
                    return wbs
                target_wordbook_ids.update(get_child_wordbooks(id_))

        filters = Q(question__wordbook__id__in=target_wordbook_ids)
        filters &= Q(user=request.user)
        filters &= Q(streak__lt=goal_streak)

        if time_limit > 0:
            limit_time = timezone.now() - timedelta(hours=time_limit)
            filters &= Q(last_reviewed__gte=limit_time)

        logs = StudyLog.objects.filter(filters)
        
        if not logs.exists():
            return render(request, 'quiz/no_questions.html', {'mode': 'custom'})

        questions = [log.question for log in logs]
        random.shuffle(questions)
        
        time_text = "전체 기간" if time_limit == 0 else f"최근 {time_limit}시간"
        title = f"⚡ {time_text} 오답 (목표 Lv.{goal_streak})"

        # [분기] 주관식 vs 객관식
        if exam_type == 'sub':
            return render(request, 'quiz/exam_subjective.html', {
                'category': title + " [주관식]", 
                'questions': questions,
                'total_count': len(questions)
            })
        else:
            return render(request, 'quiz/exam.html', {
                'category': title, 
                'questions': questions
            })

    # [GET] 화면 진입
    categories = Category.objects.filter(user=request.user, parent=None)

    weak_logs = StudyLog.objects.filter(user=request.user, streak__lt=1).values_list('question__wordbook_id', flat=True)
    weak_counts = Counter(weak_logs)

    def annotate_review_tree(cats):
        for cat in cats:
            cat_total = 0
            my_wordbooks = list(cat.wordbooks.annotate(q_count=Count('questions')))
            
            for wb in my_wordbooks:
                wb.has_questions = (wb.q_count > 0)
                count = weak_counts.get(wb.id, 0)
                wb.hint_count = count
                cat_total += count
            
            cat.wordbook_list = my_wordbooks
            children = cat.children.all()
            annotate_review_tree(children)
            for child in children:
                cat_total += getattr(child, 'hint_count', 0)
            cat.hint_count = cat_total

    annotate_review_tree(categories)
    return render(request, 'quiz/review_home.html', {'categories': categories})


@login_required(login_url='common:login')
def exam_review(request, wordbook_id=None):
    """ (구버전 호환용) 빠른 오답 노트 실행 """
    mode = request.GET.get('mode', 'weak')
    filters = Q(user=request.user)
    
    title_prefix = f"⚡ {get_object_or_404(Wordbook, id=wordbook_id).title}" if wordbook_id else "⚡ 통합"
    if wordbook_id: filters &= Q(question__wordbook_id=wordbook_id)

    if mode == 'all':
        filters &= Q(wrong_count__gt=0)
        category_title = f"{title_prefix} (전체 복습)"
    else:
        filters &= Q(streak__lt=3)
        category_title = f"{title_prefix} (집중 공략)"

    logs = StudyLog.objects.filter(filters)
    if not logs.exists(): return redirect('quiz:review_home')

    questions = [log.question for log in logs]
    random.shuffle(questions) # 무조건 랜덤 섞기

    return render(request, 'quiz/exam.html', {'category': category_title, 'questions': questions})


# =========================================================
#  5. Exam Execution (시험 실행 - 일반/주관식)
# =========================================================

@login_required(login_url='common:login')
def exam_wordbook(request, wordbook_id):
    """ 단어장 전체 시험 (객관식) """
    wordbook = get_object_or_404(Wordbook, id=wordbook_id, user=request.user)
    questions = list(wordbook.questions.all())
    if not questions: return redirect('quiz:edit_wordbook', wordbook_id=wordbook.id)
    return render(request, 'quiz/exam.html', {'category': wordbook.title, 'questions': questions})

@login_required(login_url='common:login')
def exam_multi(request):
    """ 다중 단어장 시험 (객관식) """
    if request.method == 'POST':
        wordbook_ids = request.POST.getlist('wordbook_ids')
        limit = int(request.POST.get('limit', 10))
        order_mode = request.POST.get('order_mode', 'seq')
        if not wordbook_ids: return redirect('quiz:learning_home')
        
        questions = list(Question.objects.filter(wordbook__id__in=wordbook_ids).order_by('id'))
        if not questions: return redirect('quiz:learning_home')
        
        final_count = min(len(questions), limit)
        
        if order_mode == 'rand':
            selected_questions = random.sample(questions, final_count)
            random.shuffle(selected_questions)
        else:
            selected_questions = questions[:final_count]

        first_wb = Wordbook.objects.get(id=wordbook_ids[0])
        title = f"{first_wb.title} 외 {len(wordbook_ids)-1}권" if len(wordbook_ids) > 1 else first_wb.title
        return render(request, 'quiz/exam.html', {'category': title, 'questions': selected_questions})
    return redirect('quiz:learning_home')

@login_required(login_url='common:login')
def exam_by_category(request, category_id):
    """ 폴더별 통합 시험 (객관식) """
    base_category = get_object_or_404(Category, id=category_id, user=request.user)
    def get_all_subcategories(cat):
        subcats = [cat]
        for child in cat.children.all(): subcats.extend(get_all_subcategories(child))
        return subcats
    all_categories = get_all_subcategories(base_category)
    questions = list(Question.objects.filter(wordbook__category__in=all_categories))
    if not questions: return redirect('quiz:learning_home')
    
    limit = 50 
    selected_questions = random.sample(questions, min(len(questions), limit))
    return render(request, 'quiz/exam.html', {'category': f"{base_category.name} (통합)", 'questions': selected_questions})


@login_required(login_url='common:login')
def exam_bookmark_folder(request, folder_id):
    """ 북마크 폴더 문제 풀기 (객관식) """
    folder = get_object_or_404(BookmarkFolder, id=folder_id, user=request.user)
    # Fetch questions linked to this folder
    bookmarks = Bookmark.objects.filter(folder=folder).select_related('question')
    questions = [bm.question for bm in bookmarks]
    
    if not questions:
        return redirect('quiz:bookmark_home')
        
    random.shuffle(questions)
    return render(request, 'quiz/exam.html', {'category': f"🔖 {folder.name}", 'questions': questions})

# =========================================================
#  6. Result Handling (결과 처리 & 저장)
# =========================================================

@login_required(login_url='common:login')
def result(request):
    """ 시험 결과 처리, DB 저장, SRS 시간 갱신 """
    if request.method == 'POST':
        score = 0
        total = 0
        result_details = []
        exam_data_list = []

        all_q_ids_str = request.POST.get('all_question_ids', '')
        if all_q_ids_str:
            all_q_ids = [int(q_id) for q_id in all_q_ids_str.split(',') if q_id.strip()]
        else:
            all_q_ids = []
            
        for q_id in all_q_ids:
            question = get_object_or_404(Question, id=q_id)
            total += 1
            
            # 폼에서 넘어온 유저 답변 (없으면 0 처리)
            user_ans_str = request.POST.get(f'question_{q_id}')
            user_ans = int(user_ans_str) if user_ans_str else 0
            
            is_correct = (question.answer == user_ans)
            if is_correct: score += 1
            
            result_details.append({'question': question, 'user_ans': user_ans, 'is_correct': is_correct})
            exam_data_list.append({'question': question, 'user_ans': user_ans, 'is_correct': is_correct})
            
            # [SRS Update]
            log, created = StudyLog.objects.get_or_create(user=request.user, question=question)
            if is_correct: log.streak += 1
            else: 
                log.streak = 0
                log.wrong_count += 1
            
            wait_time = get_next_review_delta(log.streak)
            log.next_review_time = timezone.now() + wait_time
            log.save()

        # [History Save]
        if total > 0:
            exam_title = request.POST.get('exam_title', '시험 기록')
            exam_result = ExamResult.objects.create(user=request.user, title=exam_title, score=score, total=total)
            for data in exam_data_list:
                ExamDetail.objects.create(
                    exam_result=exam_result, 
                    question=data['question'], 
                    user_answer=str(data['user_ans']) if data['user_ans'] else "미응답", 
                    is_correct=data['is_correct']
                )

        return render(request, 'quiz/result.html', {'score': score, 'total': total, 'result_details': result_details})
    
    return redirect('quiz:learning_home')


# =========================================================
#  7. History (기록 보기)
# =========================================================

@login_required(login_url='common:login')
def history_home(request):
    exams = ExamResult.objects.filter(user=request.user).order_by('-date')
    return render(request, 'quiz/history_home.html', {'exams': exams})

@login_required(login_url='common:login')
def history_detail(request, exam_id):
    exam = get_object_or_404(ExamResult, id=exam_id, user=request.user)
    details = exam.details.select_related('question').all() 
    return render(request, 'quiz/history_detail.html', {'exam': exam, 'details': details})


# =========================================================
#  8. CRUD Operations (생성/삭제)
# =========================================================

@login_required(login_url='common:login')
def create_category(request, parent_id=None):
    parent_category = None
    if parent_id:
        parent_category = get_object_or_404(Category, id=parent_id, user=request.user)
    
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            category = form.save(commit=False)
            category.user = request.user
            if parent_category: category.parent = parent_category
            category.save()
            return redirect('quiz:category_view', category_id=parent_category.id) if parent_category else redirect('quiz:learning_home')
    else:
        form = CategoryForm()
    return render(request, 'quiz/create_category.html', {'form': form, 'parent': parent_category})

@login_required(login_url='common:login')
def delete_category(request, category_id):
    category = get_object_or_404(Category, id=category_id, user=request.user)
    parent_id = category.parent.id if category.parent else None
    category.delete()
    return redirect('quiz:category_view', category_id=parent_id) if parent_id else redirect('quiz:learning_home')

@login_required(login_url='common:login')
def create_wordbook(request, category_id):
    category = get_object_or_404(Category, id=category_id, user=request.user)
    if request.method == 'POST':
        form = WordbookForm(request.POST, request.FILES)
        if form.is_valid():
            file = request.FILES['file']
            title = form.cleaned_data['title'] or os.path.splitext(file.name)[0]
            
            wordbook = Wordbook.objects.create(category=category, user=request.user, title=title)
            try:
                if file.name.endswith('.csv'): df = pd.read_csv(file)
                else: df = pd.read_excel(file)
                
                df.columns = df.columns.str.strip()
                if not {'단어', '뜻'}.issubset(df.columns):
                    wordbook.delete()
                    return redirect('quiz:category_view', category_id=category.id)

                all_meanings = df['뜻'].dropna().unique().tolist()
                for _, row in df.iterrows():
                    word, meaning = row['단어'], row['뜻']
                    add_info = row.get('추가 사항', "") if not pd.isna(row.get('추가 사항', "")) else ""
                    
                    wrong_candidates = [m for m in all_meanings if m != meaning]
                    wrong_samples = (wrong_candidates * 5)[:3] if len(wrong_candidates) < 3 else random.sample(wrong_candidates, 3)
                    
                    options = [meaning] + wrong_samples
                    random.shuffle(options)
                    
                    Question.objects.create(
                        wordbook=wordbook, question_text=word, answer_text=meaning, additional_info=add_info,
                        option1=options[0], option2=options[1], option3=options[2], option4=options[3],
                        answer=options.index(meaning) + 1, explanation=f"뜻: {meaning}"
                    )
                return redirect('quiz:category_view', category_id=category.id)
            except Exception as e:
                print(f"Error: {e}")
                wordbook.delete()
    form = WordbookForm()
    return render(request, 'quiz/upload_to_category.html', {'form': form, 'category': category})

@login_required(login_url='common:login')
def delete_wordbooks(request):
    if request.method == 'POST':
        ids = request.POST.getlist('wordbook_ids')
        if ids: Wordbook.objects.filter(id__in=ids, user=request.user).delete()
    return redirect(request.META.get('HTTP_REFERER', 'quiz:learning_home'))

@login_required(login_url='common:login')
def delete_wordbook(request, wordbook_id):
    wb = get_object_or_404(Wordbook, id=wordbook_id, user=request.user)
    cat_id = wb.category.id
    wb.delete()
    return redirect('quiz:category_view', category_id=cat_id)

# =========================================================
#  9. 단어 개별 관리 (수정/추가/삭제)
# =========================================================

@login_required(login_url='common:login')
def add_question(request, wordbook_id):
    """ 단어장에 단어 1개 수동 추가 """
    wordbook = get_object_or_404(Wordbook, id=wordbook_id, user=request.user)
    
    if request.method == 'POST':
        word = request.POST.get('word')
        meaning = request.POST.get('meaning')
        add_info = request.POST.get('desc', '')
        
        other_meanings = list(Question.objects.filter(wordbook=wordbook).exclude(answer_text=meaning).values_list('answer_text', flat=True))
        while len(other_meanings) < 3:
            other_meanings.append("오답(데이터 부족)")
            
        wrong_samples = random.sample(other_meanings, 3)
        options = [meaning] + wrong_samples
        random.shuffle(options)
        answer_idx = options.index(meaning) + 1
        
        Question.objects.create(
            wordbook=wordbook,
            question_text=word,
            answer_text=meaning,
            additional_info=add_info,
            option1=options[0], option2=options[1], option3=options[2], option4=options[3],
            answer=answer_idx, explanation=f"뜻: {meaning}"
        )
        
    return redirect('quiz:wordbook_detail', wordbook_id=wordbook.id)


@login_required(login_url='common:login')
def edit_question(request, question_id):
    """ 단어 수정 """
    question = get_object_or_404(Question, id=question_id)
    if question.wordbook.user != request.user:
        return redirect('quiz:learning_home')

    if request.method == 'POST':
        question.question_text = request.POST.get('word')
        question.answer_text = request.POST.get('meaning')
        question.additional_info = request.POST.get('desc', '')
        
        if question.answer == 1: question.option1 = question.answer_text
        elif question.answer == 2: question.option2 = question.answer_text
        elif question.answer == 3: question.option3 = question.answer_text
        elif question.answer == 4: question.option4 = question.answer_text
        
        question.explanation = f"뜻: {question.answer_text}"
        question.save()
        
    return redirect('quiz:wordbook_detail', wordbook_id=question.wordbook.id)


@login_required(login_url='common:login')
def delete_question(request, question_id):
    """ 단어 삭제 """
    question = get_object_or_404(Question, id=question_id)
    if question.wordbook.user != request.user:
        return redirect('quiz:learning_home')
        
    wb_id = question.wordbook.id
    question.delete()
    return redirect('quiz:wordbook_detail', wordbook_id=wb_id)

# =========================================================
#  [NEW] Bulk Upload (이미지 다중 업로드)
# =========================================================

@login_required(login_url='common:login')
def bulk_upload_questions(request, category_id):
    category = get_object_or_404(Category, id=category_id, user=request.user)
    
    if request.method == 'POST':
        title = request.POST.get('title', '새 시험지')
        wordbook = Wordbook.objects.create(category=category, user=request.user, title=title)
        
        print("POST KEYS:", request.POST.keys())
        idx = 0
        while f'q_text_{idx}' in request.POST:
            q_text = request.POST.get(f'q_text_{idx}', '')
            opt1 = request.POST.get(f'opt1_{idx}', '')
            opt2 = request.POST.get(f'opt2_{idx}', '')
            opt3 = request.POST.get(f'opt3_{idx}', '')
            opt4 = request.POST.get(f'opt4_{idx}', '')
            opt5 = request.POST.get(f'opt5_{idx}', '')
            ans = request.POST.get(f'answer_{idx}', 1)
            exp = request.POST.get(f'explanation_{idx}', '')
            
            img = request.FILES.get(f'image_{idx}')
            
            Question.objects.create(
                wordbook=wordbook,
                image=img,
                question_text=q_text,
                option1=opt1,
                option2=opt2,
                option3=opt3,
                option4=opt4,
                option5=opt5,
                answer=int(ans),
                explanation=exp
            )
            idx += 1
            
        return redirect('quiz:category_view', category_id=category.id)
        
    return render(request, 'quiz/bulk_upload.html', {'category': category})

# =========================================================
#  [NEW] Bookmark & BookmarkFolder (AJAX API)
# =========================================================
import json
from django.http import JsonResponse
from .models import Bookmark, BookmarkFolder

@login_required(login_url='common:login')
def get_bookmark_folders(request):
    if request.method == 'GET':
        q_id = request.GET.get('question_id')
        folders = BookmarkFolder.objects.filter(user=request.user).order_by('-created_at')
        
        folder_list = [{'id': f.id, 'name': f.name} for f in folders]
        
        active_folder_ids = []
        if q_id:
            active_folder_ids = list(Bookmark.objects.filter(
                user=request.user, question_id=q_id
            ).values_list('folder_id', flat=True))
            
        return JsonResponse({'folders': folder_list, 'active_folder_ids': active_folder_ids})
    return JsonResponse({'status': 'invalid method'}, status=405)

@login_required(login_url='common:login')
def create_bookmark_folder(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            if not name:
                return JsonResponse({'status': 'error', 'message': '폴더 이름을 입력하세요.'}, status=400)
            
            folder = BookmarkFolder.objects.create(user=request.user, name=name)
            return JsonResponse({'status': 'success', 'folder': {'id': folder.id, 'name': folder.name}})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)

@login_required(login_url='common:login')
def toggle_bookmark(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            q_id = data.get('question_id')
            folder_id = data.get('folder_id')
            action = data.get('action') # 'add' or 'remove'
            
            question = Question.objects.get(id=q_id)
            folder = BookmarkFolder.objects.get(id=folder_id, user=request.user)
            
            if action == 'add':
                Bookmark.objects.get_or_create(user=request.user, question=question, folder=folder)
                return JsonResponse({'status': 'added'})
            elif action == 'remove':
                Bookmark.objects.filter(user=request.user, question=question, folder=folder).delete()
                return JsonResponse({'status': 'removed'})
            
            
            return JsonResponse({'status': 'invalid action'}, status=400)
            
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'invalid method'}, status=405)

@login_required(login_url='common:login')
def bookmark_home(request):
    from django.db.models import Count
    # annotate question count per folder
    folders = BookmarkFolder.objects.filter(user=request.user).annotate(
        q_count=Count('bookmarks')
    ).order_by('-updated_at')
    
    return render(request, 'quiz/bookmark_home.html', {'folders': folders})

@login_required(login_url='common:login')
def delete_exams(request):
    """ 선택한 학습 기록 여러 개 삭제 """
    if request.method == 'POST':
        exam_ids = request.POST.getlist('exam_ids')
        if exam_ids:
            ExamResult.objects.filter(id__in=exam_ids, user=request.user).delete()
    return redirect('quiz:history_home')

@login_required(login_url='common:login')
def parse_excel_api(request):
    """ 엑셀 파일을 받아서 문제 JSON 배열로 반환 """
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        try:
            import pandas as pd
            if file.name.endswith('.csv'):
                df = pd.read_csv(file)
            else:
                df = pd.read_excel(file)
                
            df.columns = df.columns.str.strip()
            
            questions = []
            for _, row in df.iterrows():
                # NaN 값을 빈 문자열로 처리
                q_text = str(row.get('문제', '')).strip() if pd.notna(row.get('문제')) else ''
                opt1 = str(row.get('선택지1', '')).strip() if pd.notna(row.get('선택지1')) else ''
                opt2 = str(row.get('선택지2', '')).strip() if pd.notna(row.get('선택지2')) else ''
                opt3 = str(row.get('선택지3', '')).strip() if pd.notna(row.get('선택지3')) else ''
                opt4 = str(row.get('선택지4', '')).strip() if pd.notna(row.get('선택지4')) else ''
                opt5 = str(row.get('선택지5', '')).strip() if pd.notna(row.get('선택지5')) else ''
                
                ans_raw = row.get('정답')
                ans = str(ans_raw).strip() if pd.notna(ans_raw) and str(ans_raw).strip() != '' else ''
                
                exp = str(row.get('해설', '')).strip() if pd.notna(row.get('해설')) else ''
                
                ans_val = ''
                if ans:
                    try:
                        ans_val = int(float(ans))
                    except ValueError:
                        ans_val = 1
                
                questions.append({
                    'q_text': q_text,
                    'opt1': opt1,
                    'opt2': opt2,
                    'opt3': opt3,
                    'opt4': opt4,
                    'opt5': opt5,
                    'ans': ans_val,
                    'exp': exp
                })
            
            return JsonResponse({'status': 'success', 'questions': questions})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    
    return JsonResponse({'status': 'invalid method or missing file'}, status=400)
import json
from django.views.decorators.http import require_POST
from django.http import JsonResponse

# =========================================================
#  12. ������ ���� ���� �� ���� �̵� (Drag & Drop / Bulk Move)
# =========================================================

@login_required(login_url='common:login')
@require_POST
def reorder_wordbooks(request):
    try:
        data = json.loads(request.body)
        order_list = data.get('order_list', [])
        
        for index, wb_id in enumerate(order_list):
            try:
                wb = Wordbook.objects.get(id=wb_id, user=request.user)
                wb.order = index
                wb.save(update_fields=['order'])
            except Wordbook.DoesNotExist:
                pass
                
        return JsonResponse({'status': 'success'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})

@login_required(login_url='common:login')
@require_POST
def bulk_move_wordbooks(request):
    try:
        data = json.loads(request.body)
        wordbook_ids = data.get('wordbook_ids', [])
        target_category_id = data.get('target_category_id')
        
        if not wordbook_ids:
            return JsonResponse({'status': 'error', 'message': '���õ� �������� �����ϴ�.'})
            
        target_category = None
        if target_category_id and target_category_id != 'main':
            target_category = get_object_or_404(Category, id=target_category_id, user=request.user)
            
        wordbooks = Wordbook.objects.filter(id__in=wordbook_ids, user=request.user)
        for wb in wordbooks:
            wb.category = target_category
            wb.save(update_fields=['category'])
            
        return JsonResponse({'status': 'success'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})
#
