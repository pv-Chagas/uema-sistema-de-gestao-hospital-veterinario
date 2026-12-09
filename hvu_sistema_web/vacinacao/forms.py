from django import forms

from .models import TesteRapido, Vacinacao


class VacinacaoForm(forms.ModelForm):
    class Meta:
        model = Vacinacao
        fields = ['vacina', 'fabricante', 'lote', 'data_aplicacao', 'proxima_dose', 'observacao']
        widgets = {
            'data_aplicacao': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'proxima_dose': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }


class TesteRapidoForm(forms.ModelForm):
    class Meta:
        model = TesteRapido
        fields = ['tipo', 'resultado', 'observacao']
        widgets = {'resultado': forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['resultado'].choices = [c for c in self.fields['resultado'].choices if c[0]]
