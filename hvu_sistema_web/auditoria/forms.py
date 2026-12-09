from django import forms

from .models import Acao


class FiltroAuditoriaForm(forms.Form):
    usuario = forms.CharField(label='Usuário (e-mail)', required=False)
    acao = forms.ChoiceField(label='Ação', required=False, choices=[('', 'Todas')] + Acao.choices)
    entidade = forms.CharField(label='Entidade', required=False, help_text='Ex.: contas.Usuario')
    inicio = forms.DateField(label='De', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    fim = forms.DateField(label='Até', required=False, widget=forms.DateInput(attrs={'type': 'date'}))

    def clean(self):
        dados = super().clean()
        if dados.get('inicio') and dados.get('fim') and dados['inicio'] > dados['fim']:
            self.add_error('fim', 'A data final deve ser igual ou posterior à inicial.')
        return dados
