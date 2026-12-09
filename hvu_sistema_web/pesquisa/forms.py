from django import forms

from .models import SolicitacaoExportacao, StatusExportacao


class SolicitacaoExportacaoForm(forms.ModelForm):
    class Meta:
        model = SolicitacaoExportacao
        fields = ['finalidade', 'inicio', 'fim']
        widgets = {
            'finalidade': forms.Textarea(attrs={'rows': 4}),
            'inicio': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'fim': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }


class DecisaoForm(forms.ModelForm):
    status = forms.ChoiceField(
        label='Decisão',
        choices=[(StatusExportacao.AUTORIZADA, 'Autorizar'), (StatusExportacao.NEGADA, 'Negar')],
        widget=forms.RadioSelect,
    )

    class Meta:
        model = SolicitacaoExportacao
        fields = ['status', 'justificativa']
        widgets = {'justificativa': forms.Textarea(attrs={'rows': 3})}

    def clean(self):
        dados = super().clean()
        if dados.get('status') == StatusExportacao.NEGADA and not dados.get('justificativa', '').strip():
            self.add_error('justificativa', 'Explique ao solicitante por que o pedido foi negado.')
        return dados
