from django import forms
from .models import Bus

 


 

class BusForm(forms.ModelForm):
    class Meta:
        model = Bus
        fields = ['route_number', 'route_name', 'capacity', 'is_active']

# from django import forms
# from .models import FAQQuestion

# class FAQQuestionForm(forms.ModelForm):
#     class Meta:
#         model = FAQQuestion
#         fields = ['name', 'email', 'question']
#         widgets = {
#             'name': forms.TextInput(attrs={'placeholder': 'Enter your name', 'class': 'faq-input'}),
#             'email': forms.EmailInput(attrs={'placeholder': 'Enter your email', 'class': 'faq-input'}),
#             'question': forms.Textarea(attrs={'placeholder': 'Type your question...', 'class': 'faq-textarea', 'rows': 4}),
#         }
 

 


