from django import forms

from .models import EvolucaoInternacao, Internacao
from .servicos import leito_ocupado


class InternacaoForm(forms.ModelForm):
    class Meta:
        model = Internacao
        fields = ['leito', 'motivo']
        widgets = {'motivo': forms.Textarea(attrs={'rows': 3})}

    def clean_leito(self):
        leito = self.cleaned_data['leito'].strip()
        ocupante = leito_ocupado(leito)
        if ocupante:
            raise forms.ValidationError(f'Leito ocupado por {ocupante.animal.nome}.')
        return leito


class EvolucaoForm(forms.ModelForm):
    class Meta:
        model = EvolucaoInternacao
        fields = ['descricao', 'temperatura', 'freq_cardiaca', 'freq_respiratoria', 'visivel_tutor']
        localized_fields = ['temperatura']
        widgets = {
            'descricao': forms.Textarea(attrs={'rows': 3}),
            'temperatura': forms.TextInput(attrs={'inputmode': 'decimal', 'placeholder': 'Ex.: 38,5'}),
            'freq_cardiaca': forms.NumberInput(attrs={'inputmode': 'numeric'}),
            'freq_respiratoria': forms.NumberInput(attrs={'inputmode': 'numeric'}),
        }
        help_texts = {'visivel_tutor': 'O tutor poderá ver esta evolução no portal.'}


class AltaForm(forms.Form):
    resumo_alta = forms.CharField(
        label='Resumo da alta e orientações ao tutor', widget=forms.Textarea(attrs={'rows': 4})
    )
