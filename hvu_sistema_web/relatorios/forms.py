from datetime import timedelta

from django import forms
from django.utils import timezone

PERIODO_MAXIMO_DIAS = 366


class PeriodoForm(forms.Form):
    inicio = forms.DateField(label='De', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    fim = forms.DateField(label='Até', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))

    @staticmethod
    def periodo_padrao():
        hoje = timezone.localdate()
        return {'inicio': hoje.replace(day=1), 'fim': hoje}

    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get('inicio'), dados.get('fim')
        if inicio and fim:
            if inicio > fim:
                raise forms.ValidationError('A data inicial deve ser anterior ou igual à final.')
            if fim - inicio > timedelta(days=PERIODO_MAXIMO_DIAS):
                raise forms.ValidationError('Escolha um período de até um ano.')
        return dados
