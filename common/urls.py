from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'common'

urlpatterns = [
    # Django 내장 로그인 뷰 사용 (우리가 만들 html 경로만 알려줌)
    path('login/', auth_views.LoginView.as_view(template_name='common/login.html'), name='login'),
    
    # Django 내장 로그아웃 뷰 사용
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    
    # 회원가입은 우리가 직접 만듦 (View 필요)
    path('signup/', views.signup, name='signup'),
]