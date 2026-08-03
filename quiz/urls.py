from django.urls import path
from . import views

app_name = 'quiz'

urlpatterns = [
    # 1. 메인 대시보드
    path('', views.index, name='index'),

    # 2. 단어 암기 (학습 홈)
    path('learning/', views.learning_home, name='learning_home'),
    path('learning/category/<int:category_id>/', views.learning_home, name='category_view'),

    # 3. 오답 정리 (Review)
    path('review/', views.review_home, name='review_home'),

    # [수정됨] 오답 노트 시험 보기 (2가지 경우)
    # (1) 전체 오답 섞어서 풀기
    path('exam/review/', views.exam_review, name='exam_review'),
    # (2) [NEW] 특정 단어장의 오답만 골라서 풀기
    path('exam/review/<int:wordbook_id>/', views.exam_review, name='exam_review_wordbook'),

    # 4. 기록 보기 (History)
    path('history/', views.history_home, name='history_home'),
    path('history/delete/', views.delete_exams, name='delete_exams'),

    # 기록 상세 보기 (날짜 클릭 시 이동)
    path('history/<int:exam_id>/', views.history_detail, name='history_detail'),

    # quiz/urls.py 에 추가
    # path('exam/setup/', views.exam_setup, name='exam_setup'),
    path('smart/review/', views.smart_review, name='smart_review'),

    # [NEW] 단어 개별 관리 (추가/수정/삭제)
    path('wordbook/<int:wordbook_id>/add_question/', views.add_question, name='add_question'),
    path('question/<int:question_id>/edit/', views.edit_question, name='edit_question'),
    path('question/<int:question_id>/delete/', views.delete_question, name='delete_question'),

    # [NEW] 실시간 오답 개수 계산 API
    path('api/review_counts/', views.get_review_counts, name='get_review_counts'),

    # [NEW] 이미지 벌크 업로드 (문제지 생성) API
    path('category/<int:category_id>/bulk_upload/', views.bulk_upload_questions, name='bulk_upload_questions'),

    # [NEW] 엑셀 파싱 API
    path('api/parse_excel/', views.parse_excel_api, name='parse_excel_api'),

    # [NEW] 북마크 (AJAX & View)
    path('bookmarks/', views.bookmark_home, name='bookmark_home'),
    path('bookmark/toggle/', views.toggle_bookmark, name='toggle_bookmark'),
    path('bookmark/folders/', views.get_bookmark_folders, name='get_bookmark_folders'),
    path('bookmark/folder/create/', views.create_bookmark_folder, name='create_bookmark_folder'),

    # --- 기존 기능들 (생성, 삭제, 일반 시험 등) ---
    path('category/new/', views.create_category, name='create_category'),
    path('category/new/<int:parent_id>/', views.create_category, name='create_subcategory'),
    path('category/<int:category_id>/delete/', views.delete_category, name='delete_category'),
    
    path('category/<int:category_id>/create_wordbook/', views.create_wordbook, name='create_wordbook'),
    path('wordbook/<int:wordbook_id>/', views.wordbook_detail, name='wordbook_detail'),
    path('wordbook/<int:wordbook_id>/edit/', views.edit_wordbook, name='edit_wordbook'),
    path('wordbook/delete_bulk/', views.delete_wordbooks, name='delete_wordbooks'),
    path('api/reorder_wordbooks/', views.reorder_wordbooks, name='reorder_wordbooks'),
    path('api/bulk_move_wordbooks/', views.bulk_move_wordbooks, name='bulk_move_wordbooks'),
    path('wordbook/<int:wordbook_id>/delete/', views.delete_wordbook, name='delete_wordbook'), # 개별 삭제 경로도 살려둠

    path('exam/wordbook/<int:wordbook_id>/', views.exam_wordbook, name='exam_wordbook'),
    path('exam/multi/', views.exam_multi, name='exam_multi'),
    path('exam/category/<int:category_id>/', views.exam_by_category, name='exam_by_category'),
    path('exam/bookmark/<int:folder_id>/', views.exam_bookmark_folder, name='exam_bookmark_folder'),
    
    path('result/', views.result, name='result'),
]