from django.contrib import admin
from django.urls import path, include
from django.shortcuts import redirect
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # quiz 앱 연결
    path('quiz/', include('quiz.urls')),
    
    # common 앱 연결 (로그인/가입)
    path('common/', include('common.urls')),

    # [추가] 아무것도 없는 루트 주소('')로 오면 -> 'quiz/'로 보냄
    path('', lambda request: redirect('quiz:index')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)