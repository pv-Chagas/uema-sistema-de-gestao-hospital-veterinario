from django import forms

from contas.models import PERFIS_PROFISSIONAIS, Usuario

from .models import Escala


class EscalaForm(forms.ModelForm):
    class Meta:
        model = Escala
        fields = ['profissional', 'data', 'turno', 'funcao', 'observacao']
        widgets = {
            'data': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'turno': forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['turno'].choices = [c for c in self.fields['turno'].choices if c[0]]
        self.fields['profissional'].queryset = Usuario.objects.filter(
            perfil__in=PERFIS_PROFISSIONAIS, is_active=True
        ).order_by('first_name', 'last_name')
        self.fields['profissional'].label_from_instance = lambda u: f'{u.nome_exibicao} ({u.get_perfil_display()})'
