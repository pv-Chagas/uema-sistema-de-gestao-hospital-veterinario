from django import forms

from .models import Animal, Tutor


class TutorForm(forms.ModelForm):
    class Meta:
        model = Tutor
        fields = ['nome', 'cpf', 'telefone', 'email', 'endereco', 'consentimento_lgpd']
        labels = {
            'nome': 'Nome',
            'telefone': 'Telefone',
            'email': 'E-mail',
            'endereco': 'Endereço',
            'consentimento_lgpd': 'O tutor consente com o tratamento dos seus dados pessoais (LGPD)',
        }
        help_texts = {
            'consentimento_lgpd': 'A data e a hora do consentimento são registradas automaticamente.',
        }
        widgets = {
            'cpf': forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'off'}),
            'telefone': forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
            'endereco': forms.TextInput(attrs={'autocomplete': 'street-address'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and not self.is_bound:
            self.initial['cpf'] = self.instance.cpf_formatado


class AnimalForm(forms.ModelForm):
    class Meta:
        model = Animal
        fields = ['nome', 'especie', 'raca', 'sexo', 'data_nascimento', 'peso', 'castrado']
        labels = {
            'nome': 'Nome',
            'especie': 'Espécie',
            'raca': 'Raça',
            'sexo': 'Sexo',
            'data_nascimento': 'Data de nascimento',
            'peso': 'Peso (kg)',
            'castrado': 'Castrado',
        }
        widgets = {
            'data_nascimento': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'peso': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
        }


class FiltroTutoresForm(forms.Form):
    q = forms.CharField(label='Buscar', required=False, help_text='Nome ou CPF, com ou sem pontos e traço.')
