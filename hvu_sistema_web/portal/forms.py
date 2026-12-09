from django import forms

from .models import SolicitacaoDados, StatusSolicitacao


class SolicitacaoForm(forms.ModelForm):
    class Meta:
        model = SolicitacaoDados
        fields = ['tipo', 'descricao']
        widgets = {'tipo': forms.RadioSelect, 'descricao': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo'].choices = [c for c in self.fields['tipo'].choices if c[0]]


class RespostaSolicitacaoForm(forms.ModelForm):
    status = forms.ChoiceField(
        label='Resultado',
        choices=[(StatusSolicitacao.ATENDIDA, 'Atendida'), (StatusSolicitacao.RECUSADA, 'Recusada')],
        widget=forms.RadioSelect,
    )

    class Meta:
        model = SolicitacaoDados
        fields = ['status', 'resposta']
        widgets = {'resposta': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['resposta'].required = True
