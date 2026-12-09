from django import forms
from django.db import transaction

from contas.models import Perfil, Usuario

from .models import Animal, Especie, Tutor
from .validadores import formatar_cpf, formatar_telefone, somente_digitos, validar_cpf, validar_telefone


class TutorForm(forms.ModelForm):
    """Cadastro e edição de tutor (RF03) com consentimento LGPD no cadastro (RF05)."""

    cpf = forms.CharField(
        label='CPF',
        max_length=14,
        widget=forms.TextInput(attrs={'inputmode': 'numeric', 'placeholder': '000.000.000-00', 'autocomplete': 'off'}),
    )
    telefone = forms.CharField(
        label='Telefone',
        max_length=15,
        widget=forms.TextInput(attrs={'inputmode': 'tel', 'placeholder': '(98) 90000-0000', 'autocomplete': 'off'}),
    )
    consentimento = forms.BooleanField(
        label='O tutor autorizou o tratamento dos seus dados pessoais pelo HVU/UEMA (LGPD).',
        required=True,
        error_messages={'required': 'O consentimento do tutor é obrigatório para o cadastro.'},
    )

    class Meta:
        model = Tutor
        fields = ['nome', 'cpf', 'telefone', 'email', 'endereco', 'usuario']
        widgets = {
            'nome': forms.TextInput(attrs={'autocomplete': 'off'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'off'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            # O consentimento é registrado no cadastro; a edição não o altera.
            del self.fields['consentimento']
            self.initial['cpf'] = formatar_cpf(self.instance.cpf)
            self.initial['telefone'] = formatar_telefone(self.instance.telefone)
        disponiveis = Usuario.objects.filter(perfil=Perfil.TUTOR, is_active=True).filter(tutor__isnull=True)
        if self.instance.usuario_id:
            disponiveis = disponiveis | Usuario.objects.filter(pk=self.instance.usuario_id)
        campo_usuario = self.fields['usuario']
        campo_usuario.queryset = disponiveis.order_by('email')
        campo_usuario.label_from_instance = lambda u: f'{u.nome_exibicao} – {u.email}'
        campo_usuario.empty_label = 'Sem acesso ao portal'
        campo_usuario.help_text = 'Usuários com perfil Tutor criados pelo administrador.'

    def clean_cpf(self):
        cpf = somente_digitos(self.cleaned_data['cpf'])
        validar_cpf(cpf)
        if Tutor.objects.filter(cpf=cpf).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Já existe um tutor cadastrado com este CPF.')
        return cpf

    def clean_telefone(self):
        telefone = somente_digitos(self.cleaned_data['telefone'])
        validar_telefone(telefone)
        return telefone

    @transaction.atomic
    def save(self, commit=True):
        tutor = super().save(commit=False)
        if self.cleaned_data.get('consentimento') and not tutor.consentimento_lgpd:
            tutor.registrar_consentimento()
        if commit:
            tutor.save()
        return tutor


class AnimalForm(forms.ModelForm):
    """Cadastro de animal vinculado a um tutor (RF04)."""

    class Meta:
        model = Animal
        fields = ['nome', 'especie', 'raca', 'sexo', 'data_nascimento', 'peso', 'castrado']
        localized_fields = ['peso']
        widgets = {
            'data_nascimento': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'peso': forms.TextInput(attrs={'inputmode': 'decimal', 'placeholder': 'Ex.: 12,5'}),
        }


class BuscaForm(forms.Form):
    q = forms.CharField(label='Buscar', required=False)

    def __init__(self, *args, ajuda='', **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['q'].help_text = ajuda


class FiltroAnimaisForm(BuscaForm):
    especie = forms.ChoiceField(label='Espécie', required=False, choices=[('', 'Todas'), *Especie.choices])


class ImportacaoForm(forms.Form):
    arquivo = forms.FileField(
        label='Arquivo CSV',
        help_text='Separado por ponto e vírgula ou vírgula, em UTF-8. Até 2 MB e 5.000 linhas.',
        widget=forms.ClearableFileInput(attrs={'accept': '.csv,text/csv'}),
    )

    TAMANHO_MAXIMO = 2 * 1024 * 1024

    def clean_arquivo(self):
        arquivo = self.cleaned_data['arquivo']
        if not arquivo.name.lower().endswith('.csv'):
            raise forms.ValidationError('Envie um arquivo .csv.')
        if arquivo.size > self.TAMANHO_MAXIMO:
            raise forms.ValidationError('O arquivo deve ter no máximo 2 MB.')
        return arquivo
