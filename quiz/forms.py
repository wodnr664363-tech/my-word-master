from django import forms
from .models import Category

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name']
        labels = {'name': '폴더 이름'}

# [NEW] 단어장 생성 폼 (이름 + 파일)
class WordbookForm(forms.Form):
    title = forms.CharField(max_length=100, required=False, label="단어장 이름 (비워두면 파일명 사용)")
    file = forms.FileField(label="엑셀 파일 업로드")