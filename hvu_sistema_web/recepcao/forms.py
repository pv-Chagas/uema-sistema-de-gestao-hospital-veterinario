from datetime import time

from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from contas.models import Perfil
from core.horario import combinar, dia_util, horarios_do_dia

from .models import Agendamento
from .servicos import descrever_conflito

Usuario = get_user_model()


def veterinarios_ativos():
    return Usuario.objects.filter(perfil=Perfil.VETERINARIO, is_active=True).order_by('first_name', 'last_name')


class VeterinarioChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.nome_exibicao


def opcoes_de_horario():
    return [(h.strftime('%H:%M'), h.strftime('%H:%M')) for h in horarios_do_dia()]


class AgendamentoForm(forms.ModelForm):
    """Agendar e remarcar consulta (RF06, RN01): dias úteis, 7h30–17h, sem choque de horário."""

    veterinario = VeterinarioChoiceField(label='Veterinário', queryset=Usuario.objects.none())
    data = forms.DateField(label='Data', widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}))
    horario = forms.ChoiceField(label='Horário', choices=())

    class Meta:
        model = Agendamento
        fields = ['veterinario', 'observacao']
        labels = {'observacao': 'Observação'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['veterinario'].queryset = veterinarios_ativos()
        self.fields['horario'].choices = [('', 'Selecione'), *opcoes_de_horario()]
        self.fields['horario'].help_text = 'Consultas de segunda a sexta, das 7h30 às 17h.'
        self.order_fields(['data', 'horario', 'veterinario', 'observacao'])
        if self.instance.pk:
            local = timezone.localtime(self.instance.data_hora)
            self.initial.setdefault('data', local.date())
            self.initial.setdefault('horario', local.strftime('%H:%M'))

    def clean_data(self):
        data = self.cleaned_data['data']
        if not dia_util(data):
            raise forms.ValidationError('Consultas só podem ser agendadas de segunda a sexta (RN01).')
        if data < timezone.localdate():
            raise forms.ValidationError('Não é possível agendar em uma data passada.')
        return data

    def clean(self):
        dados = super().clean()
        data, horario, veterinario = dados.get('data'), dados.get('horario'), dados.get('veterinario')
        if not (data and horario):
            return dados
        horas, minutos = (int(parte) for parte in horario.split(':'))
        data_hora = combinar(data, time(horas, minutos))
        if data_hora <= timezone.now():
            self.add_error('horario', 'Este horário já passou.')
            return dados
        self.instance.data_hora = data_hora
        if veterinario:
            conflito = Agendamento.conflitos(veterinario, data_hora, self.instance.pk).first()
            if conflito:
                self.add_error('horario', descrever_conflito(conflito))
        return dados


class CancelamentoForm(forms.Form):
    motivo = forms.CharField(label='Motivo do cancelamento', max_length=255)


class FiltroAgendaForm(forms.Form):
    data = forms.DateField(
        label='Data', required=False, widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
    )
    veterinario = VeterinarioChoiceField(
        label='Veterinário', required=False, queryset=Usuario.objects.none(), empty_label='Todos'
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['veterinario'].queryset = veterinarios_ativos()


class ChegadaForm(forms.Form):
    observacao = forms.CharField(label='Observação', max_length=255, required=False)
    agendamento = forms.IntegerField(required=False, widget=forms.HiddenInput)
