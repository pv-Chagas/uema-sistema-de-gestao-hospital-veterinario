from django import forms
from django.utils import timezone

from core.horario import Turno, turno_do_horario

from .models import Triagem


class TriagemForm(forms.ModelForm):
    """Registro rápido da triagem (RF08; meta do RNF05: chegada + triagem em até 2 minutos)."""

    class Meta:
        model = Triagem
        fields = [
            'gravidade',
            'queixa_principal',
            'peso',
            'temperatura',
            'freq_cardiaca',
            'freq_respiratoria',
            'turno_encaminhado',
            'observacoes',
        ]
        localized_fields = ['peso', 'temperatura']
        widgets = {
            'gravidade': forms.RadioSelect,
            'turno_encaminhado': forms.RadioSelect,
            'queixa_principal': forms.TextInput(attrs={'autofocus': True}),
            'peso': forms.TextInput(attrs={'inputmode': 'decimal', 'placeholder': 'Ex.: 12,5'}),
            'temperatura': forms.TextInput(attrs={'inputmode': 'decimal', 'placeholder': 'Ex.: 38,5'}),
            'freq_cardiaca': forms.NumberInput(attrs={'inputmode': 'numeric'}),
            'freq_respiratoria': forms.NumberInput(attrs={'inputmode': 'numeric'}),
            'observacoes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, animal=None, **kwargs):
        super().__init__(*args, **kwargs)
        # RadioSelect de campo com choices obrigatórias não deve oferecer a opção vazia
        for nome in ('gravidade', 'turno_encaminhado'):
            self.fields[nome].choices = [c for c in self.fields[nome].choices if c[0]]
        if not self.instance.pk:
            self.initial.setdefault('turno_encaminhado', turno_do_horario(timezone.localtime().time()))
            if animal is not None and animal.peso:
                self.initial.setdefault('peso', animal.peso)


class FiltroFilaForm(forms.Form):
    turno = forms.ChoiceField(
        label='Turno',
        required=False,
        choices=[('', 'Todos'), (Turno.MANHA, Turno.MANHA.label), (Turno.TARDE, Turno.TARDE.label)],
    )
