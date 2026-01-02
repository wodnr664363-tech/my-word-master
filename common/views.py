from django.shortcuts import render, redirect
from django.contrib.auth import login
from .forms import UserCreateForm

def signup(request):
    if request.method == "POST":
        form = UserCreateForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            # 회원가입 성공 시 메인 대시보드(quiz:index)로 이동
            return redirect('quiz:index')
    else:
        form = UserCreateForm()
    return render(request, 'common/signup.html', {'form': form})