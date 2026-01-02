from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

# [수정됨] 클래스 이름을 UserForm -> UserCreateForm 으로 변경했습니다!
class UserCreateForm(UserCreationForm):
    # 아이디 입력창 커스텀
    username = forms.CharField(
        label="아이디",
        help_text="", 
        widget=forms.TextInput(attrs={'placeholder': '사용할 아이디를 입력하세요'})
    )

    class Meta:
        model = User
        fields = ("username", "email")
        labels = {
            # 'email': '이메일 (선택)',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # 1. 라벨 한글화
        self.fields['password1'].label = "비밀번호"
        self.fields['password2'].label = "비밀번호 확인"
        
        # 2. 영어 설명글(help_text) 삭제
        self.fields['password1'].help_text = ""
        self.fields['password2'].help_text = ""