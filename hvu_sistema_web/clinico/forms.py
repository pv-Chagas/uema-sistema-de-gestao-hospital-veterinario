from django import forms

from .models import Consulta, Exame, Procedimento


class ConsultaForm(forms.ModelForm):
    """Prontuário da consulta (RF10)."""

    class Meta:
        model = Consulta
        fields = ['anamnese', 'exame_fisico', 'diagnostico', 'conduta']
        widgets = {campo: forms.Textarea(attrs={'rows': 4}) for campo in fields}


class ExameSolicitacaoForm(forms.ModelForm):
    class Meta:
        model = Exame
        fields = ['categoria', 'tipo', 'indicacao']
        widgets = {'categoria': forms.RadioSelect, 'indicacao': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['categoria'].choices = [c for c in self.fields['categoria'].choices if c[0]]


class ExameResultadoForm(forms.ModelForm):
    """Resultado em texto e/ou anexo PDF/imagem (RF11) e visibilidade ao tutor (RF19)."""

    class Meta:
        model = Exame
        fields = ['resultado', 'arquivo', 'visivel_tutor']
        widgets = {
            'resultado': forms.Textarea(attrs={'rows': 5}),
            'arquivo': forms.ClearableFileInput(attrs={'accept': '.pdf,.jpg,.jpeg,.png'}),
        }
        help_texts = {
            'arquivo': 'PDF, JPG ou PNG de até 10 MB.',
            'visivel_tutor': 'O tutor poderá ver este resultado no portal.',
        }

    def clean(self):
        dados = super().clean()
        tem_arquivo = dados.get('arquivo') or (self.instance.arquivo and dados.get('arquivo') is not False)
        if not dados.get('resultado', '').strip() and not tem_arquivo:
            raise forms.ValidationError('Informe o resultado em texto ou anexe o arquivo do exame.')
        return dados


class ProcedimentoForm(forms.ModelForm):
    """Procedimentos clínicos e cirúrgicos (RF12) e visibilidade ao tutor (RF19)."""

    class Meta:
        model = Procedimento
        fields = ['tipo', 'nome', 'descricao', 'visivel_tutor']
        widgets = {'tipo': forms.RadioSelect, 'descricao': forms.Textarea(attrs={'rows': 3})}
        help_texts = {'visivel_tutor': 'O tutor poderá ver este procedimento no portal.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo'].choices = [c for c in self.fields['tipo'].choices if c[0]]
